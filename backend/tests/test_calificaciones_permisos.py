"""Calificaciones del alumno: permisos por rol/colegio/curso y tolerancia a migración no aplicada. Sin BD."""
import pytest
from fastapi.testclient import TestClient

import security
from services import calificaciones_service, modulo_academico


class CursorFalso:
    """Responde por fragmento de SQL. `respuestas`: lista de (fragmento, filas)."""
    def __init__(self, respuestas):
        self.respuestas, self.ultimo = respuestas, []

    def execute(self, sql, params=None):
        self.ultimo = []
        for fragmento, filas in self.respuestas:
            if fragmento in sql:
                self.ultimo = list(filas)
                return

    def fetchone(self):
        return self.ultimo[0] if self.ultimo else None

    def fetchall(self):
        return list(self.ultimo)

    def close(self):
        pass


class ConexionFalsa:
    def __init__(self, cur):
        self.cur = cur

    def cursor(self):
        return self.cur

    def close(self):
        pass


def _instalar(monkeypatch, respuestas):
    cur = CursorFalso([("to_regclass", [(True,)])] + respuestas)
    monkeypatch.setattr(calificaciones_service, "get_db_connection", lambda: ConexionFalsa(cur))
    monkeypatch.setattr(modulo_academico, "_TABLAS_EXISTENTES", set())
    return cur


NOTAS = [(2025, "4° medio A", 17, 11224, "LENGUA", 5.5, None, False),
         (2025, "4° medio A", 17, 8, "EDUCACION FISICA", None, "MB", False),
         (2025, "4° medio A", 17, 9, "QUIMICA", 6.5, None, False)]
ALUMNO = ("SELECT e.id_estudiante", [(1,)])
USUARIO_COLEGIO = {"rol": "Colegio", "id_establecimiento": 17, "alcance_cursos": None}


def test_promedio_solo_con_notas_numericas():
    r = calificaciones_service.armar_respuesta(NOTAS)
    assert r["anios"][0]["promedio"] == 6.0
    assert [a["concepto"] for a in r["anios"][0]["asignaturas"] if a["concepto"]] == ["MB"]


def test_promedio_sin_notas_numericas_es_none():
    assert calificaciones_service.promedio([None, None]) is None


def test_colegio_ve_las_notas_de_su_alumno(monkeypatch):
    _instalar(monkeypatch, [ALUMNO, ("FROM matriculas.matricula WHERE", [(1,)]), ("FROM matriculas.calificacion_final c", NOTAS)])
    r = calificaciones_service.obtener_calificaciones("12.345.678-9", USUARIO_COLEGIO)
    assert r["anios"][0]["anio"] == 2025 and len(r["anios"][0]["asignaturas"]) == 3


def test_alumno_de_otro_colegio_da_403(monkeypatch):
    _instalar(monkeypatch, [ALUMNO])  # sin matrícula ni notas en el colegio 17
    with pytest.raises(Exception) as e:
        calificaciones_service.obtener_calificaciones("12.345.678-9", USUARIO_COLEGIO)
    assert e.value.status_code == 403


def test_alcance_por_curso_fuera_del_curso_da_403(monkeypatch):
    _instalar(monkeypatch, [("FROM matricula m", [(17, 2025, "4° medio B")])])
    usuario = {"rol": "Docente_Jefe", "id_establecimiento": 17, "alcance_cursos": frozenset({(2025, "4 medio a")})}
    with pytest.raises(Exception) as e:
        calificaciones_service.obtener_calificaciones("12.345.678-9", usuario)
    assert e.value.status_code == 403


def test_slep_ve_el_alumno_sin_filtrar_por_colegio(monkeypatch):
    cur = _instalar(monkeypatch, [ALUMNO, ("FROM matriculas.calificacion_final c", NOTAS)])
    r = calificaciones_service.obtener_calificaciones("12.345.678-9", {"rol": "UATP", "id_establecimiento": None, "alcance_cursos": None})
    assert len(r["anios"]) == 1 and cur is not None


def test_sin_migracion_responde_503_con_el_script_pendiente(monkeypatch):
    cur = CursorFalso([("to_regclass", [(False,)])])
    monkeypatch.setattr(calificaciones_service, "get_db_connection", lambda: ConexionFalsa(cur))
    monkeypatch.setattr(modulo_academico, "_TABLAS_EXISTENTES", set())
    with pytest.raises(Exception) as e:
        calificaciones_service.obtener_calificaciones("12.345.678-9", USUARIO_COLEGIO)
    assert e.value.status_code == 503 and "apply_calificaciones_migration.py" in e.value.detail


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    c = TestClient(app)
    visto = []
    monkeypatch.setattr(calificaciones_service, "obtener_calificaciones",
                        lambda rut, usuario, anio=None: visto.append((rut, anio)) or {"anios": []})
    c.visto = visto

    def como(rol, alcance=None):
        usuario = {"sub": "a@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": 17, "alcance_cursos": alcance}
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
        return c
    c.como = como
    yield c
    app.dependency_overrides.clear()


@pytest.mark.parametrize("rol", ["Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio", "UATP", "admin_slep"])
def test_endpoint_disponible_para_perfiles_con_pestana_estudiantes(cliente, rol):
    r = cliente.como(rol, frozenset({(2025, "4 medio a")}) if rol == "Docente_Jefe" else None).get(
        "/academico/estudiantes/12345678-9/calificaciones?anio=2025")
    assert r.status_code == 200 and cliente.visto[-1] == ("12345678-9", 2025)