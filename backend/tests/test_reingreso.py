"""Reingreso al SLEP tras anios fuera y salto de curso (reglas_reingreso + _evaluar_reingreso del servicio)."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import reglas_reingreso as rr
from services.matricula_service import _evaluar_reingreso, obtener_rango_curso

G4, G8, G5 = 4, 8, 5


def test_cuarto_2023_a_octavo_2027_es_reingreso():
    ev = rr.evaluar_transicion(G4, 2023, G8, 2027)
    assert ev["tipo"] == rr.REINGRESO and ev["anios"] == 4 and ev["esperado"] == 8


def test_cuarto_2026_a_octavo_2027_es_salto():
    assert rr.evaluar_transicion(G4, 2026, G8, 2027)["tipo"] == rr.SALTO


def test_salto_con_sae_coincidente_no_es_salto():
    assert rr.evaluar_transicion(G4, 2026, G8, 2027, coincide_sae=True)["tipo"] == rr.PROMOCION
    assert rr.evaluar_transicion(G4, 2024, 9 + 4, 2027, coincide_sae=True)["tipo"] == rr.REINGRESO


def test_un_anio_conserva_promocion_y_repitencia():
    assert rr.evaluar_transicion(7, 2026, 8, 2027)["tipo"] == rr.PROMOCION
    assert rr.evaluar_transicion(8, 2026, 9, 2027)["tipo"] == rr.PROMOCION  # 8 basico -> 1 medio
    assert rr.evaluar_transicion(7, 2026, 7, 2027)["tipo"] == rr.REPITENCIA


def test_retroceso_sigue_siendo_retroceso_aunque_pasen_anios():
    assert rr.evaluar_transicion(G8, 2023, G5, 2027)["tipo"] == rr.RETROCESO
    assert rr.evaluar_transicion(G8, 2026, 7, 2027)["tipo"] == rr.RETROCESO


def test_sin_grados_no_hay_regla():
    assert rr.evaluar_transicion(None, 2023, 8, 2027)["tipo"] == rr.SIN_REGLA


def test_motivo_salto_se_extrae_y_valida():
    obs = "Matrícula ingresada desde portal transaccional. [Salto de curso] Validó estudios en colegio particular"
    assert rr.extraer_motivo_salto(obs) == "Validó estudios en colegio particular"
    assert rr.motivo_salto_valido(rr.extraer_motivo_salto(obs))
    assert not rr.motivo_salto_valido(rr.extraer_motivo_salto("[Salto de curso] corto"))
    assert rr.extraer_motivo_salto("sin marca") is None
    assert not rr.motivo_salto_valido("x" * 501)


def _mat(curso, anio, cod_grado, observaciones=None):
    return SimpleNamespace(anio_escolar=anio, curso=curso, cod_grado=cod_grado, cod_tipo_ensenanza=110,
                           observaciones=observaciones)


def _previa(curso, anio, cod_grado):
    # (id, curso, nivel, cod_grado, anio, estado, id_est, nombre, rbd, fecha_retiro, obs, renov)
    return (1, curso, "Básica", cod_grado, anio, "Retirado", 5, "Escuela", "1526", None, None, None)


def _rango(curso, cod_grado):
    return obtener_rango_curso(curso, "Básica", cod_grado)


def test_servicio_reingreso_2023_a_8_permitido_con_nota():
    previas = [_previa("4° básico A", 2023, 4)]
    nota = _evaluar_reingreso(_mat("8° básico A", 2027, 8), previas, _rango("8° básico A", 8), None)
    assert nota.startswith(rr.MARCA_REINGRESO) and "4 años" in nota and "4° básico A 2023" in nota


def test_servicio_salto_sin_motivo_422_y_con_motivo_ok():
    previas = [_previa("4° básico A", 2026, 4)]
    with pytest.raises(HTTPException) as exc:
        _evaluar_reingreso(_mat("8° básico A", 2027, 8), previas, _rango("8° básico A", 8), None)
    assert exc.value.status_code == 422
    obs = "Matrícula ingresada. [Salto de curso] Estudios validados en el extranjero"
    assert _evaluar_reingreso(_mat("8° básico A", 2027, 8, obs), previas, _rango("8° básico A", 8), None) is None


def test_servicio_salto_coincide_con_sae_no_pide_motivo():
    previas = [_previa("4° básico A", 2026, 4)]
    ev_sae = {"resultado": {"cod_grado": 8, "cod_tipo_ensenanza": 110}}
    assert _evaluar_reingreso(_mat("8° básico A", 2027, 8), previas, _rango("8° básico A", 8), ev_sae) is None


def test_servicio_un_anio_no_agrega_nota():
    previas = [_previa("7° básico A", 2026, 7)]
    assert _evaluar_reingreso(_mat("8° básico A", 2027, 8), previas, _rango("8° básico A", 8), None) is None


def test_servicio_sin_previas_o_misma_anio_ignora():
    assert _evaluar_reingreso(_mat("8° básico A", 2027, 8), [], _rango("8° básico A", 8), None) is None
    previas = [_previa("4° básico A", 2027, 4)]
    assert _evaluar_reingreso(_mat("8° básico A", 2027, 8), previas, _rango("8° básico A", 8), None) is None


def test_retroceso_sigue_bloqueado_por_la_regla_de_rango():
    # El bloqueo de retroceso del servicio compara rangos; el reingreso no lo altera.
    assert _rango("5° básico A", 5) < _rango("8° básico A", 8)
