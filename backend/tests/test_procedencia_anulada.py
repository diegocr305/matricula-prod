"""La procedencia del alumno no debe tomar una matricula anulada (error de registro) como curso ya cursado."""
import services.matricula_service as ms


class CurFalso:
    def __init__(self):
        self.sql = ""

    def execute(self, sql, params=None):
        self.sql = sql

    def fetchone(self):
        return None

    def close(self):
        pass


class ConnFalsa:
    def __init__(self, cur):
        self._cur = cur

    def cursor(self):
        return self._cur

    def close(self):
        pass


def test_procedencia_excluye_matriculas_anuladas(monkeypatch):
    cur = CurFalso()
    monkeypatch.setattr(ms, "get_db_connection", lambda: ConnFalsa(cur))
    r = ms.obtener_colegio_procedencia_db("25982131-2")
    assert r["encontrado"] is False
    assert "<> 'Anulada'" in cur.sql
