"""Grilla mensual de asistencia: estados P/A/NL/NM/SA y % por días trabajados."""
from datetime import date

import pytest

import reglas_asistencia as r

DIAS = r.dias_de_mes(2027, 5)  # mayo 2027: 31 días, 1 y 2 = sábado/domingo
FERIADO = date(2027, 5, 21)  # viernes
LECTIVOS = {d for d in DIAS if d.weekday() < 5 and d != FERIADO}
HOY_FIN_DE_MES = date(2027, 6, 5)


def _fila(alumno, registros, hoy=HOY_FIN_DE_MES):
    return r.construir_grilla([alumno], DIAS, LECTIVOS, registros, hoy)[0]


def test_estados_basicos():
    reg = {(1, date(2027, 5, 3)): "P", (1, date(2027, 5, 4)): "A"}
    f = _fila({"id_estudiante": 1, "run": "1-9", "nombre": "X"}, reg)
    assert f["celdas"][0] == "NL" and f["celdas"][1] == "NL"  # sábado y domingo
    assert f["celdas"][2] == "P" and f["celdas"][3] == "A"
    assert f["celdas"][4] == "SA"  # lectivo sin registro
    assert f["celdas"][20] == "NL"  # feriado 21
    assert f["run"] == "1-9" and f["id_estudiante"] == 1


def test_porcentaje_usa_dias_trabajados_y_los_sa_cuentan():
    reg = {(1, d): "P" for d in sorted(LECTIVOS)[:10]}
    f = _fila({"id_estudiante": 1}, reg)
    assert len(LECTIVOS) == 20
    assert f["presentes"] == 10 and f["sin_asistencia"] == 10 and f["dias_trabajados"] == 20
    assert f["porcentaje"] == 50.0


def test_alumno_que_ingresa_a_mitad_de_mes_NM_fuera_del_denominador():
    reg = {(1, d): "P" for d in LECTIVOS if d >= date(2027, 5, 17)}
    f = _fila({"id_estudiante": 1, "ingreso": date(2027, 5, 17)}, reg)
    assert f["celdas"][date(2027, 5, 14).day - 1] == "NM"
    assert f["celdas"][date(2027, 5, 17).day - 1] == "P"
    assert f["dias_trabajados"] == 10 and f["presentes"] == 10 and f["porcentaje"] == 100.0


def test_alumno_que_se_retira_a_mitad_de_mes():
    reg = {(1, d): "P" for d in LECTIVOS if d <= date(2027, 5, 12)}
    f = _fila({"id_estudiante": 1, "retiro": date(2027, 5, 12)}, reg)
    assert f["celdas"][date(2027, 5, 12).day - 1] == "P"  # el día del retiro cuenta
    assert f["celdas"][date(2027, 5, 13).day - 1] == "NM"
    assert f["dias_trabajados"] == 8 and f["porcentaje"] == 100.0


def test_no_matriculado_todo_el_mes_da_cero_dias_y_porcentaje_none():
    f = _fila({"id_estudiante": 1, "ingreso": date(2027, 7, 1)}, {})
    assert f["dias_trabajados"] == 0 and f["porcentaje"] is None


def test_dias_futuros_no_cuentan():
    f = _fila({"id_estudiante": 1}, {(1, date(2027, 5, 3)): "P"}, hoy=date(2027, 5, 3))
    assert f["celdas"][3] == ""  # 4 de mayo, lectivo futuro
    assert f["dias_trabajados"] == 1 and f["porcentaje"] == 100.0


def test_estado_celda_prioridad_nl_sobre_nm():
    assert r.estado_celda(date(2027, 5, 1), False, HOY_FIN_DE_MES, date(2027, 5, 10), None, None) == "NL"
    assert r.estado_celda(date(2027, 5, 3), True, HOY_FIN_DE_MES, date(2027, 5, 10), None, "P") == "NM"


@pytest.mark.parametrize("p,t,esperado", [(0, 0, None), (5, 0, None), (9, 10, 90.0), (1, 3, 33.3), (20, 20, 100.0)])
def test_porcentaje_alumno(p, t, esperado):
    assert r.porcentaje_alumno(p, t) == esperado