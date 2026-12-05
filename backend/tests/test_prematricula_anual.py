"""Pre-matricula anual (produccion/21_prematricula_anual.py) con cursor simulado, sin BD."""
import importlib.util
from pathlib import Path

import pytest

from services import modulo_academico

RUTA = Path(__file__).resolve().parent.parent / "produccion" / "21_prematricula_anual.py"
spec = importlib.util.spec_from_file_location("prematricula_anual", RUTA)
pa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pa)


class BD:
    def __init__(self):
        self.origen = {}            # id_est -> lista de filas origen
        self.destino = []           # (id_estudiante, estado_renovacion)
        self.tablas = set()
        self.lista = False
        self.resultados = {}        # run -> estado_sae
        self.sqls = []
        self.params = []
        self.commits = 0
        self.rollbacks = 0
        self.establecimientos = []
        self.alumnos = {}           # id_est -> filas origen (como las devuelve el SELECT)
        self.impartidos = {}        # id_est -> tipos
        self.destino_por_est = {}   # id_est -> ids de estudiantes con matricula destino
        self.inserts = []
        self.updates = []

    def escritos(self):
        return [s for s in self.sqls if s.startswith("INSERT") or s.startswith("UPDATE")]


class Cur:
    def __init__(self, bd):
        self.bd = bd
        self._res = []
        self.est = None

    def execute(self, sql, params=None):
        bd = self.bd
        s = " ".join(sql.split())
        bd.sqls.append(s)
        bd.params.append(params)
        self._res = []
        if "to_regclass" in s:
            self._res = [(str(params[0]).split(".")[-1] in bd.tablas,)]
        elif s.startswith("SELECT id_establecimiento, rbd FROM establecimiento"):
            self._res = list(bd.establecimientos)
        elif s.startswith("SELECT m.id_matricula"):
            self.est = params[1]
            self._res = list(bd.alumnos.get(params[1], []))
        elif s.startswith("SELECT id_estudiante FROM matricula"):
            self._res = [(i,) for i in bd.destino_por_est.get(params[1], [])]
        elif s.startswith("SELECT DISTINCT cod_tipo_ensenanza FROM matricula"):
            self._res = [(t,) for t in bd.impartidos.get(params[1], [])]
        elif s.startswith("SELECT DISTINCT cod_tipo_ensenanza FROM oferta_educativa"):
            self._res = []
        elif s.startswith("SELECT id, archivo, sha256"):
            self._res = [(1, "l.xlsx", "x" * 64, 3, 1, 1, 1, 0, 0, None)] if bd.lista else []
        elif s.startswith("SELECT run, nombre, estado_sae, estado_original"):
            self._res = [(run, "N", est, est, 310, 1, "1", "m") for run, est in bd.resultados.items()]
        elif s.startswith("INSERT INTO matricula"):
            bd.inserts.append(params)
            # lo creado hoy es idempotencia de la siguiente corrida
            bd.destino_por_est.setdefault(self.est or 0, []).append(params[1])
        elif s.startswith("UPDATE matricula"):
            bd.updates.append((s, params))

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


EST = 17


def fila(id_mat, id_est, grado, tipo, letra, renov="Por renovar", run="12345678-5"):
    return (id_mat, id_est, grado, tipo, letra, f"{grado}° x {letra}", renov, run)


@pytest.fixture
def bd(monkeypatch):
    estado = BD()
    modulo_academico._TABLAS_EXISTENTES.clear()
    estado.establecimientos = [(EST, "1520"), (18, "1506")]
    estado.impartidos[EST] = [110, 310]
    estado.impartidos[18] = [110]
    import database
    monkeypatch.setattr(database, "get_db_connection", lambda: Conn(estado))
    yield estado
    modulo_academico._TABLAS_EXISTENTES.clear()


def correr(bd, aplicar, est=EST):
    cur = Cur(bd)
    cur.est = est
    return pa.procesar_colegio(cur, est, 2026, 2027, aplicar)


def test_crea_promovido_y_egresa(bd):
    bd.alumnos[EST] = [fila(1, 100, 7, 110, "A"), fila(2, 101, 4, 310, "B", renov=None), fila(3, 102, 8, 110, "A")]
    r = correr(bd, True)
    assert r["a_crear"] == 2 and r["egresan"] == 1
    cursos = sorted(p[5] for p in bd.inserts)
    assert cursos == ["1° Medio A", "8° Básico A"]
    assert any("estado_renovacion = 'Egresado'" in s for s, _ in bd.updates)
    assert bd.updates[0][1] == ([2],)


def test_segunda_corrida_crea_cero(bd):
    bd.alumnos[EST] = [fila(1, 100, 7, 110, "A"), fila(3, 102, 8, 110, "A")]
    primera = correr(bd, True)
    assert primera["a_crear"] == 2
    segunda = correr(bd, True)
    assert segunda["a_crear"] == 0 and segunda["omitidos_existentes"] == 2
    assert len(bd.inserts) == 2


