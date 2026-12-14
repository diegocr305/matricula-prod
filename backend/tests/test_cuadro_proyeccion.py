"""Cuadro «Proyeccion {anio}» del Panel de Control (steering 28): proyectados sin doble conteo, nuevos SAE pendientes,
% avance y % ocupacion, «sin datos», monitoreo y permisos. Sin BD (cursores y servicios simulados)."""
import pytest
from fastapi.testclient import TestClient
import reglas_cuadro_proyeccion as rcp
import reglas_promocion as rp
import roles
import security
from services import proyeccion_service as ps
from services import sae_service
from services.utils import normalizar_rut


# ------------------------------------------------------------------ reglas puras
def test_pct_sin_base_es_none_no_cero():
    assert rcp.pct(5, 0) is None
    assert rcp.pct(0, 10) == 0.0
    assert rcp.pct(202, 633) == 31.9


def test_avance_y_ocupacion_son_distintos():
    f = rcp.armar_cuadro([rcp.fila_nivel(rp.NIVEL_MEDIA, capacidad=633, proyectados=500, matriculados=202, por_confirmar=298,
                                        pendientes_firma=20, nuevos_pendientes=81)],
                         sae_estado="cargada", sae_aplicable=True, tiene_estructura=True)
    t = f["totales"]
    assert t["pct_avance"] == 40.4 and t["pct_ocupacion"] == 31.9
    assert t["vacantes"] == 633 - 202 and t["nuevos_pendientes"] == 81
    assert f["sin_datos"] == {"capacidad": False, "estructura": False, "lista_sae": False, "proyectados": False}


def test_sin_estructura_la_ocupacion_y_las_vacantes_son_sin_datos():
    f = rcp.armar_cuadro([rcp.fila_nivel(rp.NIVEL_BASICA, capacidad=0, proyectados=40, matriculados=30)],
                         sae_estado="cargada", sae_aplicable=True, tiene_estructura=False)
    t = f["totales"]
    assert t["pct_ocupacion"] is None and t["vacantes"] is None and t["capacidad"] == 0
    assert f["sin_datos"]["capacidad"] and f["sin_datos"]["estructura"]
    assert t["pct_avance"] == 75.0


def test_sin_lista_sae_los_nuevos_son_sin_datos_pero_no_aplica_es_cero():
    fila = rcp.fila_nivel(rp.NIVEL_BASICA, capacidad=30, proyectados=25, matriculados=10, nuevos_pendientes=0)
    sin_lista = rcp.armar_cuadro([fila], sae_estado="pendiente", sae_aplicable=True, tiene_estructura=True)
    assert sin_lista["totales"]["nuevos_pendientes"] is None and sin_lista["por_nivel"][0]["nuevos_pendientes"] is None
    assert sin_lista["sin_datos"]["lista_sae"] is True
    no_aplica = rcp.armar_cuadro([fila], sae_estado="no_aplica", sae_aplicable=False, tiene_estructura=True)
    assert no_aplica["totales"]["nuevos_pendientes"] == 0 and no_aplica["sin_datos"]["lista_sae"] is False


def test_sin_proyectados_el_avance_es_sin_datos():
    f = rcp.armar_cuadro([], sae_estado="cargada", sae_aplicable=True, tiene_estructura=False)
    assert f["totales"]["pct_avance"] is None and f["sin_datos"]["proyectados"] is True and f["por_nivel"] == []


def test_niveles_ordenados_parvularia_basica_media():
    filas = [rcp.fila_nivel(rp.NIVEL_MEDIA, capacidad=10), rcp.fila_nivel(rp.NIVEL_PARVULARIA, capacidad=10),
             rcp.fila_nivel(rp.NIVEL_BASICA, capacidad=10), rcp.fila_nivel(rp.NIVEL_BASICA, capacidad=5)]
    f = rcp.armar_cuadro(filas, sae_estado="cargada", sae_aplicable=True, tiene_estructura=True)
    assert [n["nivel"] for n in f["por_nivel"]] == [rp.NIVEL_PARVULARIA, rp.NIVEL_BASICA, rp.NIVEL_MEDIA]
    assert f["por_nivel"][1]["capacidad"] == 15


