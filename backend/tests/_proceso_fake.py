"""Doble de BD para las pruebas del proceso anual (sin red ni Postgres): el cursor responde segun un fragmento del SQL
y guarda lo que se ejecuta."""
import pytest
from services import modulo_academico
from services import proceso_anual_service as pas
TABLAS_PROCESO = ("proceso_anual", "proceso_anual_evento", "oferta_educativa", "curso")
def fila_proceso(estado="en_configuracion", confirmada=True, sae="pendiente", motivo=None):
    """Tupla en el orden de pas._COLS_FILA."""
    import datetime
    ahora = datetime.datetime(2026, 12, 1, 10, 0) if confirmada else None
    return (estado, ahora, 9 if confirmada else None, sae, motivo, None, None, None, None)
class BD:
    def __init__(self, tablas=TABLAS_PROCESO):
        self.tablas = set(tablas)
        self.reglas = []          # (fragmento, resultado o funcion(params))
        self.sqls = []
        self.params = []
        self.commits = 0
        self.rollbacks = 0
    def cuando(self, fragmento, resultado):
        self.reglas.append((fragmento, resultado))
        return self
    def ejecutado(self, fragmento):
        return [(s, p) for s, p in zip(self.sqls, self.params) if fragmento in s]
class Cur:
    def __init__(self, bd):
        self.bd = bd
        self._res = []
        self.rowcount = 0
    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        self.bd.sqls.append(s)
        self.bd.params.append(params)
        self._res = []
        self.rowcount = 1
        if "to_regclass" in s:
            self._res = [(str(params[0]).split(".")[-1] in self.bd.tablas,)]
            return
        for fragmento, resultado in self.bd.reglas:
            if fragmento in s:
                self._res = resultado(params) if callable(resultado) else resultado
                break
    def fetchone(self):
        return self._res[0] if self._res else None
    def fetchall(self):
        return list(self._res)
    def close(self):
        pass
class Conn:
    def __init__(self, bd):
        self.bd = bd
    def cursor(self):
        return Cur(self.bd)
    def commit(self):
        self.bd.commits += 1
    def rollback(self):
        self.bd.rollbacks += 1
    def close(self):
        pass
def instalar(monkeypatch, bd):
    """Cache de tablas limpio (solo guarda positivos) y conexion simulada en los servicios del proceso anual."""
    monkeypatch.setattr(modulo_academico, "_TABLAS_EXISTENTES", set())
    monkeypatch.setattr(pas, "get_db_connection", lambda: Conn(bd))
    from services import proyeccion_service
    monkeypatch.setattr(proyeccion_service, "get_db_connection", lambda: Conn(bd))
    return bd
@pytest.fixture
def cur_vacio(monkeypatch):
    bd = BD()
    monkeypatch.setattr(modulo_academico, "_TABLAS_EXISTENTES", set())
    return Cur(bd), bd
