"""AplicaciÃ³n del alcance por curso en routers y servicios (sin BD).

Los servicios se simulan con monkeypatch y la sesiÃ³n con dependency_overrides: ningÃºn test
abre una conexiÃ³n.
"""
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import alcance_cursos as ac
import security
from routers import estudiantes as router_estudiantes
from routers import matriculas as router_matriculas
from services import estudiante_service, matricula_service

ALCANCE = frozenset({(2027, ac.clave_curso("1Â° Medio A")), (2027, ac.clave_curso("1Â° Medio B"))})

MATRICULA_OK = {
    "numero_correlativo": 1, "anio_escolar": 2027, "id_estudiante": 10, "id_establecimiento": 17,
    "fecha_matricula": "2027-03-01", "nivel_ensenanza": "Media", "curso": "1Â° Medio A",
    "id_usuario_ejecutor": 1, "opcion_religion": "no_opta", "acepta_compromiso": True,
    "autoriza_entrevista": True, "autoriza_imagen": True, "metodo_firma": "Manual",
}


def _cliente(usuario):
    app = FastAPI()
    app.include_router(router_matriculas.router)
    app.include_router(router_estudiantes.router)
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
    return TestClient(app)


def _docente(alcance=ALCANCE, rol="Docente_Jefe"):
    return {"sub": "profe@slepvalparaiso.cl", "rol": rol, "id_usuario": 5,
            "id_establecimiento": 17, "alcance_cursos": alcance}


# ---------------------------------------------------------------- funciones puras
def test_condicion_sin_alcance_no_filtra():
    assert ac.condicion_alcance_sql(None, 2027, ["1Â° Medio A"]) == ("", [])


def test_condicion_vacia_no_ve_nada():
    assert ac.condicion_alcance_sql(frozenset(), 2027, ["1Â° Medio A"]) == ("1 = 0", [])


def test_condicion_con_anio_usa_texto_real_del_curso():
    sql, params = ac.condicion_alcance_sql(ALCANCE, 2027, ["1Â° Medio A", "1Â° Medio C", "1Â° medio b"])
    assert sql == "m.curso = ANY(%s)"
    assert params == [["1Â° Medio A", "1Â° medio b"]]


def test_condicion_sin_anio_usa_pares():
    pares = [(2027, "1Â° Medio A"), (2026, "1Â° Medio A"), (2027, "2Â° Medio A")]
    sql, params = ac.condicion_alcance_sql(ALCANCE, None, pares, alias="x")
    assert sql == "(x.anio_escolar, x.curso) IN %s"
    assert params == [((2027, "1Â° Medio A"),)]


class _CursorFalso:
    def __init__(self, filas):
        self.filas, self.ejecutado = filas, []

    def execute(self, sql, params=()):
        self.ejecutado.append((sql, params))

    def fetchall(self):
        return self.filas


def test_condicion_alcance_matriculas_lee_cursos_y_filtra():
    cur = _CursorFalso([(2027, "1Â° Medio A"), (2027, "3Â° Medio A")])
    sql, params = ac.condicion_alcance_matriculas(cur, ALCANCE, 17, 2027)
    assert params == [["1Â° Medio A"]]
    assert "id_establecimiento = %s" in cur.ejecutado[0][0]
    assert cur.ejecutado[0][1] == (17, 2027)


def test_condicion_alcance_matriculas_sin_alcance_no_consulta():
    cur = _CursorFalso([])
    assert ac.condicion_alcance_matriculas(cur, None, 17, 2027) == ("", [])
    assert cur.ejecutado == []


def test_estudiante_en_alcance():
    # sin matrÃ­cula en este colegio (postulante/traslado): permitido
    assert ac.estudiante_en_alcance([(99, 2027, "8Â° BÃ¡sico A")], ALCANCE, 17)
    assert ac.estudiante_en_alcance([], ALCANCE, 17)
    # con matrÃ­cula propia en el alcance
    assert ac.estudiante_en_alcance([(17, 2027, "1Â° Medio A")], ALCANCE, 17)
    # con matrÃ­cula propia fuera del alcance
    assert not ac.estudiante_en_alcance([(17, 2027, "2Â° Medio A")], ALCANCE, 17)
    # alcance vacÃ­o (Docente_Jefe sin cursos): con matrÃ­cula propia nunca
    assert not ac.estudiante_en_alcance([(17, 2027, "1Â° Medio A")], frozenset(), 17)
    assert ac.estudiante_en_alcance([(17, 2027, "2Â° Medio A")], None, 17)