def test_vista_slep_ocupacion_solo_con_colegios_con_capacidad():
    con = {"_filas": [rcp.fila_nivel(rp.NIVEL_MEDIA, capacidad=100, proyectados=90, matriculados=50)], "sin_datos": {"lista_sae": False, "capacidad": False}}
    sin = {"_filas": [rcp.fila_nivel(rp.NIVEL_MEDIA, capacidad=0, proyectados=60, matriculados=60)], "sin_datos": {"lista_sae": True, "capacidad": True}}
    c = rcp.combinar_cuadros([con, sin])
    t = c["totales"]
    assert t["proyectados"] == 150 and t["matriculados"] == 110 and t["pct_avance"] == 73.3
    assert t["capacidad"] == 100 and t["pct_ocupacion"] == 50.0 and t["vacantes"] == 50
    assert c["colegios"] == {"con_datos": 2, "sin_lista_sae": 1, "sin_capacidad": 1}


# ------------------------------------------------------------------ cuadro de un colegio (proyectados sin doble conteo)
class _Cur:
    def execute(self, *a, **k): pass
    def fetchall(self): return []


def _curso(tipo, grado, letra, cap):
    return {"cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra, "curso_etiqueta": f"{grado}° {letra}",
            "capacidad_autorizada": cap, "cupos_ofrecidos": cap}


def _calc(estructura, lista=True, no_aplica=False, aplicable=True):
    return {"fila": {"estado": "activo", "estructura_confirmada_en": "2026-12-09"}, "estructura": estructura, "lista_sae": lista,
            "no_aplica": no_aplica, "sae_aplicable": aplicable, "checklist": [], "disponible": True}


def _cuadro(monkeypatch, estructura, por_grado, nuevos, panel, **calc):
    monkeypatch.setattr(ps, "_conteos_por_grado", lambda cur, i, a: por_grado)
    monkeypatch.setattr(ps, "_nuevos_sae_por_grado", lambda cur, i, a: nuevos)
    monkeypatch.setattr(ps, "_conteos_por_curso", lambda cur, i, a: {})
    monkeypatch.setattr(ps, "_prematricula_en_curso_no_confirmado", lambda *a: 0)
    monkeypatch.setattr(ps, "_modificaciones_tras_activar", lambda *a: 0)
    monkeypatch.setattr(ps, "_conteos_panel_por_grado", lambda cur, i, a: panel)
    monkeypatch.setattr(ps.sae_service, "_resumen_colegio_cur", lambda *a: {"conteos": {}})
    return ps.cuadro_cur(_Cur(), 17, 2027, _calc(estructura, **calc))


def _c(n):
    return {"continuidad": n, "matriculados": 0, "confirmados": 0, "firmados": 0}


def test_caso_1520_proyectados_es_continuidad_mas_nuevos_sin_matricula_y_sin_doble_conteo(monkeypatch):
    # 453 continua (vigentes, ya incluyen a los 65 nuevos que ya se matricularon) + 81 nuevos sin matricula; capacidad 633.
    estructura = [_curso(310, 1, "A", 400), _curso(310, 2, "A", 233)]
    cuadro = _cuadro(monkeypatch, estructura, {(310, 1): _c(300), (310, 2): _c(318)}, {(310, 1): 50, (310, 2): 31},
                     {(310, 1): {"matriculados": 120, "por_confirmar": 160, "pendientes_firma": 10},
                      (310, 2): {"matriculados": 82, "por_confirmar": 138, "pendientes_firma": 10}})
    t = cuadro["totales"]
    assert t["proyectados"] == 618 + 81 and t["nuevos_pendientes"] == 81
    assert t["matriculados"] == 202 and t["por_confirmar"] == 298 and t["pendientes_firma"] == 20
    assert t["capacidad"] == 633 and t["vacantes"] == 633 - 202
    assert t["pct_ocupacion"] == 31.9 and t["pct_avance"] == round(100 * 202 / 699, 1)
    assert [n["nivel"] for n in cuadro["por_nivel"]] == [rp.NIVEL_MEDIA]


