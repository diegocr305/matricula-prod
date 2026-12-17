"""Hotfix RBD 1509 (educacion especial): 8° Basico -> Laboral 1 -> Laboral 2 es promocion, no retroceso."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

import reglas_reingreso as rr
from reglas_plan_curso import es_regresion
from services.matricula_service import obtener_rango_curso as rango


@pytest.mark.parametrize("previo,destino", [
    ("8° Básico B", "Laboral 1 A"), ("8° Básico B", "Laboral 1 B"), ("8° Básico A", "Laboral 1 A"),
    ("Laboral 1 A", "Laboral 2 A"), ("Laboral 1 B", "Laboral 2 A"),
    ("Laboral 1 A", "Laboral 1 B"), ("Laboral 1 B", "Laboral 1 A"),
])
def test_transiciones_especial_no_son_regresion(previo, destino):
    assert not es_regresion(rango(destino, None, 31), rango(previo, None, 8))


def test_escala_especial_ordenada():
    assert rango("8° Básico B") < rango("Laboral 1 A") < rango("Laboral 2 A")


def test_retroceso_real_sigue_marcandose():
    assert es_regresion(rango("2° Medio A"), rango("3° Medio A"))
    assert es_regresion(rango("Laboral 1 A"), rango("Laboral 2 A"))
    assert es_regresion(rango("7° Básico A"), rango("8° Básico A"))


def test_regular_8_basico_a_1_medio_sigue_promocion():
    assert not es_regresion(rango("1° Medio A"), rango("8° Básico A"))
    g_prev = rr.grado_absoluto_desde_rango(rango("8° Básico A"))
    g_dest = rr.grado_absoluto_desde_rango(rango("1° Medio A"))
    assert rr.evaluar_transicion(g_prev, 2026, g_dest, 2027)["tipo"] == rr.PROMOCION


def test_reingreso_no_evalua_cursos_especiales():
    assert rr.grado_absoluto_desde_rango(rango("Laboral 1 A")) is None