def test_exigir_curso_en_alcance_403_fuera_de_alcance():
    with pytest.raises(HTTPException) as e:
        ac.exigir_curso_en_alcance(_docente(), 2027, "2Â° Medio A")
    assert e.value.status_code == 403
    ac.exigir_curso_en_alcance(_docente(), 2027, "1Â° medio a")
    ac.exigir_curso_en_alcance({"rol": "admin_slep"}, 2027, "cualquiera")
    with pytest.raises(HTTPException):
        ac.exigir_curso_en_alcance(_docente(), 2026, "1Â° Medio A")  # otro aÃ±o


# ---------------------------------------------------------------- servicios con BD simulada
class _ConexionFalsa:
    def __init__(self, fila):
        self.fila = fila

    def cursor(self):
        return self

    def execute(self, sql, params=()):
        pass

    def fetchone(self):
        return self.fila

    def close(self):
        pass

    def rollback(self):
        pass

    def commit(self):
        pass


def _bd(monkeypatch, fila):
    monkeypatch.setattr(matricula_service, "get_db_connection", lambda: _ConexionFalsa(fila))


def test_verificar_acceso_matricula_fuera_de_curso_403(monkeypatch):
    _bd(monkeypatch, (17, 2027, "2Â° Medio A"))
    with pytest.raises(HTTPException) as e:
        matricula_service.verificar_acceso_matricula_db(1, _docente())
    assert e.value.status_code == 403


def test_verificar_acceso_matricula_en_curso_ok(monkeypatch):
    _bd(monkeypatch, (17, 2027, "1Â° Medio B"))
    matricula_service.verificar_acceso_matricula_db(1, _docente())


def test_verificar_acceso_matricula_sin_alcance_conserva_comportamiento(monkeypatch):
    _bd(monkeypatch, (17, 2027, "2Â° Medio A"))
    matricula_service.verificar_acceso_matricula_db(1, _docente(alcance=None, rol="Matriculador"))


def test_verificar_acceso_matricula_otro_colegio_403(monkeypatch):
    _bd(monkeypatch, (99, 2027, "1Â° Medio A"))
    with pytest.raises(HTTPException) as e:
        matricula_service.verificar_acceso_matricula_db(1, _docente())
    assert e.value.status_code == 403


def test_actualizar_estado_fuera_de_curso_devuelve_403_no_400(monkeypatch):
    _bd(monkeypatch, (17, 2027, "2Â° Medio A"))

    class Mat:
        estado = "Activa"

    with pytest.raises(HTTPException) as e:
        matricula_service.actualizar_estado_matricula_db(1, Mat(), _docente())
    assert e.value.status_code == 403


def test_cambio_curso_destino_fuera_de_alcance_403(monkeypatch):
    from datetime import datetime
    fila = (datetime.now().year, "Activa", "1Â° Medio A", "", "Ana", None, 1, "Media", None, "1-9", "X", "Y", "F", None,
            "Colegio", "1520", None, None, None, None, None, 17)
    _bd(monkeypatch, fila)

    class Req:
        nuevo_curso = "2Â° Medio A"
        cod_tipo_ensenanza = 110
        motivo_cambio_curso = None
        correo_destino = None

    usuario = _docente(alcance=frozenset({(datetime.now().year, ac.clave_curso("1Â° Medio A"))}))
    with pytest.raises(HTTPException) as e:
        matricula_service.registrar_cambio_curso_db(1, Req(), usuario)
    assert e.value.status_code == 403


def test_opciones_filtro_con_alcance_solo_cursos_asignados():
    class Cur:
        def execute(self, sql, params=()):
            pass

        def fetchall(self):
            return [(2027, "1Â° Medio A", 310, "Media", "HC"), (2027, "2Â° Medio A", 310, "Media", "HC"),
                    (2026, "1Â° Medio A", 310, "Media", "HC")]

    r = matricula_service._opciones_filtro_con_alcance(Cur(), 17, ALCANCE)
    assert r["cursos"] == ["1Â° Medio A"] and r["anios"] == [2027]
    assert r["cursos_por_plan"] == {"310": ["1Â° Medio A"]}


