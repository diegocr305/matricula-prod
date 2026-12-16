# -*- coding: utf-8 -*-
"""Coherencia plan/curso al matricular y regresion desde educacion especial (hotfix-plan-curso). Sin BD."""
import pytest

import reglas_plan_curso as r
from services.matricula_service import obtener_rango_curso


def test_plan_enviado_que_no_corresponde_se_corrige_al_del_curso():
    # Caso real RBD 1522: payload con plan 10 (parvularia) para «1° Medio A».
    res = r.reconciliar(10, 1, "A", [(310, 1, "A")])
    assert res["cod_tipo_ensenanza"] == 310 and res["cod_grado"] == 1 and res["cambio"] is True


def test_plan_y_grado_coherentes_no_cambian():
    res = r.reconciliar(310, 2, "A", [(310, 2, "A")])
    assert res["cambio"] is False and res["cod_tipo_ensenanza"] == 310 and res["cod_grado"] == 2


def test_grado_distinto_del_curso_usa_el_del_curso():
    res = r.reconciliar(310, 1, "A", [(310, 2, "A")])
    assert res["cod_grado"] == 2 and res["cambio"] is True


def test_sin_candidatos_no_cambia_nada():
    res = r.reconciliar(10, 1, "A", [])
    assert res == {"cod_tipo_ensenanza": 10, "cod_grado": 1, "letra_curso": "A", "cambio": False}


def test_curso_en_dos_planes_con_plan_invalido_responde_error_claro():
    with pytest.raises(ValueError) as e:
        r.reconciliar(10, 1, "A", [(310, 1, "A"), (410, 1, "A")])
    assert "plan de estudio" in str(e.value).lower()


def test_curso_en_dos_planes_respeta_el_plan_enviado_si_es_uno_de_ellos():
    res = r.reconciliar(410, 1, "A", [(310, 1, "A"), (410, 1, "A")])
    assert res["cod_tipo_ensenanza"] == 410 and res["cambio"] is False


def test_nivel_por_plan():
    assert r.nivel_por_plan(10) == "Educación Parvularia"
    assert r.nivel_por_plan(110) == "Educación Básica"
    assert r.nivel_por_plan(310) == "Educación Media"
    assert r.nivel_por_plan(212) is None


def test_payload_incoherente_ya_no_produce_falso_curso_inferior():
    # Con plan 10 el nivel «Educación Parvularia» daba rango 40 (menor que cualquier previo): falso bloqueo.
    assert obtener_rango_curso("1° Medio A", "Educación Parvularia", 1) == 40
    nivel = r.nivel_por_plan(r.reconciliar(10, 1, "A", [(310, 1, "A")])["cod_tipo_ensenanza"])
    rank = obtener_rango_curso("1° Medio A", nivel, 1)
    assert rank == 201
    # Alumno de 1° medio (2026) a 2° medio: promocion, no regresion.
    assert not r.es_regresion(obtener_rango_curso("2° Medio A", nivel, 2), obtener_rango_curso("1° Medio A", nivel, 1))


def test_regresion_real_sigue_bloqueando():
    assert r.es_regresion(obtener_rango_curso("1° Medio A", "Educación Media", 1), obtener_rango_curso("2° Medio A", "Educación Media", 2))
    assert r.es_regresion(obtener_rango_curso("5° Básico A", "Educación Básica", 5), obtener_rango_curso("6° Básico A", "Educación Básica", 6))


def test_desde_educacion_especial_laboral_a_curso_regular_no_es_regresion():
    previo = obtener_rango_curso("Laboral 2 B", "Educación Especial", 2)
    assert r.es_rango_especial(previo)
    assert not r.es_regresion(obtener_rango_curso("1° Medio A", "Educación Media", 1), previo)
    assert not r.es_regresion(obtener_rango_curso("2° Medio A", "Educación Media", 2), obtener_rango_curso("Laboral 1 A", None, 1))


def test_dentro_de_educacion_especial_el_descenso_sigue_siendo_regresion():
    assert r.es_regresion(obtener_rango_curso("Laboral 1 A", None, 1), obtener_rango_curso("Laboral 2 B", None, 2))