def test_equivalencia_310_tp_se_respeta_en_el_cuadro(monkeypatch):
    estructura = [_curso(410, 1, "A", 40), _curso(510, 1, "A", 40)]
    cuadro = _cuadro(monkeypatch, estructura, {(310, 1): _c(60), (410, 1): _c(10)}, {(310, 1): 20},
                     {(310, 1): {"matriculados": 30, "por_confirmar": 0, "pendientes_firma": 0},
                      (410, 1): {"matriculados": 5, "por_confirmar": 0, "pendientes_firma": 0}})
    t = cuadro["totales"]
    assert len(cuadro["por_nivel"]) == 1
    assert t["proyectados"] == 90 and t["matriculados"] == 35 and t["capacidad"] == 80 and t["nuevos_pendientes"] == 20


def test_colegio_sin_estructura_ni_lista_devuelve_sin_datos(monkeypatch):
    cuadro = _cuadro(monkeypatch, [], {(110, 1): _c(30)}, {}, {(110, 1): {"matriculados": 12, "por_confirmar": 18, "pendientes_firma": 0}},
                     lista=False)
    t = cuadro["totales"]
    assert t["capacidad"] == 0 and t["pct_ocupacion"] is None and t["vacantes"] is None
    assert t["nuevos_pendientes"] is None and cuadro["sin_datos"]["lista_sae"] and cuadro["sin_datos"]["capacidad"]
    assert t["proyectados"] == 30 and t["pct_avance"] == 40.0


def test_filtro_de_nivel_y_exclusion_de_adultos(monkeypatch):
    estructura = [_curso(110, 1, "A", 30), _curso(310, 1, "A", 40), _curso(165, 1, "A", 20)]
    cuadro = _cuadro(monkeypatch, estructura, {(110, 1): _c(20), (310, 1): _c(35), (165, 1): _c(15)}, {}, {}, lista=True)
    assert [n["nivel"] for n in cuadro["por_nivel"]] == [rp.NIVEL_BASICA, rp.NIVEL_MEDIA]
    assert cuadro["totales"]["capacidad"] == 70
    media = _cuadro(monkeypatch, estructura, {(110, 1): _c(20), (310, 1): _c(35)}, {}, {}, lista=True)
    assert media["totales"]["proyectados"] == 55


def test_filtro_por_codigos_de_nivel(monkeypatch):
    estructura = [_curso(110, 1, "A", 30), _curso(310, 1, "A", 40)]
    monkeypatch.setattr(ps, "_conteos_por_grado", lambda cur, i, a: {(110, 1): _c(20), (310, 1): _c(35)})
    monkeypatch.setattr(ps, "_nuevos_sae_por_grado", lambda cur, i, a: {})
    monkeypatch.setattr(ps, "_conteos_por_curso", lambda cur, i, a: {})
    monkeypatch.setattr(ps, "_prematricula_en_curso_no_confirmado", lambda *a: 0)
    monkeypatch.setattr(ps, "_modificaciones_tras_activar", lambda *a: 0)
    monkeypatch.setattr(ps, "_conteos_panel_por_grado", lambda cur, i, a: {})
    monkeypatch.setattr(ps.sae_service, "_resumen_colegio_cur", lambda *a: {"conteos": {}})
    c = ps.cuadro_cur(_Cur(), 17, 2027, _calc(estructura), codigos=[110])
    assert [n["nivel"] for n in c["por_nivel"]] == [rp.NIVEL_BASICA] and c["totales"]["proyectados"] == 20


# ------------------------------------------------------------------ nuevos SAE pendientes (resumen del colegio)
class _CurResumen:
    def __init__(self, filas): self._f = filas
    def execute(self, *a, **k): pass
    def fetchall(self): return self._f


