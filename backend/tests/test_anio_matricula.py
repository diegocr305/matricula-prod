"""Pruebas de la regla de año de matrícula (lógica pura, sin base de datos)."""
from datetime import date

import pytest
from fastapi import HTTPException

from services.matricula_service import (
    anios_matricula_permitidos, info_anios_matricula, validar_anio_matricula,
)

HOY = date(2026, 10, 15)


def test_cerrado_solo_anio_actual():
    assert anios_matricula_permitidos(HOY, False) == [2026]


def test_abierto_actual_y_siguiente():
    assert anios_matricula_permitidos(HOY, True) == [2026, 2027]


def test_por_defecto_lee_la_configuracion(monkeypatch):
    import config
    monkeypatch.setattr(config, "ANIO_MATRICULA_SIGUIENTE_ABIERTO", True)
    assert anios_matricula_permitidos(HOY) == [2026, 2027]
    monkeypatch.setattr(config, "ANIO_MATRICULA_SIGUIENTE_ABIERTO", False)
    assert anios_matricula_permitidos(HOY) == [2026]


def test_anio_permitido_devuelve_entero():
    assert validar_anio_matricula("2026", HOY, False) == 2026
    assert validar_anio_matricula(2027, HOY, True) == 2027


@pytest.mark.parametrize("anio", [2025, 2027, 2028, "abc", None])
def test_anio_no_permitido_da_422_con_periodo_cerrado(anio):
    with pytest.raises(HTTPException) as e:
        validar_anio_matricula(anio, HOY, False)
    assert e.value.status_code == 422
    assert "2026" in e.value.detail


def test_anio_siguiente_da_422_si_esta_cerrado_y_pasado_da_422_si_abierto():
    with pytest.raises(HTTPException):
        validar_anio_matricula(2027, HOY, False)
    with pytest.raises(HTTPException) as e:
        validar_anio_matricula(2025, HOY, True)
    assert "2026 y 2027" in e.value.detail


def test_info_para_el_endpoint():
    assert info_anios_matricula(HOY, False) == {"anio_actual": 2026, "anios_permitidos": [2026], "siguiente_abierto": False}
    assert info_anios_matricula(HOY, True) == {"anio_actual": 2026, "anios_permitidos": [2026, 2027], "siguiente_abierto": True}
