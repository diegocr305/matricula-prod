import inspect

from services import matricula_service as ms


class Cur:
    def __init__(self):
        self.consultas = []

    def execute(self, sql, params=None):
        self.consultas.append((sql, params))


def test_bloqueo_usa_espacio_propio_y_el_id_del_alumno():
    cur = Cur()
    ms.bloquear_estudiante(cur, "123")
    assert cur.consultas == [("SELECT pg_advisory_xact_lock(%s, %s)", (ms.LOCK_CLASE_ESTUDIANTE, 123))]


def test_sin_alumno_no_bloquea():
    cur = Cur()
    ms.bloquear_estudiante(cur, None)
    assert cur.consultas == []


def test_crear_matricula_bloquea_al_alumno_antes_que_al_curso():
    fuente = inspect.getsource(ms.crear_nueva_matricula_db)
    i_alumno = fuente.index("bloquear_estudiante(cursor, matricula.id_estudiante)")
    i_curso = fuente.index("pg_advisory_xact_lock(hashtext(%s))")
    assert i_alumno < i_curso