def test_no_pisa_estados_avanzados_ni_estudiantes_con_destino(bd):
    bd.alumnos[EST] = [fila(1, 100, 7, 110, "A"), fila(2, 101, 7, 110, "A"), fila(3, 102, 7, 110, "A")]
    # estudiantes con matricula destino en Pendiente firma / Firmada / No renueva: el script no los toca
    bd.destino_por_est[EST] = [100, 101, 102]
    r = correr(bd, True)
    assert r["a_crear"] == 0 and r["omitidos_existentes"] == 3
    assert bd.escritos() == []


def test_se_va_no_se_crea_con_lista_y_se_crea_sin_lista(bd):
    bd.alumnos[EST] = [fila(1, 100, 7, 110, "A", run="11111111-1"), fila(2, 101, 7, 110, "A", run="22222222-2")]
    bd.tablas = {"sae_carga", "sae_resultado"}
    bd.lista = True
    bd.resultados = {"11111111-1": "se_va", "22222222-2": "continua"}
    r = correr(bd, False)
    assert r["a_crear"] == 1 and r["omitidos_se_va"] == 1 and r["hay_lista_sae"] is True
    bd.lista = False
    modulo_academico._TABLAS_EXISTENTES.clear()
    r = correr(bd, False)
    assert r["a_crear"] == 2 and r["omitidos_se_va"] == 0 and r["hay_lista_sae"] is False


def test_dry_run_no_escribe_y_main_hace_rollback(bd, capsys):
    bd.alumnos[EST] = [fila(1, 100, 7, 110, "A"), fila(2, 101, 4, 310, "A", renov=None)]
    assert pa.main(["--rbd", "1520"]) == 0
    assert bd.escritos() == []
    assert bd.commits == 0 and bd.rollbacks >= 1
    salida = capsys.readouterr().out
    assert "DRY-RUN" in salida and "Diagnostico de pares" in salida and "(110, 7)" in salida
    assert "12345678" not in salida


def test_todos_recorre_varios_colegios_con_resumen(bd, capsys):
    bd.alumnos[EST] = [fila(1, 100, 7, 110, "A")]
    bd.alumnos[18] = [fila(5, 200, 3, 110, "A"), fila(6, 201, 3, 110, "B")]
    assert pa.main(["--todos", "--apply"]) == 0
    assert bd.commits == 2
    assert len(bd.inserts) == 3
    salida = capsys.readouterr().out
    assert "RBD 1520" in salida and "RBD 1506" in salida and "TOTAL 2 colegio(s): crear 3" in salida


def test_excluir_rbd_y_rbd_inexistente(bd, capsys):
    bd.alumnos[EST] = [fila(1, 100, 7, 110, "A")]
    bd.alumnos[18] = [fila(5, 200, 3, 110, "A")]
    assert pa.main(["--todos", "--excluir-rbd", "1520"]) == 0
    assert "colegios: 1" in capsys.readouterr().out
    assert pa.main(["--rbd", "9999"]) == 1


def test_egreso_por_nivel_no_impartido_deja_observacion(bd):
    bd.alumnos[18] = [fila(7, 300, 8, 110, "A")]
    r = correr(bd, True, est=18)
    assert r["egresan_establecimiento"] == 1 and r["a_crear"] == 0
    sql, params = bd.updates[0]
    assert "observaciones" in sql and params[0] == "[Egresa del establecimiento]" and params[2] == [7]
    assert bd.inserts == []


def test_excluidos_y_sin_regla_se_informan_y_no_se_crean(bd):
    bd.alumnos[EST] = [fila(1, 100, 1, 363, "A"), fila(2, 101, 2, 10, "A"), fila(3, 102, 7, 110, "A")]
    r = correr(bd, True)
    assert r["excluidos"][363] == 1 and r["sin_regla"][(10, 2)] == 1 and r["a_crear"] == 1


def test_egresado_o_no_renueva_no_se_vuelve_a_marcar(bd):
    bd.alumnos[EST] = [fila(1, 100, 4, 310, "A", renov="Egresado"), fila(2, 101, 4, 310, "A", renov="No renueva")]
    r = correr(bd, True)
    assert r["egresan"] == 0 and bd.escritos() == []


def test_apply_prematricula_2027_delega_en_rbd_1520(monkeypatch):
    import apply_prematricula_2027 as envoltorio
    llamadas = []

    class Falso:
        @staticmethod
        def main(args):
            llamadas.append(args)
            return 0

    monkeypatch.setattr(envoltorio, "_cargar_script", lambda: Falso)
    assert envoltorio.main([]) == 0 and envoltorio.main(["--apply"]) == 0
    assert llamadas[0][:2] == ["--rbd", "1520"] and "--apply" not in llamadas[0]
    assert "--apply" in llamadas[1]


def test_egreso_no_pisa_estados_de_firma_del_origen(bd):
    bd.alumnos[EST] = [fila(1, 100, 4, 310, "A", renov="Pendiente firma"), fila(2, 101, 4, 310, "A", renov="Firmada")]
    r = correr(bd, True)
    assert r["egresan"] == 0 and bd.escritos() == []
