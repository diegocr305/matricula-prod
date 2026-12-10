"""El mismo curso con nombres distintos («Kinder A» y «2° nivel de Transicion (Kinder) A»): al confirmar la estructura se alinea
el texto de las matriculas por (tipo, grado, letra) y la pre-matricula usa la etiqueta del curso existente. Sin BD."""
import pytest

import reglas_proceso_anual  # noqa: F401  (carga el modulo igual que el resto de las pruebas del proceso)
from services import alineacion_curso_service as alin
from services import modulo_academico
from services import proceso_anual_service as pas
from services import proyeccion_service
from tests._proceso_fake import BD, fila_proceso, instalar
from tests.test_prematricula_anual import BD as BDPre, Cur as CurPre, fila, pa

ETIQUETA = "2° nivel de Transición (Kinder) A"
DIRECTOR = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 17}
FILA_KINDER = {"cod_tipo_ensenanza": 10, "cod_grado": 5, "letra": "A", "curso_etiqueta": ETIQUETA,
               "capacidad_autorizada": 40, "cupos_ofrecidos": 35}


class CursorMatriculas:
    """Cursor con una tabla de matriculas en memoria: aplica el filtro de colegio, anulada y el UPDATE."""

    def __init__(self, filas):
        self.filas = filas   # dicts: id, rbd, id_est, estado, curso, tipo, grado, letra
        self.updates = []
        self._res = []

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        self._res = []
        if s.startswith("SELECT m.id_matricula"):
            anio, id_est = params[0], params[1]
            anuladas_fuera = "<> 'Anulada'" in s
            for f in self.filas:
                if id_est is not None and f["id_est"] != id_est:
                    continue
                if anuladas_fuera and f["estado"] == "Anulada":
                    continue
                if (f["tipo"], f["grado"], f["letra"]) == (10, 5, "A"):
                    self._res.append((f["id"], f["rbd"], f["curso"], ETIQUETA, [ETIQUETA]))
        elif s.startswith("UPDATE matriculas.matricula SET curso"):
            self.updates.append(params)

    def fetchall(self):
        return list(self._res)


def _m(id_, curso, id_est=17, estado="Activa", rbd="1534"):
    return {"id": id_, "rbd": rbd, "id_est": id_est, "estado": estado, "curso": curso, "tipo": 10, "grado": 5, "letra": "A"}


def test_alinea_kinder_con_la_etiqueta_de_la_estructura():
    cur = CursorMatriculas([_m(1, "Kínder A")])
    cambios = alin.alinear_texto_curso(cur, 2027, id_establecimiento=17)
    assert [(c["id_matricula"], c["curso_anterior"], c["curso_nuevo"]) for c in cambios] == [(1, "Kínder A", ETIQUETA)]
    assert cur.updates == [(ETIQUETA, 1)]


def test_no_toca_anuladas_otros_colegios_ni_las_que_ya_coinciden():
    cur = CursorMatriculas([
        _m(1, "Kínder A", estado="Anulada"),
        _m(2, "Kínder A", id_est=99, rbd="1510"),
        _m(3, ETIQUETA),
        _m(4, "2° Nivel de Transición (Kinder) A"),   # variante de mayusculas: misma clave, no se reescribe
    ])
    cambios = alin.alinear_texto_curso(cur, 2027, id_establecimiento=17)
    assert cambios == [] and cur.updates == []


def test_sin_aplicar_solo_calcula():
    cur = CursorMatriculas([_m(1, "Kínder A")])
    assert len(alin.alinear_texto_curso(cur, 2027, id_establecimiento=17, aplicar=False)) == 1
    assert cur.updates == []


def test_confirmar_la_estructura_alinea_en_la_misma_transaccion_y_lo_registra(monkeypatch):
    bd = BD()
    instalar(monkeypatch, bd)
    monkeypatch.setattr(pas, "avisar_uatp", lambda *a, **k: 0)
    monkeypatch.setattr(proyeccion_service, "alertas_cur", lambda *a, **k: [])
    bd.cuando("FROM matriculas.proceso_anual", [fila_proceso("en_configuracion", confirmada=False)])
    bd.cuando("SELECT m.id_matricula", [(7, "1534", "Kínder A", ETIQUETA, [ETIQUETA]), (8, "1534", "Kínder A", ETIQUETA, None)])
    pas.guardar_estructura(DIRECTOR, 2027, 17, [FILA_KINDER], confirmar=True)
    ups = bd.ejecutado("UPDATE matriculas.matricula SET curso")
    assert [p for _, p in ups] == [(ETIQUETA, 7), (ETIQUETA, 8)]
    ev = bd.ejecutado("INSERT INTO matriculas.proceso_anual_evento")[0][1]
    assert ev[2] == "estructura_confirmada" and '"matriculas_alineadas": 2' in ev[4]
    # el alineado ocurre despues de crear el curso y antes del commit
    orden = bd.sqls
    i_curso = next(i for i, s in enumerate(orden) if s.startswith("INSERT INTO matriculas.curso"))
    i_upd = next(i for i, s in enumerate(orden) if s.startswith("UPDATE matriculas.matricula SET curso"))
    assert i_curso < i_upd and bd.commits == 1 and bd.rollbacks == 0


class CurPreConCursos(CurPre):
    def execute(self, sql, params=None):
        super().execute(sql, params)
        s = " ".join(sql.split())
        if s.startswith("SELECT cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta FROM curso"):
            self._res = list(self.bd.cursos)


@pytest.fixture
def bd_pre():
    estado = BDPre()
    estado.cursos = []
    estado.impartidos[17] = [10, 110]
    modulo_academico._TABLAS_EXISTENTES.clear()
    estado.tablas = {"curso"}
    yield estado
    modulo_academico._TABLAS_EXISTENTES.clear()


def _correr(bd):
    cur = CurPreConCursos(bd)
    cur.est = 17
    return pa.procesar_colegio(cur, 17, 2026, 2027, True)


def test_prematricula_usa_la_etiqueta_del_curso_existente(bd_pre):
    bd_pre.alumnos[17] = [fila(1, 100, 4, 10, "A")]   # pre-kinder A -> kinder A
    bd_pre.cursos = [(10, 5, "A", ETIQUETA)]
    _correr(bd_pre)
    assert [p[5] for p in bd_pre.inserts] == [ETIQUETA]


def test_prematricula_sin_curso_en_la_estructura_usa_la_etiqueta_generica(bd_pre):
    bd_pre.alumnos[17] = [fila(1, 100, 4, 10, "A")]
    bd_pre.cursos = [(10, 5, "B", "Otro B")]
    _correr(bd_pre)
    assert len(bd_pre.inserts) == 1
    assert bd_pre.inserts[0][5] == pa.rp.construir_curso(pa.rp.etiqueta_grado_curso(10, 5), "A")