def test_nuevos_pendientes_excluye_a_los_ya_matriculados_y_a_los_se_va(monkeypatch):
    r = lambda estado: {"nombre": "X", "estado_sae": estado, "grado_texto": "1° medio"}
    runs = {n: normalizar_rut(n) for n in ("11111111-1", "22222222-2", "33333333-3", "44444444-4")}
    resultados = {runs["11111111-1"]: r("nuevo"), runs["22222222-2"]: r("nuevo"), runs["33333333-3"]: r("nuevo"),
                  runs["44444444-4"]: r("se_va")}
    monkeypatch.setattr(sae_service, "obtener_lista_vigente", lambda *a: {"id_carga": 1, "archivo": "a", "cargada_en": None, "total": 4, "invalidas": 0})
    monkeypatch.setattr(sae_service, "cargar_resultados", lambda *a: resultados)
    # El nuevo 11111111 ya tiene matricula activa; los demas no.
    cur = _CurResumen([("11111111-1", "Ana", "Perez", "Activa", "Firmada")])
    res = sae_service._resumen_colegio_cur(cur, 2027, 17)
    pendientes = {i["run"] for i in res["listas"]["nuevos_pendientes"]}
    assert pendientes == {runs["22222222-2"], runs["33333333-3"]} and res["conteos"]["nuevos_pendientes"] == 2
    assert runs["44444444-4"] not in pendientes and runs["11111111-1"] not in pendientes


def test_sql_de_nuevos_sae_excluye_se_va_y_matriculados():
    capturado = []
    class C:
        def execute(self, sql, params=()): capturado.append(sql)
        def fetchall(self): return []
    ps._nuevos_sae_por_grado(C(), 17, 2027)
    sql = capturado[0]
    assert "estado_sae = 'nuevo'" in sql and "NOT EXISTS" in sql and "m.estado <> 'Anulada'" in sql


# ------------------------------------------------------------------ monitoreo: columnas y Excel
def _fila(**k):
    base = {"proyectados": 100, "nuevos_sae_pendientes": 20, "capacidad_total": 200, "matriculados_proyeccion": 60,
            "matriculados_con_capacidad": 60, "pct_avance_proyectado": 60.0, "pct_ocupacion": 30.0}
    base.update(k)
    return base


def test_totales_monitoreo_agrega_proyectados_y_porcentajes():
    filas = [{**_fila(), "matriculados": 0, "por_confirmar": 0, "pendientes_firma": 0, "firmadas_clave_unica": 0, "firmadas_papel": 0,
              "firmadas": 0, "matriculas_nuevas": 0, "no_renueva": 0, "egresados": 0, "cursos_estructura": 0, "cursos_sin_capacidad": 0,
              "semaforo": "verde"},
             {**_fila(proyectados=50, nuevos_sae_pendientes=None, capacidad_total=0, matriculados_proyeccion=40, matriculados_con_capacidad=0,
                      pct_ocupacion=None), "matriculados": 0, "por_confirmar": 0, "pendientes_firma": 0, "firmadas_clave_unica": 0,
              "firmadas_papel": 0, "firmadas": 0, "matriculas_nuevas": 0, "no_renueva": 0, "egresados": 0, "cursos_estructura": 0,
              "cursos_sin_capacidad": 0, "semaforo": "verde"}]
    t = ps.totales_monitoreo(filas)
    assert t["proyectados"] == 150 and t["nuevos_sae_pendientes"] == 20 and t["capacidad_total"] == 200
    assert t["pct_avance_proyectado"] == round(100 * 100 / 150, 1) and t["pct_ocupacion"] == 30.0


def test_excel_incluye_las_columnas_nuevas_y_escribe_sin_datos():
    for c in ("Proyectados", "Nuevos SAE sin matricular", "% avance sobre proyectados", "% ocupación sobre capacidad"):
        assert c in ps.COLUMNAS_EXCEL
    assert ps._o(None) == "Sin datos" and ps._o(0) == 0 and ps._o(12.5) == 12.5


