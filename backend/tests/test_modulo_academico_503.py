"""Sin la migración aplicada, /academico/* responde 503 con el nombre del script pendiente y el resto de la API sigue."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import security
from services import calendario_service, estructura_service, modulo_academico


class CursorSinTablas:
    """Cursor falso: to_regclass devuelve NULL (la tabla no existe)."""

    def __init__(self, existentes=()):
        self.existentes = set(existentes)
        self.consultas = []
        self._ultimo = None

    def execute(self, sql, params=None):
        self.consultas.append((sql, params))
        if "to_regclass" in sql:
            tabla = params[0].split(".")[-1]
            self._ultimo = (tabla in self.existentes,)

    def fetchone(self):
        return self._ultimo

    def fetchall(self):
        return []

    def close(self):
        pass


class ConexionFalsa:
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


def test_exigir_tablas_lanza_503_con_la_migracion_pendiente():
    with pytest.raises(HTTPException) as e:
        modulo_academico.exigir_tablas(CursorSinTablas(), "curso")
    assert e.value.status_code == 503
    assert "apply_estructura_academica_migration.py" in e.value.detail
    assert "Módulo académico no disponible" in e.value.detail


def test_exigir_tablas_nombra_cada_migracion_una_vez():
    with pytest.raises(HTTPException) as e:
        modulo_academico.exigir_tablas(CursorSinTablas(), "colegio_regimen", "calendario_periodo", "curso")
    assert e.value.detail.count("apply_calendario_escolar_migration.py") == 1
    assert "apply_estructura_academica_migration.py" in e.value.detail


def test_solo_se_cachea_el_positivo():
    cur = CursorSinTablas(existentes={"curso"})
    modulo_academico.exigir_tablas(cur, "curso")
    modulo_academico.exigir_tablas(cur, "curso")
    assert len(cur.consultas) == 1  # la segunda vez no consulta
    # una tabla que no existía y se crea después se detecta sin reiniciar
    cur.existentes.add("asignatura")
    with pytest.raises(HTTPException):
        modulo_academico.exigir_tablas(CursorSinTablas(), "asignatura")
    modulo_academico.exigir_tablas(cur, "asignatura")


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    conexion = ConexionFalsa(CursorSinTablas())
    monkeypatch.setattr(calendario_service, "get_db_connection", lambda: conexion)
    monkeypatch.setattr(estructura_service, "get_db_connection", lambda: conexion)
    usuario = {"sub": "a@slepvalparaiso.cl", "rol": "Colegio", "id_usuario": 1, "id_establecimiento": 17, "alcance_cursos": None}
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("metodo,ruta,cuerpo", [
    ("get", "/academico/calendario?anio=2027", None),
    ("get", "/academico/regimen?anio=2027", None),
    ("put", "/academico/regimen?anio=2027", {"regimen": "semestral"}),
    ("get", "/academico/cursos?anio=2027", None),
    ("get", "/academico/asignaturas", None),
])
def test_endpoints_academicos_responden_503_sin_migracion(cliente, metodo, ruta, cuerpo):
    r = getattr(cliente, metodo)(ruta, **({"json": cuerpo} if cuerpo else {}))
    assert r.status_code == 503
    assert "falta aplicar la migración" in r.json()["detail"]


def test_el_resto_de_la_api_no_cambia(cliente):
    assert cliente.get("/").status_code == 200
