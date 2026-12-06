"""Avisos de pasos y alertas criticas del proceso anual: sin duplicados, se resuelven solos, enlaces profundos (BD simulada)."""
import datetime
import pytest
import reglas_proceso_anual as rpa
from services import aviso_service, modulo_academico
from services import proceso_anual_service as pas
from services import proyeccion_service
DIRECTOR = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 17}
MATRICULADOR = {"rol": "Matriculador", "id_usuario": 10, "id_establecimiento": 17}
PASOS_VALIDOS = {"cursos", "sae", "regimen", "revision"}
CURSO_OK = {"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1 Medio A", "capacidad_autorizada": 40,
            "cupos_ofrecidos": 35, "reconocimiento_oficial": True}
CURSO_PEND = {**CURSO_OK, "letra": "B", "curso_etiqueta": "1 Medio B", "capacidad_autorizada": None, "cupos_ofrecidos": None}
FILA_CONF = {"estado": "en_configuracion", "estructura_confirmada_en": datetime.datetime(2026, 12, 1)}
class BD:
    """Cursor con estado: avisos en memoria y el indice unico parcial de los avisos abiertos de paso y alerta."""
    def __init__(self, columna=True):
        self.tablas = {"proceso_anual", "proceso_anual_evento", "aviso_usuario", "oferta_educativa", "curso"}
        self.columna = columna
        self.avisos = []
        self.sqls = []
        self.rowcount = 0
        self._res = []
        self.commits = 0
    # --- interfaz de cursor/conexion
    def cursor(self):
        return self
    def commit(self):
        self.commits += 1
    def rollback(self):
        pass
    def close(self):
        pass
    def fetchone(self):
        return self._res[0] if self._res else None
    def fetchall(self):
        return list(self._res)
    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        self.sqls.append(s)
        self._res, self.rowcount = [], 0
        if "to_regclass" in s:
            self._res = [(str(params[0]).split(".")[-1] in self.tablas,)]
        elif "information_schema.columns" in s:
            self._res = [(1,)] if self.columna else []
        elif s.startswith("INSERT INTO aviso_usuario"):
            uid, tipo, titulo, mensaje, enlace = params
            if any(a["id_usuario"] == uid and a["tipo"] == tipo and a["enlace"] == enlace and not a["resuelto"] for a in self.avisos):
                self.rowcount = 0
            else:
                self.avisos.append({"id_usuario": uid, "tipo": tipo, "titulo": titulo, "mensaje": mensaje, "enlace": enlace,
                                    "resuelto": False, "leido": False})
                self.rowcount = 1
        elif s.startswith("UPDATE aviso_usuario SET resuelto_en"):
            patron, vigentes = params
            sufijo = patron.lstrip("%")
            for a in self.avisos:
                if (not a["resuelto"] and a["tipo"].startswith(("proceso_anual_paso", "proceso_anual_alerta"))
                        and a["enlace"].endswith(sufijo) and a["enlace"] not in vigentes):
                    a["resuelto"] = a["leido"] = True
                    self.rowcount += 1
        elif "FROM usuario u" in s:
            self._res = [(9, "dir@slepvalparaiso.cl", "Colegio"), (10, "mat@slepvalparaiso.cl", "Matriculador")]
        elif s.startswith("SELECT count(*) FROM aviso_usuario"):
            self._res = [(0,)]
        elif s.startswith("SELECT id, tipo, titulo"):
            self._res = [(i, a["tipo"], a["titulo"], a["mensaje"], None, a["enlace"], datetime.datetime(2026, 12, 2),
                          datetime.datetime(2026, 12, 3) if a["leido"] else None, datetime.datetime(2026, 12, 4) if a["resuelto"] else None)
                         for i, a in enumerate(self.avisos, start=1) if a["id_usuario"] == params[0]]
    def abiertos(self, prefijo="proceso_anual"):
        return [a for a in self.avisos if not a["resuelto"] and a["tipo"].startswith(prefijo)]