# ------------------------------------------------------------------ permisos
def test_boton_de_nuevos_sae_es_subconjunto_del_resumen():
    for rol in ("Colegio", "Matriculador", "admin_slep", "Admision_SLEP"):
        assert roles.puede_ver_nuevos_sae_pendientes(rol) and roles.puede_ver_resumen_sae(rol)
    for rol in ("UATP", "Planificacion_SLEP", "Visualizador_SLEP", "Visualizador_Colegio", "Docente_Jefe"):
        assert not roles.puede_ver_nuevos_sae_pendientes(rol)


def test_perfil_acotado_por_curso_no_ve_la_lista_nominal_ni_la_proyeccion():
    usuario = {"rol": "Matriculador", "id_establecimiento": 17, "alcance_cursos": ["1 medio a"]}
    with pytest.raises(Exception) as e1:
        sae_service.resumen_colegio(usuario, 2027)
    assert getattr(e1.value, "status_code", None) == 403
    with pytest.raises(Exception) as e2:
        ps.cuadro_colegio(usuario, 2027, 17)
    assert getattr(e2.value, "status_code", None) == 403


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    llamadas = []
    monkeypatch.setattr(ps, "cuadro_colegio", lambda u, a, i, c=None: llamadas.append(("colegio", i, c)) or {"anio": a})
    monkeypatch.setattr(ps, "cuadro_slep", lambda u, a, c=None: llamadas.append(("slep", None, c)) or {"anio": a})
    cl = TestClient(app)
    cl.llamadas = llamadas
    def como(rol, id_est=17, alcance=None):
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: {
            "sub": "a@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": id_est, "alcance_cursos": alcance}
        return cl
    cl.como = como
    yield cl
    app.dependency_overrides.clear()


def test_endpoint_colegio_ve_el_suyo_y_no_otro(cliente):
    assert cliente.como("Colegio").get("/dashboard/proyeccion?anio=2027").status_code == 200
    assert cliente.llamadas[-1] == ("colegio", 17, None)
    assert cliente.como("Colegio").get("/dashboard/proyeccion?anio=2027&establecimiento_id=99").status_code == 403


def test_endpoint_nivel_central_sin_colegio_es_la_vista_agregada(cliente):
    assert cliente.como("UATP", id_est=None).get("/dashboard/proyeccion?anio=2027&nivel=media").status_code == 200
    assert cliente.llamadas[-1][0] == "slep" and cliente.llamadas[-1][2] == [310, 410, 510, 610, 810]
    assert cliente.como("admin_slep", id_est=None).get("/dashboard/proyeccion?anio=2027&establecimiento_id=5").status_code == 200
    assert cliente.llamadas[-1][:2] == ("colegio", 5)


@pytest.mark.parametrize("rol", ["Matriculador", "Docente_Jefe"])
def test_panel_reducido_no_tiene_el_cuadro(cliente, rol):
    assert cliente.como(rol).get("/dashboard/proyeccion?anio=2027").status_code == 403


def test_endpoint_nunca_responde_401_por_alcance(cliente):
    r = cliente.como("Colegio", alcance=["1 medio a"]).get("/dashboard/proyeccion?anio=2027")
    assert r.status_code == 403


# ---- Colegios que NO participan del SAE: cuadro «Matricula del establecimiento» (todos los niveles)
_CURSOS_1510 = [{"curso": f"Medio Mayor {l}", "capacidad": 15, "matriculados": m, "por_confirmar": 0} for l, m in (("A", 10), ("B", 9), ("C", 8))]


def _cuadro_est(monkeypatch, cursos, totales):
    monkeypatch.setattr(ps, "_conteos_panel_por_curso_oferta", lambda cur, i, a: [dict(c) for c in cursos])
    monkeypatch.setattr(ps, "_totales_panel_colegio", lambda cur, i, a: dict(totales))
    return ps.cuadro_establecimiento_cur(_Cur(), 1510, 2027)


