import pytest
from fastapi import HTTPException

from services import estudiante_service as es
from services import identidad_persona as ip


class CursorFalso:
    """Cursor simulado: responde las consultas en orden y registra los parámetros."""

    def __init__(self, filas):
        self.filas = list(filas)
        self.ejecutadas = []

    def execute(self, sql, params=None):
        self.ejecutadas.append((sql, params))

    def fetchone(self):
        return self.filas.pop(0) if self.filas else None

    def close(self):
        pass


class ConexionFalsa:
    def __init__(self, cur):
        self.cur = cur

    def cursor(self):
        return self.cur

    def close(self):
        pass


FILA = (7, "13851438-2", "Andrés", "Moya", "Silva", "Calle 1", "912345678", "a@b.cl", 2)


def _parchar(monkeypatch, cur):
    monkeypatch.setattr(es, "get_db_connection", lambda: ConexionFalsa(cur))


def test_buscar_con_puntos_y_guion_encuentra_persona(monkeypatch):
    cur = CursorFalso([FILA, ("22345678",)])
    _parchar(monkeypatch, cur)
    r = es.buscar_apoderado_por_rut_db("13.851.438-2")
    assert r["existe"] is True
    assert r["nombres_apoderado"] == "Andrés"
    assert r["correo_apoderado"] == "a@b.cl" and r["correo"] == "a@b.cl"
    assert r["telefono_fijo"] == "22345678"
    # Se consultó por el RUT normalizado, no por el texto tipeado.
    assert cur.ejecutadas[0][1] == ("13851438-2",)


def test_buscar_rut_inexistente(monkeypatch):
    _parchar(monkeypatch, CursorFalso([None]))
    assert es.buscar_apoderado_por_rut_db("11.111.111-1") == {"existe": False}


def test_guardar_con_nombre_distinto_responde_409_sin_sobrescribir():
    cur = CursorFalso([("13851438-2", "Andres", "Moya", "Silva")])
    with pytest.raises(HTTPException) as e:
        ip.verificar_identidad(cur, 7, "Diego", "Amones", "", "del apoderado titular")
    assert e.value.status_code == 409
    # Solo se leyó: ninguna sentencia de escritura.
    assert all(s.lstrip().upper().startswith("SELECT") for s, _ in cur.ejecutadas)


def test_run_invalido_nuevo_responde_422():
    cur = CursorFalso([None])
    with pytest.raises(HTTPException) as e:
        es._exigir_run_apoderado_nuevo(cur, "12.345.678-9", "12345678-9", "del apoderado titular")
    assert e.value.status_code == 422


def test_run_valido_pasa_sin_consultar():
    cur = CursorFalso([])
    es._exigir_run_apoderado_nuevo(cur, "12.345.678-5", "12345678-5", "del apoderado titular")
    assert cur.ejecutadas == []


def test_run_historico_ya_registrado_se_acepta():
    cur = CursorFalso([(1,)])
    es._exigir_run_apoderado_nuevo(cur, "12345678-9", "12345678-9", "del apoderado titular")
