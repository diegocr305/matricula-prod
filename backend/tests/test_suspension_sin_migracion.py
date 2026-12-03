"""Sin apply_suspension_clases_migration.py aplicada: escribir da 503 que nombra el script; leer el calendario no falla."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import security
from services import calendario_service, modulo_academico, suspension_service

TABLAS_CALENDARIO = {"calendario_periodo", "calendario_dia_especial", "colegio_regimen", "calendario_modificacion"}


class Cursor:
    """to_regclass segun `existentes`; el resto de consultas no devuelve filas."""
    def __init__(self, existentes=()):
        self.existentes = set(existentes)
        self.consultas = []
        self._ultimo = None

    def execute(self, sql, params=None):
        self.consultas.append(sql)
        self._ultimo = (params[0].split(".")[-1] in self.existentes,) if "to_regclass" in sql else None

    def fetchone(self):
        return self._ultimo

    def fetchall(self):
        return []

    def close(self):
        pass


class Conexion:
    def __init__(self, cursor):
        self._cursor = cursor

    def cursor(self):
        return self._cursor

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


@pytest.fixture(autouse=True)
def limpiar_cache():
    modulo_academico._TABLAS_EXISTENTES.clear()
    yield
    modulo_academico._TABLAS_EXISTENTES.clear()


def test_las_tablas_apuntan_a_su_migracion():
    for t in ("calendario_suspension", "calendario_suspension_recuperacion"):
        assert modulo_academico.MIGRACION_DE[t] == "apply_suspension_clases_migration.py"


def test_existe_tabla_no_lanza_y_cachea_solo_el_positivo():
    cur = Cursor()
    assert modulo_academico.existe_tabla(cur, "calendario_suspension") is False
    cur.existentes.add("calendario_suspension")
    assert modulo_academico.existe_tabla(cur, "calendario_suspension") is True
    n = len(cur.consultas)
    assert modulo_academico.existe_tabla(cur, "calendario_suspension") is True
    assert len(cur.consultas) == n


def test_cargar_contexto_no_falla_si_falta_la_tabla_de_suspensiones():
    cur = Cursor(existentes=TABLAS_CALENDARIO)
    ctx = calendario_service.cargar_contexto(cur, 17, 2027)
    assert ctx["suspensiones"] == [] and ctx["modificaciones"] == []


def test_leer_suspensiones_sin_tabla_devuelve_lista_vacia():
    assert calendario_service.leer_suspensiones(Cursor(), 17, 2027) == []


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    conexion = Conexion(Cursor(existentes=TABLAS_CALENDARIO))
    monkeypatch.setattr(suspension_service, "get_db_connection", lambda: conexion)
    monkeypatch.setattr(calendario_service, "get_db_connection", lambda: conexion)
    usuario = {"sub": "a@slepvalparaiso.cl", "rol": "Colegio", "id_usuario": 1, "id_establecimiento": 17, "alcance_cursos": None}
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
    yield TestClient(app)
    app.dependency_overrides.clear()


SUSPENSION = {"anio": 2027, "fecha": "2027-04-20", "motivo": "Corte", "oficio_numero": "12", "oficio_fecha": "2027-04-21"}


def test_registrar_responde_503_nombrando_la_migracion(cliente):
    r = cliente.post("/suspensiones", json=SUSPENSION)
    assert r.status_code == 503
    assert "apply_suspension_clases_migration.py" in r.json()["detail"]


def test_listar_sin_migracion_devuelve_vacio(cliente):
    r = cliente.get("/suspensiones?anio=2027")
    assert r.status_code == 200 and r.json()["suspensiones"] == []


def test_las_demas_escrituras_dan_503(cliente):
    for metodo, ruta, cuerpo in (
        ("post", "/suspensiones/1/rex", {"rex_numero": "1"}),
        ("post", "/suspensiones/1/rechazo", {"motivo_rechazo": "x"}),
        ("delete", "/suspensiones/1", None),
    ):
        r = getattr(cliente, metodo)(ruta, **({"json": cuerpo} if cuerpo else {}))
        assert r.status_code == 503, ruta
        assert "apply_suspension_clases_migration.py" in r.json()["detail"]


def test_exigir_tablas_lanza_503():
    with pytest.raises(HTTPException) as e:
        modulo_academico.exigir_tablas(Cursor(), "calendario_suspension_recuperacion")
    assert e.value.status_code == 503
