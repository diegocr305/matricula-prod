"""Sin apply_oferta_educativa_migration.py aplicada: la oferta da 503 que nombra el script y el wizard degrada a 'sin_datos'."""
import pytest
from fastapi.testclient import TestClient
import security
from services import modulo_academico, oferta_service


class Cursor:
    """to_regclass segun `existentes`; el resto de consultas no devuelve filas."""
    def __init__(self, existentes=()):
        self.existentes = set(existentes)
        self._ultimo = None

    def execute(self, sql, params=None):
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


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    conexion = Conexion(Cursor(existentes={"curso"}))
    monkeypatch.setattr(oferta_service, "get_db_connection", lambda: conexion)
    usuario = {"sub": "a@slepvalparaiso.cl", "rol": "Colegio", "id_usuario": 1, "id_establecimiento": 17, "alcance_cursos": None}
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_la_tabla_apunta_a_su_migracion():
    assert modulo_academico.MIGRACION_DE["oferta_educativa"] == "apply_oferta_educativa_migration.py"


def test_ver_oferta_da_503_nombrando_la_migracion(cliente):
    r = cliente.get("/oferta?anio=2027")
    assert r.status_code == 503 and "apply_oferta_educativa_migration.py" in r.json()["detail"]


def test_guardar_da_503(cliente):
    fila = {"cod_tipo_ensenanza": 110, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1 A"}
    r = cliente.put("/oferta", json={"anio": 2027, "filas": [fila]})
    assert r.status_code == 503 and "apply_oferta_educativa_migration.py" in r.json()["detail"]


def test_copiar_da_503(cliente):
    assert cliente.post("/oferta/copiar-anio-anterior", json={"anio": 2027}).status_code == 503


def test_curso_destino_degrada_a_sin_datos(cliente):
    r = cliente.get("/oferta/curso-destino?anio=2027&curso=1%20Basico%20A")
    assert r.status_code == 200
    d = r.json()
    assert d["estado"] == "sin_datos" and d["no_disponible"] is True and d["avisos"] == []


def test_curso_destino_degrada_tambien_ante_un_fallo_inesperado(monkeypatch):
    def roto(*a, **k):
        raise RuntimeError("bd caida")
    monkeypatch.setattr(oferta_service, "_estado_curso_destino", roto)
    d = oferta_service.estado_curso_destino(17, 2027, "1 A")
    assert d["estado"] == "sin_datos" and d["no_disponible"] is True