def calc(estructura, lista=False, regimen=False, estado="en_configuracion", no_aplica=False):
    fila = dict(FILA_CONF, estado=estado)
    return {"fila": fila, "estructura": estructura, "lista_sae": lista, "no_aplica": no_aplica, "sae_aplicable": True, "disponible": True,
            "checklist": rpa.calcular_checklist(fila, estructura, lista, no_aplica, {"configurado": regimen})}
@pytest.fixture
def bd(monkeypatch):
    b = BD()
    monkeypatch.setattr(modulo_academico, "_TABLAS_EXISTENTES", set())
    monkeypatch.setattr(aviso_service, "_COLUMNA_RESUELTO_OK", set())
    monkeypatch.setattr(proyeccion_service, "alertas_cur", lambda *a, **k: [])
    monkeypatch.setattr(aviso_service, "get_db_connection", lambda: b)
    monkeypatch.setattr(pas, "get_db_connection", lambda: b)
    return b
def sync(bd, c):
    return pas.sincronizar_avisos(bd, 17, 2027, calc=c)
def test_tres_pasos_pendientes_abren_tres_avisos_con_enlace_profundo_solo_al_director(bd):
    assert sync(bd, calc([])) == 3
    abiertos = bd.abiertos("proceso_anual_paso")
    assert sorted(a["enlace"] for a in abiertos) == [
        "/proceso-anual?paso=cursos&anio=2027&establecimiento_id=17",
        "/proceso-anual?paso=regimen&anio=2027&establecimiento_id=17",
        "/proceso-anual?paso=sae&anio=2027&establecimiento_id=17"]
    assert {a["id_usuario"] for a in abiertos} == {9}                       # Matriculador (10) no recibe avisos
    assert {a["tipo"] for a in abiertos} == {"proceso_anual_paso_cursos", "proceso_anual_paso_sae", "proceso_anual_paso_regimen"}
    assert all(len(a["tipo"]) <= 40 and a["titulo"].startswith("Proceso 2027") for a in abiertos)
def test_sincronizar_dos_veces_no_duplica(bd):
    c = calc([CURSO_PEND])
    assert sync(bd, c) == 3
    assert sync(bd, c) == 0
    assert len(bd.abiertos()) == 3
def test_al_completar_el_regimen_se_resuelve_solo_ese_aviso(bd):
    sync(bd, calc([CURSO_PEND]))
    assert sync(bd, calc([CURSO_PEND], regimen=True)) == 0
    por_paso = {a["tipo"]: a["resuelto"] for a in bd.avisos}
    assert por_paso == {"proceso_anual_paso_cursos": False, "proceso_anual_paso_sae": False, "proceso_anual_paso_regimen": True}
    resuelto = [a for a in bd.avisos if a["resuelto"]][0]
    assert resuelto["leido"] is True
def test_marcar_leido_no_resuelve_ni_genera_uno_nuevo(bd):
    c = calc([CURSO_PEND])
    sync(bd, c)
    for a in bd.avisos:
        a["leido"] = True
    assert sync(bd, c) == 0
    assert len(bd.avisos) == 3 and not any(a["resuelto"] for a in bd.avisos)
def test_un_paso_que_se_reabre_genera_un_aviso_nuevo(bd):
    sync(bd, calc([CURSO_OK], regimen=True, lista=True))                      # solo falta confirmar cursos? la estructura esta confirmada
    sync(bd, calc([CURSO_PEND], regimen=True, lista=True))
    assert [a["tipo"] for a in bd.abiertos()] == ["proceso_anual_paso_cursos"]
    sync(bd, calc([CURSO_OK], regimen=True, lista=True))
    assert bd.abiertos() == []
    sync(bd, calc([CURSO_PEND], regimen=True, lista=True))
    assert len(bd.avisos) == 2 and len(bd.abiertos()) == 1
