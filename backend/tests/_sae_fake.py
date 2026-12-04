"""Doble de BD para las pruebas SAE (sin red ni Postgres): cursor que responde segun el SQL y guarda lo que se ejecuta."""
import pytest
import database
from services import modulo_academico

ANIO = 2027
EST = 17
TABLAS_SAE = ("sae_carga", "sae_resultado", "sae_excepcion", "aviso_usuario")


class BD:
    def __init__(self):
        self.tablas = set(TABLAS_SAE)
        self.lista = True
        self.resultados = {}          # run -> (run, nombre, estado_sae, estado_original, tipo, grado, texto, jornada)
        self.contactos = {}           # run -> (nombre_apoderado, celular, email)
        self.run_ipe = "12345678-5"
        self.id_estudiante = 10
        self.estudiante_existe = False
        self.previas = []             # (id_est, anio, estado, estado_renovacion)
        self.cursos_alumno = []       # (anio, curso)
        self.exc_abierta = None       # (id, estado, motivo)
        self.exc_fila = None          # (id, id_establecimiento, estado, id_usuario_solicita, nombre_alumno)
        self.exc_pg_error = None
        self.matricula_fila = None    # para no-renueva: (id_estudiante, id_est, anio, estado_renov, run)
        self.sqls = []
        self.params = []
        self.commits = 0
        self.rollbacks = 0

    def ejecutado(self, fragmento):
        return [(s, p) for s, p in zip(self.sqls, self.params) if fragmento in s]


class Cur:
    def __init__(self, bd):
        self.bd = bd
        self._res = []

    def execute(self, sql, params=None):
        bd = self.bd
        s = " ".join(sql.split())
        bd.sqls.append(s)
        bd.params.append(params)
        self._res = []
        if "to_regclass" in s:
            self._res = [(str(params[0]).split(".")[-1] in bd.tablas,)]
        elif s.startswith("SELECT id, archivo, sha256"):
            self._res = [(1, "lista.xlsx", "x" * 64, 10, 6, 3, 1, 0, 0, None)] if bd.lista else []
        elif s.startswith("SELECT run, nombre, estado_sae, estado_original"):
            for run in params[2]:
                if run in bd.resultados:
                    self._res = [bd.resultados[run]]
                    break
        elif s.startswith("SELECT run, nombre, estado_sae, cod_tipo_ensenanza"):
            for run in params[2]:
                if run in bd.resultados:
                    r = bd.resultados[run]
                    ap = bd.contactos.get(run, (None, None, None))
                    self._res = [(r[0], r[1], r[2], r[4], r[5], r[6], r[7], ap[0], ap[1], ap[2])]
                    break
        elif s.startswith("SELECT run_ipe FROM estudiante"):
            self._res = [(bd.run_ipe,)]
        elif s.startswith("SELECT id_estudiante FROM estudiante WHERE run_ipe = ANY"):
            self._res = [(bd.id_estudiante,)] if bd.estudiante_existe else []
        elif s.startswith("SELECT id_establecimiento, anio_escolar, estado, estado_renovacion FROM matricula"):
            self._res = list(bd.previas)
        elif s.startswith("SELECT anio_escolar, curso FROM matricula"):
            self._res = list(bd.cursos_alumno)
        elif s.startswith("SELECT id_estudiante, cod_tipo_ensenanza, cod_grado FROM matricula"):
            self._res = [(bd.id_estudiante, 310, 1)]
        elif s.startswith("SELECT id, estado, motivo FROM sae_excepcion"):
            self._res = [bd.exc_abierta] if bd.exc_abierta else []
        elif s.startswith("INSERT INTO sae_excepcion"):
            if bd.exc_pg_error:
                raise bd.exc_pg_error
            self._res = [(55,)]
        elif "FROM sae_excepcion WHERE id = %s FOR UPDATE" in s or s.startswith("SELECT id, id_establecimiento, estado"):
            self._res = [bd.exc_fila] if bd.exc_fila else []
        elif "FROM usuario u LEFT JOIN acceso_establecimiento" in s:
            self._res = [(1, "dir@slepvalparaiso.cl", "Colegio"), (2, "mat@slepvalparaiso.cl", "Matriculador")]
        elif s.startswith("SELECT m.id_estudiante, m.id_establecimiento, m.anio_escolar, m.estado_renovacion, e.run_ipe"):
            self._res = [bd.matricula_fila] if bd.matricula_fila else []
        elif s.startswith("SELECT estado_renovacion FROM matricula"):
            self._res = [(bd.matricula_fila[3],)]
        elif s.startswith("SELECT id_establecimiento, nombre, rbd FROM establecimiento"):
            self._res = [(EST, "Liceo Maritimo", "1520")]
        elif "FROM matricula m LEFT JOIN establecimiento" in s:
            self._res = []
        elif "MAX(numero_correlativo)" in s:
            self._res = [(0,)]
        elif s.startswith("INSERT INTO matricula"):
            self._res = [(900,)]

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


def fila_resultado(run, estado="nuevo", original=None, tipo=310, grado=1, nombre="ANA PEREZ SOTO"):
    return (run, nombre, estado, original or estado, tipo, grado, f"{grado}° medio", "mañana")


@pytest.fixture
def bd(monkeypatch):
    estado = BD()
    modulo_academico._TABLAS_EXISTENTES.clear()
    monkeypatch.setattr(database, "get_db_connection", lambda: Conn(estado))
    from services import sae_service
    monkeypatch.setattr(sae_service, "get_db_connection", lambda: Conn(estado))
    yield estado
    modulo_academico._TABLAS_EXISTENTES.clear()


def usuario(rol="Colegio", est=EST, id_usuario=7, alcance=None):
    return {"rol": rol, "id_establecimiento": est, "id_usuario": id_usuario, "nombre": "Funcionario", "alcance_cursos": alcance}
