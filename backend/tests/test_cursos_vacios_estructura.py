"""Cursos de la estructura confirmada (oferta_educativa) sin matriculas: opciones de filtro y cambio de curso (sin BD)."""
from services import matricula_service, oferta_service, modulo_academico
from filtros_curso import cursos_por_anio_y_plan
from tests.test_cambio_curso_admision import _Con, _fila, _preparar, USUARIO_DIRECTOR


class _CurOferta:
    def __init__(self, filas, tabla=True):
        self.filas, self.tabla, self.ultimo = filas, tabla, ""

    def execute(self, sql, params=()):
        self.ultimo = " ".join(sql.split())

    def fetchall(self):
        if "FROM matriculas.oferta_educativa" in self.ultimo:
            return self.filas
        if "catalogo_tipo_ensenanza" in self.ultimo:
            return [(310, "Enseñanza Media H-C")]
        return []


def _con_tabla(monkeypatch, existe=True):
    monkeypatch.setattr(modulo_academico, "existe_tabla", lambda cur, t: existe)


def test_curso_vacio_de_la_oferta_entra_a_las_opciones(monkeypatch):
    _con_tabla(monkeypatch)
    cur = _CurOferta([(2027, 310, "1° Medio E"), (2027, 310, "1° medio A")])
    anios, planes = {2026}, {310: "Media"}
    filas = [(2027, 310, "1° Medio A"), (2027, 310, "1° Medio B")]
    matricula_service.agregar_estructura_oferta(cur, 17, None, anios, planes, filas)
    r = cursos_por_anio_y_plan(filas)
    assert r["cursos_por_anio_plan"]["2027|310"] == ["1° Medio A", "1° Medio B", "1° Medio E"]
    assert 2027 in anios


def test_plan_que_solo_existe_en_la_oferta_se_agrega(monkeypatch):
    _con_tabla(monkeypatch)
    cur = _CurOferta([(2027, 310, "1° Medio E")])
    anios, planes, filas = set(), {}, []
    matricula_service.agregar_estructura_oferta(cur, 17, None, anios, planes, filas)
    assert planes == {310: "Enseñanza Media H-C"} and filas == [(2027, 310, "1° Medio E")]


def test_sin_tabla_de_oferta_no_agrega_nada(monkeypatch):
    _con_tabla(monkeypatch, existe=False)
    anios, planes, filas = set(), {}, []
    matricula_service.agregar_estructura_oferta(_CurOferta([(2027, 310, "X")]), 17, None, anios, planes, filas)
    assert filas == [] and planes == {} and anios == set()


def test_cambio_a_curso_solo_en_oferta_guarda_curso_grado_y_letra_coherentes(monkeypatch):
    class _Req:
        nuevo_curso = "1° Medio E"
        cod_tipo_ensenanza = 310
        motivo_cambio_curso = None
        correo_destino = None

    log = _preparar(monkeypatch, _fila(2027, "Activa"))
    # la tabla `curso` no tiene el 1° Medio E: se interpreta el texto
    monkeypatch.setattr(oferta_service, "exigir_vacante_curso", lambda *a, **k: None)

    class _CurSinCurso(_Con):
        def cursor(self):
            c = super().cursor()
            c.fetchall = lambda: []
            return c

    monkeypatch.setattr(matricula_service, "get_db_connection", lambda: _CurSinCurso(_fila(2027, "Activa"), log))
    r = matricula_service.registrar_cambio_curso_db(1, _Req(), USUARIO_DIRECTOR)
    assert r["status"] == "success"
    _sql, params = next((s, p) for s, p in log if s.startswith("UPDATE matricula"))
    nuevo_cod, curso, _corr, grado, letra, nivel = params[:6]
    assert (nuevo_cod, curso, grado, letra) == (310, "1° Medio E", 1, "E")
    assert nivel == "Educación Media"
