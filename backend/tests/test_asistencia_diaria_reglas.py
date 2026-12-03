"""Reglas puras de la asistencia diaria: ventana de edición por rol, fechas futuras, días no lectivos."""
from datetime import date

import pytest
from fastapi import HTTPException

import reglas_asistencia as r
from services import asistencia_diaria_service as svc

HOY = date(2027, 4, 15)  # jueves
PREVIOS = [date(2027, 4, 14), date(2027, 4, 13), date(2027, 4, 12), date(2027, 4, 9), date(2027, 4, 8)]


def test_constante_de_ventana():
    assert r.VENTANA_EDICION_DIAS_LECTIVOS == 3


@pytest.mark.parametrize("rol", ["Docente_Jefe", "Matriculador"])
def test_ventana_profesor_jefe_y_matriculador(rol):
    assert r.puede_editar_fecha(rol, HOY, HOY, PREVIOS)
    assert r.puede_editar_fecha(rol, date(2027, 4, 12), HOY, PREVIOS)  # tercer día lectivo anterior
    assert not r.puede_editar_fecha(rol, date(2027, 4, 9), HOY, PREVIOS)  # cuarto: fuera
    assert "ventana" in r.razon_no_editable(rol, date(2027, 4, 9), HOY, PREVIOS)


def test_ventana_cuenta_dias_lectivos_no_corridos():
    # el fin de semana no cuenta: el lunes 12 sigue dentro aunque hayan pasado 3 días corridos+
    assert r.ventana_inicio(HOY, PREVIOS) == date(2027, 4, 12)
    assert r.ventana_inicio(HOY, []) is None


def test_sin_dias_previos_solo_hoy():
    assert r.puede_editar_fecha("Matriculador", HOY, HOY, [])
    assert not r.puede_editar_fecha("Matriculador", date(2027, 4, 14), HOY, [])


def test_director_edita_cualquier_dia_lectivo_pasado_del_anio():
    assert r.puede_editar_fecha("Colegio", date(2027, 3, 10), HOY, PREVIOS)
    assert not r.puede_editar_fecha("Colegio", date(2026, 12, 10), HOY, PREVIOS)


@pytest.mark.parametrize("rol", ["Colegio", "Matriculador", "Docente_Jefe"])
def test_fecha_futura_nunca(rol):
    assert not r.puede_editar_fecha(rol, date(2027, 4, 16), HOY, PREVIOS)
    assert "futura" in r.razon_no_editable(rol, date(2027, 4, 16), HOY, PREVIOS)


@pytest.mark.parametrize("rol", ["Colegio", "Matriculador", "Docente_Jefe"])
def test_dia_no_lectivo_nunca(rol):
    assert not r.puede_editar_fecha(rol, HOY, HOY, PREVIOS, motivo_no_lectivo="feriado")


@pytest.mark.parametrize("rol", ["admin_slep", "UATP", "Visualizador_Colegio", "Visualizador_SLEP", None])
def test_roles_de_solo_lectura_no_editan(rol):
    assert not r.puede_editar_fecha(rol, HOY, HOY, PREVIOS)


# ---- servicio: validaciones previas a escribir (sin BD real)
CURSO = {"id_curso": 5, "anio": 2027, "id_establecimiento": 17, "cod_tipo_ensenanza": 310, "cod_grado": 1,
         "letra": "A", "curso_textos": ["1° Medio A"], "curso_clave": "1 medio a", "curso_etiqueta": "1° Medio A"}
USUARIO = {"rol": "Docente_Jefe", "id_usuario": 9, "id_establecimiento": 17}


class _Cur:
    def __init__(self, filas_alumnos):
        self.filas_alumnos = filas_alumnos
        self.sql = []
    def execute(self, sql, params=None):
        self.sql.append(sql)
    def fetchone(self):
        return (1,)
    def fetchall(self):
        return []
    def close(self):
        pass


class _Conn:
    def __init__(self):
        self.cur = _Cur([])
        self.rollbacks = 0
    def cursor(self):
        return self.cur
    def commit(self):
        pass
    def rollback(self):
        self.rollbacks += 1
    def close(self):
        pass


@pytest.fixture
def servicio(monkeypatch):
    conn = _Conn()
    monkeypatch.setattr(svc, "get_db_connection", lambda: conn)
    monkeypatch.setattr(svc, "exigir_tablas", lambda *a, **k: None)
    ctx = {"regimen": {"regimen": "semestral", "con_jec": True, "epja": False, "receso_invierno_trimestral": False},
           "periodos": [], "dias_especiales": [], "modificaciones": []}
    monkeypatch.setattr(svc, "_contexto", lambda cur, curso: ctx)
    monkeypatch.setattr(svc, "_motivo", lambda ctx, curso, f: "feriado" if f == date(2027, 4, 14) else (
        "fin_de_semana" if f.weekday() >= 5 else None))
    monkeypatch.setattr(svc, "alumnos_del_curso_en_fecha", lambda cur, curso, f: [{"id_estudiante": 1}, {"id_estudiante": 2}])
    return conn


def _guardar(fecha, alumnos=None, usuario=USUARIO):
    return svc.guardar_asistencia(CURSO, fecha, alumnos if alumnos is not None else [{"id_estudiante": 1, "estado": "P"}], usuario, hoy=HOY)


def test_guardar_fecha_futura_422(servicio):
    with pytest.raises(HTTPException) as e:
        _guardar(date(2027, 4, 16))
    assert e.value.status_code == 422 and "futura" in e.value.detail


def test_guardar_dia_no_lectivo_422(servicio):
    with pytest.raises(HTTPException) as e:
        _guardar(date(2027, 4, 14))
    assert e.value.status_code == 422 and "no es lectivo" in e.value.detail
    assert servicio.rollbacks == 1


def test_guardar_fuera_de_ventana_403(servicio):
    with pytest.raises(HTTPException) as e:
        _guardar(date(2027, 3, 3))
    assert e.value.status_code == 403 and "ventana" in e.value.detail


def test_guardar_estado_invalido_y_alumno_ajeno_y_repetido(servicio):
    with pytest.raises(HTTPException) as e:
        _guardar(HOY, [{"id_estudiante": 1, "estado": "X"}])
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        _guardar(HOY, [{"id_estudiante": 99, "estado": "P"}])
    assert e.value.status_code == 422 and "no pertenecen" in e.value.detail
    with pytest.raises(HTTPException) as e:
        _guardar(HOY, [{"id_estudiante": 1, "estado": "P"}, {"id_estudiante": 1, "estado": "A"}])
    assert e.value.status_code == 422 and "repetidos" in e.value.detail
    with pytest.raises(HTTPException):
        _guardar(HOY, [])