def test_estudiantes_curso_fuera_de_alcance_lista_vacia():
    assert matricula_service.obtener_estudiantes_curso_db(17, 2027, "2Â° Medio A", alcance=ALCANCE) == []


def test_exigir_estudiante_en_alcance_403(monkeypatch):
    class Cur:
        def execute(self, sql, params=()):
            pass

        def fetchall(self):
            return [(17, 2027, "2Â° Medio A")]

    with pytest.raises(HTTPException) as e:
        estudiante_service.exigir_estudiante_en_alcance("1-9", _docente(), Cur())
    assert e.value.status_code == 403
    estudiante_service.exigir_estudiante_en_alcance("1-9", _docente(alcance=None), Cur())


# ---------------------------------------------------------------- routers
def test_crear_matricula_fuera_de_curso_403(monkeypatch):
    llamado = []
    monkeypatch.setattr(matricula_service, "crear_nueva_matricula_db", lambda m, u=None: llamado.append(m) or {"ok": 1})
    r = _cliente(_docente()).post("/matriculas", json={**MATRICULA_OK, "curso": "3Â° Medio A"})
    assert r.status_code == 403 and llamado == []


def test_crear_matricula_en_curso_pasa(monkeypatch):
    llamado = []
    monkeypatch.setattr(matricula_service, "crear_nueva_matricula_db", lambda m, u=None: llamado.append(m) or {"ok": 1})
    r = _cliente(_docente()).post("/matriculas", json=MATRICULA_OK)
    assert r.status_code == 200 and len(llamado) == 1


def test_crear_matricula_matriculador_sin_alcance_no_cambia(monkeypatch):
    llamado = []
    monkeypatch.setattr(matricula_service, "crear_nueva_matricula_db", lambda m, u=None: llamado.append(m) or {"ok": 1})
    r = _cliente(_docente(alcance=None, rol="Matriculador")).post("/matriculas", json={**MATRICULA_OK, "curso": "3Â° Medio A"})
    assert r.status_code == 200


def test_libro_excel_y_carga_masiva_403_con_alcance():
    c = _cliente(_docente())
    assert c.get("/matriculas/libro").status_code == 403
    assert c.get("/matriculas/exportar-excel").status_code == 403
    r = c.post("/matriculas/carga-masiva", files={"archivos": ("a.xlsx", b"x")})
    assert r.status_code == 403


def test_libro_sin_alcance_no_lo_bloquea_el_guard(monkeypatch):
    # Colegio (director) sin alcance: el guard de alcance no interviene (pasa al servicio).
    class Parar(Exception):
        pass

    def falso(**kw):
        raise Parar()

    monkeypatch.setattr(router_matriculas.libro_matricula_service, "obtener_filas_libro", falso)
    c = _cliente(_docente(alcance=None, rol="Colegio"))
    with pytest.raises(Parar):
        c.get("/matriculas/libro")


def test_listas_reciben_el_alcance(monkeypatch):
    capt = {}
    monkeypatch.setattr(matricula_service, "obtener_todas_matriculas_db", lambda **kw: capt.update(m=kw) or {"items": []})
    monkeypatch.setattr(matricula_service, "obtener_conteo_alumnos_por_curso_db",
                        lambda est, anio, alcance=None: capt.update(c=alcance) or {})
    monkeypatch.setattr(matricula_service, "obtener_estudiantes_curso_db",
                        lambda est, anio, curso, alcance=None: capt.update(e=alcance) or [])
    monkeypatch.setattr(matricula_service, "obtener_opciones_filtro_excel",
                        lambda est, alcance=None: capt.update(o=alcance) or {})
    c = _cliente(_docente())
    assert c.get("/matriculas").status_code == 200
    assert c.get("/matriculas/conteo-cursos?establecimiento_id=17").status_code == 200
    assert c.get("/matriculas/estudiantes-curso?establecimiento_id=17&anio=2027&curso=x").status_code == 200
    assert c.get("/matriculas/opciones-filtro").status_code == 200
    assert capt["m"]["alcance"] == ALCANCE
    assert capt["c"] == ALCANCE and capt["e"] == ALCANCE and capt["o"] == ALCANCE


def test_lista_estudiantes_fuerza_colegio_y_alcance_aun_con_buscar_global(monkeypatch):
    capt = {}
    monkeypatch.setattr(estudiante_service, "obtener_estudiantes_db", lambda **kw: capt.update(kw) or {"estudiantes": []})
    r = _cliente(_docente()).get("/estudiante?buscar_global=true&establecimiento_id=99")
    assert r.status_code == 200
    assert capt["establecimiento_id"] == 17 and capt["alcance"] == ALCANCE