def test_alertas_criticas_abren_avisos_con_alerta_y_se_resuelven_al_desaparecer(bd, monkeypatch):
    alertas = [{"codigo": "deficit_cupos", "nivel": "critica", "texto": "Faltan cupos en 1 Medio", "cantidad": 2},
               {"codigo": "deficit_cupos", "nivel": "critica", "texto": "Faltan cupos en 2 Medio", "cantidad": 1},
               {"codigo": "sin_lista_sae", "nivel": "critica", "texto": "Sin lista SAE", "cantidad": 1},
               {"codigo": "holgura_excesiva", "nivel": "advertencia", "texto": "Sobran cupos", "cantidad": 1}]
    monkeypatch.setattr(proyeccion_service, "alertas_cur", lambda *a, **k: alertas)
    c = calc([CURSO_OK], regimen=True, lista=True)
    assert sync(bd, c) == 1
    a = bd.abiertos("proceso_anual_alerta")[0]
    assert a["tipo"] == "proceso_anual_alerta_critica" and a["id_usuario"] == 9
    assert a["enlace"] == "/proceso-anual?paso=revision&alerta=deficit_cupos&anio=2027&establecimiento_id=17"
    assert sync(bd, c) == 0
    monkeypatch.setattr(proyeccion_service, "alertas_cur", lambda *a, **k: [])
    sync(bd, c)
    assert bd.abiertos() == [] and bd.avisos[0]["resuelto"]
def test_sin_proceso_en_configuracion_no_abre_nada_y_activo_resuelve_todo(bd):
    assert sync(bd, calc([], estado="no_iniciado")) == 0 and bd.avisos == []
    sync(bd, calc([]))
    assert len(bd.abiertos()) == 3
    assert sync(bd, calc([], estado="activo")) == 0
    assert bd.abiertos() == []
def test_resolver_avisos_colegio_al_activar(bd):
    sync(bd, calc([]))
    assert pas.resolver_avisos_colegio(bd, 17, 2027) == 3
    assert bd.abiertos() == []
def test_no_toca_avisos_de_otro_colegio_o_anio(bd):
    sync(bd, calc([]))
    bd.avisos.append({"id_usuario": 9, "tipo": "proceso_anual_paso_sae", "titulo": "x", "mensaje": "m", "leido": False,
                      "enlace": "/proceso-anual?paso=sae&anio=2027&establecimiento_id=170", "resuelto": False})
    pas.resolver_avisos_colegio(bd, 17, 2027)
    assert [a["enlace"] for a in bd.abiertos()] == ["/proceso-anual?paso=sae&anio=2027&establecimiento_id=170"]
def test_sin_la_columna_resuelto_no_hace_nada_ni_lanza(bd):
    bd.columna = False
    assert sync(bd, calc([])) == 0
    assert bd.avisos == [] and not [s for s in bd.sqls if s.startswith(("INSERT INTO aviso_usuario", "UPDATE aviso_usuario"))]
def test_leer_estado_no_falla_si_sincronizar_lanza(bd, monkeypatch):
    c = calc([CURSO_OK], regimen=True, lista=True)
    monkeypatch.setattr(pas, "calcular_estado", lambda *a, **k: c)
    def falla(*a, **k):
        raise RuntimeError("fallo de avisos")
    monkeypatch.setattr(pas, "sincronizar_avisos", falla)
    r = pas.leer_estado(DIRECTOR, 2027, 17)
    assert r["estado"] == "en_configuracion" and r["no_disponible"] is False
    assert any("ROLLBACK TO SAVEPOINT" in s for s in bd.sqls)
def test_leer_estado_sincroniza_solo_para_quien_confirma(bd, monkeypatch):
    c = calc([CURSO_PEND])
    monkeypatch.setattr(pas, "calcular_estado", lambda *a, **k: c)
    pas.leer_estado(MATRICULADOR, 2027, 17)
    assert bd.avisos == []
    r = pas.leer_estado(DIRECTOR, 2027, 17)
    assert len(bd.abiertos()) == 3 and r["paso_siguiente"] == "cursos"
    pas.leer_estado(DIRECTOR, 2027, 17)
    assert len(bd.avisos) == 3