def test_colegio_sin_sae_cuenta_todos_los_niveles_y_la_capacidad_de_especial(monkeypatch):
    # 61 matriculas: 57 de educacion especial + 4 de parvularia; la capacidad viene de oferta (cursos de lenguaje, tipos 212-218).
    cursos = _CURSOS_1510 + [{"curso": "NT1 A", "capacidad": 15, "matriculados": 20, "por_confirmar": 2},
                             {"curso": "NT2 A", "capacidad": 15, "matriculados": 14, "por_confirmar": 1}]
    cuadro = _cuadro_est(monkeypatch, cursos, {"matriculados": 61, "por_confirmar": 3, "pendientes_firma": 2})
    t = cuadro["totales"]
    assert cuadro["modo"] == "establecimiento" and "proyectados" not in t and "pct_avance" not in t and "nuevos_pendientes" not in t
    assert t["matriculados"] == 61 and t["por_confirmar"] == 3 and t["pendientes_firma"] == 2
    assert t["capacidad"] == 75 and t["vacantes"] == 75 - 61 and t["pct_ocupacion"] == round(100 * 61 / 75, 1)
    assert len(cuadro["cursos"]) == 5 and cuadro["cursos"][0]["vacantes"] == 5
    assert cuadro["sin_datos"] == {"estructura": False, "capacidad": False}


def test_colegio_sin_sae_muestra_sin_datos_solo_si_no_hay_oferta(monkeypatch):
    sin = _cuadro_est(monkeypatch, [], {"matriculados": 5, "por_confirmar": 0, "pendientes_firma": 0})
    assert sin["sin_datos"]["estructura"] is True and sin["totales"]["vacantes"] is None and sin["totales"]["pct_ocupacion"] is None
    assert sin["cursos"][0]["curso"] == "Sin curso en la estructura" and sin["totales"]["matriculados"] == 5
    con = _cuadro_est(monkeypatch, _CURSOS_1510, {"matriculados": 27, "por_confirmar": 0, "pendientes_firma": 0})
    assert con["sin_datos"]["estructura"] is False and len(con["cursos"]) == 3


def test_matricula_fuera_de_la_estructura_va_en_su_propia_fila(monkeypatch):
    cuadro = _cuadro_est(monkeypatch, _CURSOS_1510, {"matriculados": 30, "por_confirmar": 0, "pendientes_firma": 0})
    assert cuadro["cursos"][-1] == {"curso": "Sin curso en la estructura", "capacidad": 0, "matriculados": 3, "por_confirmar": 0, "vacantes": None}
    assert cuadro["totales"]["vacantes"] == 45 - 27 and cuadro["totales"]["matriculados"] == 30


def test_cuadro_colegio_elige_la_caja_segun_requiere_proceso(monkeypatch):
    class Conn:
        def cursor(self): return type('C', (_Cur,), {'close': lambda s: None})()
        def close(self): pass
    monkeypatch.setattr(ps, "get_db_connection", lambda: Conn())
    monkeypatch.setattr(ps, "existe_tabla", lambda *a: True)
    monkeypatch.setattr(ps, "cuadro_establecimiento_cur", lambda cur, i, a: {"modo": "establecimiento"})
    monkeypatch.setattr(ps, "cuadro_cur", lambda cur, i, a, codigos=None: {"anio": a, "_filas": [], "totales": {}})
    usuario = {"rol": "admin_slep", "alcance_cursos": None}
    monkeypatch.setattr(ps.pas, "_tipos_impartidos", lambda cur, i, a: {212, 10})
    assert ps.cuadro_colegio(usuario, 2027, 1510) == {"modo": "establecimiento"}
    monkeypatch.setattr(ps.pas, "_tipos_impartidos", lambda cur, i, a: {110, 310})
    assert "modo" not in ps.cuadro_colegio(usuario, 2027, 17)