def test_lista_estudiantes_slep_sin_alcance(monkeypatch):
    capt = {}
    monkeypatch.setattr(estudiante_service, "obtener_estudiantes_db", lambda **kw: capt.update(kw) or {"estudiantes": []})
    usuario = {"sub": "a@slepvalparaiso.cl", "rol": "admin_slep", "id_usuario": 1, "id_establecimiento": None,
               "alcance_cursos": None}
    assert _cliente(usuario).get("/estudiante?establecimiento_id=5").status_code == 200
    assert capt["establecimiento_id"] == 5 and capt["alcance"] is None


@pytest.mark.parametrize("metodo,url,cuerpo", [
    ("post", "/matriculas", MATRICULA_OK),
    ("put", "/matriculas/1", {"estado": "Retirado", "id_usuario_ejecutor": 1}),
    ("put", "/matriculas/1/curso", {"cod_tipo_ensenanza": 1, "nuevo_curso": "2Â° Medio A"}),
    ("put", "/matriculas/1/confirmar-renovacion", None),
    ("put", "/estudiante/1-9", {}),
    ("post", "/estudiante", {}),
])
def test_uatp_no_puede_escribir(metodo, url, cuerpo):
    usuario = {"sub": "uatp@slepvalparaiso.cl", "rol": "UATP", "id_usuario": 9,
               "id_establecimiento": None, "alcance_cursos": None}
    r = getattr(_cliente(usuario), metodo)(url, json=cuerpo) if cuerpo is not None else getattr(_cliente(usuario), metodo)(url)
    assert r.status_code == 403
    assert "Visualizador" in r.json()["detail"] or "permisos" in r.json()["detail"]


def test_uatp_si_puede_leer(monkeypatch):
    monkeypatch.setattr(matricula_service, "obtener_todas_matriculas_db", lambda **kw: {"items": []})
    usuario = {"sub": "uatp@slepvalparaiso.cl", "rol": "UATP", "id_usuario": 9,
               "id_establecimiento": None, "alcance_cursos": None}
    assert _cliente(usuario).get("/matriculas").status_code == 200


def test_agregar_anios_permitidos_periodo_abierto_incluye_2027_sin_matriculas():
    from datetime import date
    r = matricula_service.agregar_anios_permitidos({"anios": [2026, 2025]}, date(2026, 12, 1), True)
    assert r["anios"] == [2027, 2026, 2025]
    assert r["anios_con_datos"] == [2026, 2025]
    assert r["anio_defecto"] == 2027


def test_agregar_anios_permitidos_periodo_cerrado_no_cambia_el_defecto():
    from datetime import date
    r = matricula_service.agregar_anios_permitidos({"anios": [2026, 2025]}, date(2026, 6, 1), False)
    assert r["anios"] == [2026, 2025]
    assert r["anio_defecto"] is None
    assert matricula_service.agregar_anios_permitidos({}, date(2026, 6, 1), False)["anios"] == [2026]


def test_matriculas_de_otros_anios_no_restringen_el_acceso():
    """Alumno con matriculas 2025/2026 en el colegio y la de 2027 anulada: un Matriculador con alcance 2027 debe poder abrirlo."""
    from alcance_cursos import estudiante_en_alcance
    alcance = frozenset({(2027, "1 basico a"), (2027, "2 basico a")})
    filas = [(17, 2025, "6\u00b0 b\u00e1sico A"), (17, 2026, "7\u00b0 b\u00e1sico A")]
    assert estudiante_en_alcance(filas, alcance, 17) is True


def test_matricula_vigente_fuera_de_alcance_sigue_bloqueando():
    from alcance_cursos import estudiante_en_alcance
    alcance = frozenset({(2027, "1 basico a")})
    assert estudiante_en_alcance([(17, 2027, "5\u00b0 b\u00e1sico A")], alcance, 17) is False


def test_alcance_vacio_sigue_sin_ver_alumnos_del_colegio():
    from alcance_cursos import estudiante_en_alcance
    assert estudiante_en_alcance([(17, 2027, "5\u00b0 b\u00e1sico A")], frozenset(), 17) is False
