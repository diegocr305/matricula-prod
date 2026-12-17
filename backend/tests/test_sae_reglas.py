"""Reglas SAE: tabla de verdad de evaluar, es_del_colegio, claves de RUN y conexion en crear matricula / confirmar renovacion."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import reglas_sae as rs
from _sae_fake import ANIO, EST, bd, fila_resultado, usuario  # noqa: F401  (bd es fixture)
from services import matricula_service as ms
from services import sae_service as svc

RUN = "12345678-5"


# ---- evaluar (pura) ----
@pytest.mark.parametrize("estado,del_colegio,esperado,codigo", [
    ("nuevo", False, "permitir", "ok"),
    ("continua", True, "permitir", "ok"),
    ("se_va", True, "bloquear", "se_va"),
    ("se_va", False, "bloquear", "se_va"),
    ("desconocido", True, "bloquear", "desconocido"),
    (None, False, "bloquear", "no_postulo"),
    (None, True, "advertir", "no_figura_del_colegio"),
])
def test_tabla_de_verdad(estado, del_colegio, esperado, codigo):
    ev = rs.evaluar(estado, del_colegio, True, tiene_prematricula=True)
    assert ev["accion"] == esperado and ev["codigo"] == codigo
    assert ev["mensaje"] or esperado == "permitir"


def test_sin_lista_permite_con_aviso_informativo():
    ev = rs.evaluar(None, False, False)
    assert ev["accion"] == "permitir" and ev["codigo"] == "lista_no_cargada"
    assert ev["avisos"] == [rs.MSG_LISTA_NO_CARGADA]


def test_excepcion_autorizada_levanta_el_bloqueo_y_conserva_el_motivo_original():
    ev = rs.evaluar("se_va", True, True, tiene_excepcion=True)
    assert ev["accion"] == "permitir" and ev["codigo"] == "excepcion_autorizada"
    assert ev["bloqueo_original"] == "se_va" and "no continua" in ev["mensaje"]
    assert rs.evaluar(None, False, True, tiene_excepcion=True)["bloqueo_original"] == "no_postulo"


def test_desconocido_muestra_el_texto_original():
    ev = rs.evaluar("desconocido", True, True, estado_original="En revision")
    assert "En revision" in ev["mensaje"]


def test_grado_distinto_solo_advierte():
    ev = rs.evaluar("nuevo", False, True, grado_sae=(310, 1), grado_elegido=(310, 2))
    assert ev["accion"] == "advertir" and ev["codigo"] == "grado_distinto"
    assert rs.evaluar("nuevo", False, True, grado_sae=(310, 1), grado_elegido=(310, 1))["accion"] == "permitir"
    assert rs.evaluar("nuevo", False, True, grado_sae=None, grado_elegido=(310, 2))["accion"] == "permitir"


def test_continua_sin_prematricula_avisa_pero_no_bloquea():
    ev = rs.evaluar("continua", True, True, tiene_prematricula=False)
    assert ev["accion"] == "advertir" and ev["codigo"] == "continua_sin_prematricula"
    assert rs.evaluar("nuevo", False, True, tiene_prematricula=False)["accion"] == "permitir"


# ---- es_del_colegio y claves_run ----
def test_es_del_colegio():
    assert svc.es_del_colegio([(EST, ANIO - 1, "Activa", None)], ANIO, EST)
    assert svc.es_del_colegio([(EST, ANIO, "Pendiente Firma", "Por renovar")], ANIO, EST)
    assert not svc.es_del_colegio([(99, ANIO - 1, "Activa", None)], ANIO, EST)
    assert not svc.es_del_colegio([(EST, ANIO - 2, "Activa", None)], ANIO, EST)
    assert not svc.es_del_colegio([], ANIO, EST)


def test_claves_run_cubre_formatos_y_ipe_con_dv():
    assert "12345678-5" in svc.claves_run("12.345.678-5") and "123456785" in svc.claves_run("12345678-5")
    c = svc.claves_run("100587549-4")
    assert "100587549" in c
    assert svc.claves_run("") == []


# ---- evaluar_alumno con BD simulada ----
def test_sin_tabla_o_sin_lista_comportamiento_actual(bd):
    bd.tablas.clear()
    ev = svc.evaluar_alumno(bd_cur(bd), ANIO, EST, run=RUN)
    assert ev["accion"] == "permitir" and ev["lista_cargada"] is False
    bd.tablas.update({"sae_carga", "sae_resultado"})
    bd.lista = False
    from services import modulo_academico
    modulo_academico._TABLAS_EXISTENTES.clear()
    assert svc.evaluar_alumno(bd_cur(bd), ANIO, EST, run=RUN)["codigo"] == "lista_no_cargada"


def bd_cur(bd):
    from _sae_fake import Cur
    return Cur(bd)


def test_a_nuevo_que_no_figura_y_no_es_del_colegio_409(bd):
    with pytest.raises(HTTPException) as e:
        svc.exigir_permiso_matricula(bd_cur(bd), usuario(), ANIO, EST, run=RUN, id_estudiante=None, previas=[])
    assert e.value.status_code == 409 and "no figura" in e.value.detail


def test_b_se_va_409_con_mensaje_para_el_apoderado(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "se_va")
    with pytest.raises(HTTPException) as e:
        svc.exigir_permiso_matricula(bd_cur(bd), usuario(), ANIO, EST, run=RUN, previas=[(EST, ANIO - 1, "Activa", None)])
    assert e.value.status_code == 409 and "no continua" in e.value.detail


def test_c_nuevo_y_continua_permitidos_y_grado_distinto_advierte(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo")
    ev = svc.exigir_permiso_matricula(bd_cur(bd), usuario(), ANIO, EST, run=RUN, cod_tipo=310, cod_grado=1, previas=[])
    assert ev["accion"] == "permitir"
    ev = svc.exigir_permiso_matricula(bd_cur(bd), usuario(), ANIO, EST, run=RUN, cod_tipo=310, cod_grado=3, previas=[])
    assert ev["accion"] == "advertir" and ev["codigo"] == "grado_distinto"


def test_e_del_colegio_que_no_figura_se_permite_con_aviso(bd):
    ev = svc.exigir_permiso_matricula(bd_cur(bd), usuario(), ANIO, EST, run=RUN, previas=[(EST, ANIO - 1, "Activa", None)])
    assert ev["accion"] == "advertir" and ev["codigo"] == "no_figura_del_colegio"


def test_desconocido_bloquea_igual_que_se_va(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "desconocido", original="Pendiente")
    with pytest.raises(HTTPException) as e:
        svc.exigir_permiso_matricula(bd_cur(bd), usuario(), ANIO, EST, run=RUN, previas=[])
    assert e.value.status_code == 409 and "Pendiente" in e.value.detail


def test_ipe_se_encuentra_por_cualquiera_de_sus_formas(bd):
    bd.resultados["100587549"] = fila_resultado("100587549", "se_va")
    with pytest.raises(HTTPException):
        svc.exigir_permiso_matricula(bd_cur(bd), usuario(), ANIO, EST, run="100587549-4", previas=[])


def test_excepcion_autorizada_permite_y_se_consume_una_vez(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "se_va")
    bd.exc_abierta = (5, "autorizada", "Familia vuelve al colegio por traslado")
    cur = bd_cur(bd)
    ev = svc.exigir_permiso_matricula(cur, usuario(), ANIO, EST, run=RUN, previas=[])
    assert ev["codigo"] == "excepcion_autorizada"
    svc.cerrar_tras_matricula(cur, ev, ANIO, EST, 900)
    usada = bd.ejecutado("SET estado = 'usada'")
    assert usada and usada[0][1] == (900, 5)
    obs = bd.ejecutado("UPDATE matricula SET observaciones")
    assert obs and "[Excepción SAE] Familia vuelve" in obs[0][1][0]


def test_excepcion_solo_solicitada_no_permite(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "se_va")
    bd.exc_abierta = (5, "solicitada", "motivo largo suficiente")
    with pytest.raises(HTTPException) as e:
        svc.exigir_permiso_matricula(bd_cur(bd), usuario(), ANIO, EST, run=RUN, previas=[])
    assert "pendiente" in e.value.detail


def test_cerrar_anula_contactos_del_apoderado(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo")
    cur = bd_cur(bd)
    ev = svc.exigir_permiso_matricula(cur, usuario(), ANIO, EST, run=RUN, previas=[])
    svc.cerrar_tras_matricula(cur, ev, ANIO, EST, 900)
    q = bd.ejecutado("SET apoderado_celular = NULL, apoderado_email = NULL")
    assert q and RUN in q[0][1][2]


def test_cerrar_sin_lista_no_toca_nada(bd):
    bd.lista = False
    cur = bd_cur(bd)
    ev = svc.exigir_permiso_matricula(cur, usuario(), ANIO, EST, run=RUN, previas=[])
    n = len(bd.sqls)
    svc.cerrar_tras_matricula(cur, ev, ANIO, EST, 900)
    assert len(bd.sqls) == n


# ---- conexion en crear_nueva_matricula_db y confirmar_renovacion_db ----
def _matricula():
    return SimpleNamespace(anio_escolar=ANIO, id_estudiante=10, id_establecimiento=EST, curso="1° medio A",
                           fecha_matricula="2027-03-01", nivel_ensenanza="Educación Media", id_usuario_ejecutor=7,
                           opcion_religion=None, acepta_compromiso=None, autoriza_entrevista=None, autoriza_imagen=None,
                           metodo_firma="Manual", cod_tipo_ensenanza=310, cod_grado=1, letra_curso="A", estado="Activa",
                           observaciones=None,
                           declaracion_admision=None)


@pytest.fixture
def crear(bd, monkeypatch):
    from _sae_fake import Conn
    monkeypatch.setattr(ms, "get_db_connection", lambda: Conn(bd))
    monkeypatch.setattr(ms, "validar_anio_matricula", lambda a: None)
    monkeypatch.setattr(ms, "usa_correlativo_ede", lambda a: False)
    return bd


def test_crear_matricula_bloquea_al_se_va_y_no_inserta(crear):
    crear.resultados[RUN] = fila_resultado(RUN, "se_va")
    with pytest.raises(HTTPException) as e:
        ms.crear_nueva_matricula_db(_matricula(), usuario())
    assert e.value.status_code == 409
    assert not crear.ejecutado("INSERT INTO matricula") and crear.rollbacks == 1


def test_crear_matricula_con_alumno_nuevo_en_lista_inserta_y_anula_contactos(crear):
    crear.resultados[RUN] = fila_resultado(RUN, "nuevo")
    r = ms.crear_nueva_matricula_db(_matricula(), usuario())
    assert r["id_matricula"] == 900 and crear.commits == 1
    assert crear.ejecutado("SET apoderado_celular = NULL")


def test_crear_matricula_que_no_figura_sin_declaracion_da_422(crear, monkeypatch):
    monkeypatch.setattr(ms._config, "ANOTATE_LISTA_ACTIVO", True)
    with pytest.raises(HTTPException) as e:
        ms.crear_nueva_matricula_db(_matricula(), usuario())
    assert e.value.status_code == 422 and not crear.ejecutado("INSERT INTO matricula")


def test_crear_matricula_que_no_figura_con_declaracion_inserta_y_registra_la_linea(crear, monkeypatch):
    import reglas_declaracion_admision as rda
    monkeypatch.setattr(ms._config, "ANOTATE_LISTA_ACTIVO", True)
    m = _matricula()
    m.declaracion_admision = {"opcion": "anotate_lista", "version": rda.VERSION}
    r = ms.crear_nueva_matricula_db(m, usuario())
    assert r["id_matricula"] == 900 and crear.commits == 1
    assert any("no figura en SAE]" in str(p) for p in crear.params if p)


def test_crear_matricula_que_no_figura_con_etapa_apagada_bloquea_409(crear, monkeypatch):
    monkeypatch.setattr(ms._config, "ANOTATE_LISTA_ACTIVO", False)
    monkeypatch.setattr(svc.config, "ANOTATE_LISTA_ACTIVO", False)
    with pytest.raises(HTTPException) as e:
        ms.crear_nueva_matricula_db(_matricula(), usuario())
    assert e.value.status_code == 409 and e.value.detail.startswith(rs.MSG_NO_POSTULO)
    assert not crear.ejecutado("INSERT INTO matricula")


def test_crear_matricula_se_va_sigue_bloqueado_con_etapa_activa(crear, monkeypatch):
    monkeypatch.setattr(svc.config, "ANOTATE_LISTA_ACTIVO", True)
    crear.resultados[RUN] = fila_resultado(RUN, "se_va")
    m = _matricula()
    m.declaracion_admision = {"opcion": "anotate_lista", "version": "DADM-2026-12-v2"}
    with pytest.raises(HTTPException) as e:
        ms.crear_nueva_matricula_db(m, usuario())
    assert e.value.status_code == 409


def test_crear_matricula_sin_lista_no_cambia(crear):
    crear.lista = False
    r = ms.crear_nueva_matricula_db(_matricula())
    assert r["id_matricula"] == 900
    assert not crear.ejecutado("sae_resultado")


def test_crear_matricula_sin_tablas_no_cambia(crear):
    crear.tablas.clear()
    assert ms.crear_nueva_matricula_db(_matricula(), usuario())["id_matricula"] == 900


def test_confirmar_renovacion_bloquea_al_se_va(bd, monkeypatch):
    from _sae_fake import Conn, Cur

    class CurRenov(Cur):
        def execute(self, sql, params=None):
            s = " ".join(sql.split())
            if s.startswith("SELECT m.id_establecimiento, m.estado_renovacion, m.anio_escolar"):
                self.bd.sqls.append(s)
                self.bd.params.append(params)
                self._res = [(EST, "Por renovar", ANIO, RUN, 1, None, "1° medio A")]
                return
            super().execute(sql, params)

    class ConnRenov(Conn):
        def cursor(self):
            return CurRenov(self.bd)

    monkeypatch.setattr(ms, "get_db_connection", lambda: ConnRenov(bd))
    bd.resultados[RUN] = fila_resultado(RUN, "se_va")
    bd.previas = [(EST, ANIO, "Activa", "Por renovar")]
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, usuario())
    assert e.value.status_code == 409
    assert not bd.ejecutado("SET estado_renovacion = 'Pendiente firma'")


# ---- confirmar_renovacion_db: caminos restantes ----
@pytest.fixture
def renov(bd, monkeypatch):
    from _sae_fake import Conn, Cur

    class CurRenov(Cur):
        def execute(self, sql, params=None):
            s = " ".join(sql.split())
            if s.startswith("SELECT m.id_establecimiento, m.estado_renovacion, m.anio_escolar"):
                self.bd.sqls.append(s)
                self.bd.params.append(params)
                self._res = [(EST, "Por renovar", ANIO, RUN, 1, None, "1° medio A")]
                return
            super().execute(sql, params)

    class ConnRenov(Conn):
        def cursor(self):
            return CurRenov(self.bd)

    monkeypatch.setattr(ms, "get_db_connection", lambda: ConnRenov(bd))
    monkeypatch.setattr(ms, "usa_correlativo_ede", lambda a: False)
    from services import correo_estado_service
    monkeypatch.setattr(correo_estado_service, "preparar_invitacion", lambda cur, i: None)
    bd.previas = [(EST, ANIO, "Activa", "Por renovar")]
    return bd


def test_confirmar_renovacion_sin_lista_o_sin_tabla_no_cambia_y_no_escribe_sae(renov):
    renov.lista = False
    r = ms.confirmar_renovacion_db(300, usuario())
    assert r["estado_renovacion"] == "Pendiente firma"
    assert not renov.ejecutado("SET apoderado_celular")
    assert not renov.ejecutado("SET estado = 'usada'")
    renov.tablas.clear()
    from services import modulo_academico
    modulo_academico._TABLAS_EXISTENTES.clear()
    renov.sqls.clear(); renov.params.clear()
    assert ms.confirmar_renovacion_db(300, usuario())["estado_renovacion"] == "Pendiente firma"
    assert not renov.ejecutado("sae_")


def test_confirmar_renovacion_se_va_con_excepcion_autorizada_confirma_y_usa_la_excepcion(renov):
    renov.resultados[RUN] = fila_resultado(RUN, "se_va")
    renov.exc_abierta = (5, "autorizada", "Familia vuelve al colegio por traslado")
    r = ms.confirmar_renovacion_db(300, usuario())
    assert r["estado_renovacion"] == "Pendiente firma" and renov.commits == 1
    usada = renov.ejecutado("SET estado = 'usada'")
    assert usada and usada[0][1] == (300, 5)
    obs = renov.ejecutado("UPDATE matricula SET observaciones")
    assert obs and "[Excepción SAE]" in obs[0][1][0]


def test_confirmar_renovacion_se_va_con_excepcion_solo_solicitada_409(renov):
    renov.resultados[RUN] = fila_resultado(RUN, "se_va")
    renov.exc_abierta = (5, "solicitada", "motivo largo suficiente")
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, usuario())
    assert e.value.status_code == 409 and renov.rollbacks == 1 and renov.commits == 0
    assert not renov.ejecutado("SET estado_renovacion = 'Pendiente firma'")


def test_confirmar_renovacion_anula_contactos_del_resultado(renov):
    renov.resultados[RUN] = fila_resultado(RUN, "continua")
    ms.confirmar_renovacion_db(300, usuario())
    q = renov.ejecutado("SET apoderado_celular = NULL, apoderado_email = NULL")
    assert q and RUN in q[0][1][2] and renov.commits == 1


def test_crear_matricula_con_excepcion_autorizada_inserta_y_consume(crear):
    crear.resultados[RUN] = fila_resultado(RUN, "se_va")
    crear.exc_abierta = (5, "autorizada", "Familia vuelve al colegio por traslado")
    r = ms.crear_nueva_matricula_db(_matricula(), usuario())
    assert r["id_matricula"] == 900 and crear.commits == 1
    usada = crear.ejecutado("SET estado = 'usada'")
    assert usada and usada[0][1] == (900, 5)
    assert crear.ejecutado("UPDATE matricula SET observaciones")