def test_las_acciones_que_cambian_el_estado_sincronizan_antes_del_commit(bd, monkeypatch):
    llamadas = []
    monkeypatch.setattr(pas, "_sincronizar_seguro", lambda cur, i, a, calc=None: llamadas.append((i, a)) or 0)
    monkeypatch.setattr(pas, "_asegurar_fila", lambda cur, i, a: {"estado": "en_configuracion"})
    monkeypatch.setattr(pas, "_estructura", lambda *a: [])
    monkeypatch.setattr(pas, "_bloqueo", lambda *a: None)
    monkeypatch.setattr(pas.sae_service, "obtener_lista_vigente", lambda *a: None)
    pas.declarar_sae_no_aplica(DIRECTOR, 2027, 17, "Colegio de educacion parvularia")
    pas.guardar_estructura(DIRECTOR, 2027, 17, [{"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A",
                                                 "curso_etiqueta": "1 Medio A", "capacidad_autorizada": 40, "cupos_ofrecidos": 35}])
    assert llamadas == [(17, 2027), (17, 2027)]
def test_el_aviso_listado_marca_resuelto_y_no_cuenta_resueltos(bd):
    sync(bd, calc([CURSO_PEND]))
    pas.sincronizar_avisos(bd, 17, 2027, calc=calc([CURSO_PEND], regimen=True))
    lista = aviso_service.listar_avisos(DIRECTOR)
    assert len(lista) == 3 and sorted(a["resuelto"] for a in lista) == [False, False, True]
    assert all(a["leido"] for a in lista if a["resuelto"])
    assert any("resuelto_en IS NOT NULL" in s for s in bd.sqls)
def test_el_conteo_excluye_resueltos_y_tolera_columna_ausente(bd):
    bd.columna = False
    aviso_service.contar_no_leidos(DIRECTOR)
    assert "resuelto_en IS NULL" not in bd.sqls[-1]
    bd.columna = True
    aviso_service.contar_no_leidos(DIRECTOR)
    assert "AND resuelto_en IS NULL" in bd.sqls[-1]
def test_listar_sin_columna_devuelve_resuelto_falso(bd):
    bd.columna = False
    bd.avisos.append({"id_usuario": 9, "tipo": "x", "titulo": "t", "mensaje": "m", "enlace": None, "resuelto": False, "leido": False})
    lista = aviso_service.listar_avisos(DIRECTOR)
    assert lista[0]["resuelto"] is False and not any("resuelto_en" in s for s in bd.sqls if s.startswith("SELECT id"))
def test_enlaces_profundos_son_validos(bd, monkeypatch):
    monkeypatch.setattr(proyeccion_service, "alertas_cur",
                        lambda *a, **k: [{"codigo": "cupos_sobre_capacidad", "nivel": "critica", "texto": "t", "cantidad": 1}])
    sync(bd, calc([CURSO_PEND]))
    for a in bd.abiertos():
        assert a["enlace"].startswith("/proceso-anual?paso=")
        assert a["enlace"].split("paso=")[1].split("&")[0] in PASOS_VALIDOS
    assert pas._enlace(17, 2027) == "/proceso-anual?paso=revision&anio=2027&establecimiento_id=17"
def test_checklist_enriquecido_con_paso_pendientes_y_cantidad():
    c = {i["codigo"]: i for i in calc([CURSO_OK, CURSO_PEND])["checklist"]}
    assert c["estructura"]["paso"] == "cursos" and c["estructura"]["pendientes"] == ["1 Medio B"] and c["estructura"]["cantidad"] == 1
    assert c["sae"]["paso"] == "sae" and c["sae"]["cantidad"] == 1
    assert c["regimen"]["paso"] == "regimen"
    assert c["reconocimiento"]["paso"] == "reconocimiento" and c["reconocimiento"]["pendientes"] == []
    assert rpa.paso_siguiente(calc([CURSO_OK, CURSO_PEND])["checklist"], "en_configuracion") == "cursos"
    ok = calc([CURSO_OK], lista=True, regimen=True)["checklist"]
    assert rpa.paso_siguiente(ok, "en_configuracion") == "revision" and rpa.motivos_no_activar(ok, "en_configuracion") == []
    assert rpa.paso_siguiente(ok, "activo") is None
    assert len(rpa.motivos_no_activar(calc([])["checklist"], "en_configuracion")) == 3