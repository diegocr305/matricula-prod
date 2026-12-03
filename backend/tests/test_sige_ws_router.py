"""Router /sige: solo TI, 503 sin credenciales o sin tabla, respuestas sin secretos y bitácora. Sin red ni BD."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

import config
import security
from services import modulo_academico
from services.sige_ws import asistencia_envio, cliente as cliente_mod, servicio
from services.sige_ws.errores import SigeRed
from services.sige_ws.xml_parsers import RespOperacion, RespReporte, RespValidaAlumno

SECRETO = "token-secreto-router-123"
VARIABLES = ["SIGE_WS_CLIENTE_ID", "SIGE_WS_CONVENIO_ID", "SIGE_WS_CONVENIO_TOKEN", "SIGE_WS_URL_SEMILLA",
             "SIGE_WS_URL_VALIDA_ALUMNO", "SIGE_WS_URL_TIPO_ENSENANZA", "SIGE_WS_URL_CURSO", "SIGE_WS_URL_ASISTENCIA",
             "SIGE_WS_URL_REPORTE_ASISTENCIA", "SIGE_WS_NS_FS", "SIGE_WS_NS_DIDO"]
CURSO_FILA = (7, date.today().year, 17, 310, 1, "A", "1 medio a", "1° Medio A", ["1° Medio A"], 1, "12345678-5", "Prof")


class CursorFalso:
    def __init__(self, tabla=True, filas_bitacora=None):
        self.tabla, self.filas_bitacora = tabla, filas_bitacora or []
        self.sql = []
        self._f = None

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        self.sql.append((s, params))
        if "to_regclass" in s:
            self._f = [(self.tabla,)]
        elif "FROM matriculas.curso WHERE id_curso" in s:
            self._f = [CURSO_FILA]
        elif "RETURNING id" in s:
            self._f = [(99,)]
        elif "SELECT operacion, rbd, codigo_envio" in s:
            self._f = [("asistencia", "1520", "2027abc")]
        elif "FROM matriculas.sige_envio s" in s:
            self._f = self.filas_bitacora
        else:
            self._f = []

    def fetchone(self):
        return self._f[0] if self._f else None

    def fetchall(self):
        return self._f

    def close(self):
        pass


class ConexionFalsa:
    def __init__(self, cur):
        self.cur, self.commits, self.rollbacks = cur, 0, 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


class ClienteFalso:
    class config:
        ambiente = "certificacion"

    def __init__(self, error=None):
        self.error = error
        self.llamadas = []

    def probar_semilla(self):
        return True

    def valida_alumno(self, run, n, p, m):
        self.llamadas.append(("valida", run))
        return RespValidaAlumno(2, "no corresponde")

    def add_asistencia(self, anio, rbd, tipo, grado, fecha, cursos):
        self.llamadas.append(("asistencia", rbd, tipo, grado, fecha, cursos))
        if self.error:
            raise self.error
        return RespOperacion(1, "ok", [], "ENVIO-1")

    def reporte_asistencia(self, rbd, codigo):
        self.llamadas.append(("reporte", rbd, codigo))
        return RespReporte(1, "Asistencia procesada exitosamente.", [])


@pytest.fixture
def api(monkeypatch):
    from main import app
    for v in VARIABLES:
        monkeypatch.setattr(config, v, "")
    monkeypatch.setattr(config, "SIGE_WS_AMBIENTE", "certificacion")
    modulo_academico._TABLAS_EXISTENTES.discard("sige_envio")
    c = TestClient(app)

    def como(rol="admin_slep", id_est=None, alcance=None):
        u = {"sub": "ti@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": id_est, "alcance_cursos": alcance}
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: u
        return c

    def credenciales():
        monkeypatch.setattr(config, "SIGE_WS_CLIENTE_ID", "93")
        monkeypatch.setattr(config, "SIGE_WS_CONVENIO_ID", "188")
        monkeypatch.setattr(config, "SIGE_WS_CONVENIO_TOKEN", SECRETO)

    def bd(cur):
        conn = ConexionFalsa(cur)
        monkeypatch.setattr(servicio, "get_db_connection", lambda: conn)
        return conn

    c.como, c.credenciales, c.bd, c.monkeypatch = como, credenciales, bd, monkeypatch
    yield c
    app.dependency_overrides.clear()


RUTAS = [("get", "/sige/estado"), ("post", "/sige/probar-semilla"), ("post", "/sige/validar-alumno"),
         ("post", "/sige/asistencia/enviar"), ("get", "/sige/asistencia/reporte/1"), ("get", "/sige/bitacora"),
         ("post", "/sige/tipos-ensenanza/enviar"), ("post", "/sige/cursos/enviar")]


@pytest.mark.parametrize("rol", ["Colegio", "UATP", "Visualizador_SLEP", "Matriculador", "Docente_Jefe", "Visualizador_Colegio"])
def test_solo_ti_opera_la_integracion(api, rol):
    c = api.como(rol, id_est=None if rol in ("UATP", "Visualizador_SLEP") else 17)
    for metodo, ruta in RUTAS:
        r = getattr(c, metodo)(ruta, **({"json": {}} if metodo == "post" else {}))
        assert r.status_code == 403, (rol, ruta, r.status_code)


def test_estado_sin_credenciales_responde_200_sin_secretos(api):
    api.bd(CursorFalso(tabla=False))
    r = api.como().get("/sige/estado")
    assert r.status_code == 200
    j = r.json()
    assert j["configurado"] is False and "SIGE_WS_CONVENIO_TOKEN" in j["faltantes"]
    assert j["bitacora_disponible"] is False and j["migracion_pendiente"] == "apply_sige_envio_migration.py"
    assert j["urls"]["semilla"] == "http://certificacion.mineduc.cl/semilla"


def test_estado_con_credenciales_nunca_devuelve_el_valor(api):
    api.credenciales()
    api.bd(CursorFalso())
    r = api.como().get("/sige/estado")
    assert r.json()["configurado"] is True and r.json()["bitacora_disponible"] is True
    assert SECRETO not in r.text and "188" not in r.json()["variables"].values()
    assert set(r.json()["variables"].values()) == {True}


@pytest.mark.parametrize("metodo,ruta,cuerpo", [
    ("post", "/sige/probar-semilla", None),
    ("post", "/sige/validar-alumno", {"run": "12345678-5", "nombres": "A", "apellido_paterno": "B", "apellido_materno": "C"}),
    ("post", "/sige/asistencia/enviar", {"fecha": "2027-04-12", "id_curso": 7}),
    ("get", "/sige/asistencia/reporte/1", None),
    ("post", "/sige/tipos-ensenanza/enviar", {"establecimiento_id": 17, "anio": 2027, "cod_tipo_ensenanza": 310,
                                              "numero_autorizacion": 1, "fecha_autorizacion": "2027-01-01", "dry_run": False}),
])
def test_sin_credenciales_503_integracion_no_configurada(api, metodo, ruta, cuerpo):
    api.bd(CursorFalso())
    r = getattr(api.como(), metodo)(ruta, **({"json": cuerpo} if cuerpo is not None else {}))
    assert r.status_code == 503 and r.json()["detail"] == "Integración SIGE no configurada."


def test_probar_semilla_devuelve_solo_ok(api):
    api.credenciales()
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: ClienteFalso())
    r = api.como().post("/sige/probar-semilla")
    assert r.status_code == 200 and r.json() == {"ok": True, "ambiente": "certificacion"}


def test_validar_alumno_devuelve_codigo_y_glosa(api):
    api.credenciales()
    falso = ClienteFalso()
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: falso)
    r = api.como().post("/sige/validar-alumno", json={"run": "12.345.678-5", "nombres": "A", "apellido_paterno": "B", "apellido_materno": "C"})
    assert r.status_code == 200 and r.json() == {"codigo": 2, "glosa": "no corresponde", "valido": False}
    assert falso.llamadas == [("valida", (12345678, "5"))]


def test_validar_alumno_rechaza_ipe_y_run_invalido(api):
    api.credenciales()
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: ClienteFalso())
    for run in ("100123456789", "12345678-0"):
        r = api.como().post("/sige/validar-alumno", json={"run": run, "nombres": "A", "apellido_paterno": "B", "apellido_materno": "C"})
        assert r.status_code == 422


def test_enviar_asistencia_sin_tabla_503_con_migracion(api):
    api.credenciales()
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: ClienteFalso())
    api.bd(CursorFalso(tabla=False))
    r = api.como().post("/sige/asistencia/enviar", json={"fecha": date.today().isoformat(), "id_curso": 7})
    assert r.status_code == 503 and "apply_sige_envio_migration.py" in r.json()["detail"]


def test_bitacora_sin_tabla_503(api):
    api.bd(CursorFalso(tabla=False))
    r = api.como().get("/sige/bitacora")
    assert r.status_code == 503 and "apply_sige_envio_migration.py" in r.json()["detail"]


def test_enviar_asistencia_deja_bitacora_con_usuario_del_jwt(api):
    api.credenciales()
    falso = ClienteFalso()
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: falso)
    cur = CursorFalso()
    conn = api.bd(cur)
    item = {"id_curso": 7, "id_establecimiento": 17, "rbd": "1520", "anio": date.today().year, "cod_tipo_ensenanza": 310,
            "cod_grado": 1, "letra": "A", "presentes": [(12345678, "5")], "ausentes": [(20167845, "5")],
            "omitidos_sin_run": [{"id_estudiante": 3, "nombre": "X", "motivo": "sin RUN"}], "sin_registro": 0}
    api.monkeypatch.setattr(asistencia_envio, "preparar_cursos", lambda cur, cursos, fecha, hoy=None: ([item], []))
    r = api.como().post("/sige/asistencia/enviar", json={"fecha": date.today().isoformat(), "id_curso": 7, "usuario": 1, "id_usuario": 1})
    assert r.status_code == 200, r.text
    e = r.json()["envios"][0]
    assert e["codigo_envio"] == "ENVIO-1" and e["exito"] is True and e["omitidos_sin_run"] == 1
    insertar = [p for s, p in cur.sql if s.startswith("INSERT INTO matriculas.sige_envio")][0]
    assert insertar[-1] == 9 and insertar[0] == "asistencia" and insertar[1] == "1520"   # id_usuario del JWT, no del cuerpo
    assert conn.commits >= 1 and SECRETO not in r.text and SECRETO not in str(cur.sql)


def test_error_de_red_registra_en_bitacora_y_responde_502(api):
    api.credenciales()
    falso = ClienteFalso(error=SigeRed("sin conexión"))
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: falso)
    cur = CursorFalso()
    api.bd(cur)
    item = {"id_curso": 7, "id_establecimiento": 17, "rbd": "1520", "anio": date.today().year, "cod_tipo_ensenanza": 310,
            "cod_grado": 1, "letra": "A", "presentes": [(12345678, "5")], "ausentes": [],
            "omitidos_sin_run": [], "sin_registro": 0}
    api.monkeypatch.setattr(asistencia_envio, "preparar_cursos", lambda cur, cursos, fecha, hoy=None: ([item], []))
    r = api.como().post("/sige/asistencia/enviar", json={"fecha": date.today().isoformat(), "id_curso": 7})
    assert r.status_code == 502
    assert any(s.startswith("INSERT INTO matriculas.sige_envio") for s, _ in cur.sql)


def test_dia_no_lectivo_responde_422(api):
    api.credenciales()
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: ClienteFalso())
    api.bd(CursorFalso())
    def rechaza(cur, cursos, fecha, hoy=None):
        return [], [{"id_curso": 7, "curso": "1° Medio A", "motivo": "1° Medio A: es un día no lectivo (feriado); no se envía."}]
    api.monkeypatch.setattr(asistencia_envio, "preparar_cursos", rechaza)
    r = api.como().post("/sige/asistencia/enviar", json={"fecha": date.today().isoformat(), "id_curso": 7})
    assert r.status_code == 422 and "no lectivo" in r.json()["detail"]


def test_fecha_fuera_del_mes_responde_422(api):
    api.credenciales()
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: ClienteFalso())
    api.bd(CursorFalso())
    r = api.como().post("/sige/asistencia/enviar", json={"fecha": "2001-01-15", "id_curso": 7})
    assert r.status_code == 422


def test_enviar_exige_curso_o_colegio_pero_no_ambos(api):
    api.credenciales()
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: ClienteFalso())
    c = api.como()
    assert c.post("/sige/asistencia/enviar", json={"fecha": "2027-04-12"}).status_code == 422
    assert c.post("/sige/asistencia/enviar", json={"fecha": "2027-04-12", "id_curso": 1, "establecimiento_id": 2}).status_code == 422


def test_consultar_reporte_actualiza_el_estado(api):
    api.credenciales()
    falso = ClienteFalso()
    api.monkeypatch.setattr(cliente_mod, "obtener_cliente", lambda: falso)
    cur = CursorFalso()
    api.bd(cur)
    r = api.como().get("/sige/asistencia/reporte/5")
    assert r.status_code == 200 and r.json()["estado_reporte"] == 1 and r.json()["procesada"] is True
    assert falso.llamadas == [("reporte", "1520", "2027abc")]
    assert any(s.startswith("UPDATE matriculas.sige_envio SET estado_reporte") for s, _ in cur.sql)


def test_bitacora_lista_y_limita(api):
    fila = (1, "asistencia", "1520", 17, "Liceo", 7, 310, 1, date(2027, 4, 12), 1, "ok", "ENVIO-1", None, None, "msg", 9,
            None, None)
    cur = CursorFalso(filas_bitacora=[fila])
    api.bd(cur)
    c = api.como()
    r = c.get("/sige/bitacora?limit=20")
    assert r.status_code == 200 and r.json()[0]["codigo_envio"] == "ENVIO-1" and r.json()[0]["fecha"] == "2027-04-12"
    assert c.get("/sige/bitacora?limit=500").status_code == 422
    assert cur.sql[-1][1][-1] == 20


def test_tipos_y_cursos_son_dry_run_por_defecto(api):
    cur = CursorFalso()
    api.bd(cur)
    api.monkeypatch.setattr(asistencia_envio, "_rbd", lambda cur, i: "1520")
    api.monkeypatch.setattr(servicio, "_cursos_del_colegio", lambda cur, ide, anio: [
        {"id_curso": 1, "anio": 2027, "cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1° Medio A",
         "jornada": 1, "run_profesor_jefe": "12345678-5"},
        {"id_curso": 2, "anio": 2027, "cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "B", "curso_etiqueta": "1° Medio B",
         "jornada": None, "run_profesor_jefe": "12345678-5"},
        {"id_curso": 3, "anio": 2027, "cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "C", "curso_etiqueta": "1° Medio C",
         "jornada": 1, "run_profesor_jefe": None}])
    c = api.como()
    r = c.post("/sige/cursos/enviar", json={"establecimiento_id": 17, "anio": 2027})
    j = r.json()
    assert r.status_code == 200 and j["dry_run"] is True and [x["id_curso"] for x in j["a_enviar"]] == [1]
    assert {o["id_curso"] for o in j["omitidos"]} == {2, 3}
    t = c.post("/sige/tipos-ensenanza/enviar", json={"establecimiento_id": 17, "anio": 2027, "cod_tipo_ensenanza": 310,
                                                     "numero_autorizacion": 1, "fecha_autorizacion": "2027-01-01"})
    assert t.status_code == 200 and t.json()["dry_run"] is True
