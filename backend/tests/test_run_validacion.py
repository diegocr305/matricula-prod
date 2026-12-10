"""Pruebas de validación de RUN/IPE (lógica pura, sin base de datos)."""
import pytest
from fastapi import HTTPException

from services.utils import calcular_dv, validar_rut, exigir_run_valido


@pytest.mark.parametrize("cuerpo, dv", [("12345678", "5"), ("11111111", "1"), ("24301212", "0"), ("1000005", "K")])
def test_calcular_dv(cuerpo, dv):
    assert calcular_dv(cuerpo) == dv


def test_calcular_dv_no_numerico():
    assert calcular_dv("12a45") == ""
    assert calcular_dv("") == ""


@pytest.mark.parametrize("valor", [
    "12.345.678-5", "12345678-5", "123456785", "11.111.111-1", "1000005-K", "1000005-k", "1000005K",
])
def test_run_valido(valor):
    assert validar_rut(valor)


def test_dv_malo_se_rechaza():
    assert not validar_rut("12.345.678-9")
    assert not validar_rut("12345678-K")


def test_ipe_se_acepta_sin_guion():
    assert validar_rut("100123456")
    assert validar_rut("1001234567")


def test_ipe_con_guion_se_acepta_sin_validar_dv():
    # dic-2026: un cuerpo de 9+ digitos es IPE y su digito final no se valida
    assert validar_rut("100123456-0")


@pytest.mark.parametrize("valor", ["", None, "   ", "123", "12-3", "ABCDEFG-1", "0-0"])
def test_valores_invalidos(valor):
    assert not validar_rut(valor)


def test_cuerpo_corto_se_rechaza():
    # cuerpo menor a 1.000.000 aunque el DV calce
    assert not validar_rut("123456-" + calcular_dv("123456"))


def test_exigir_run_valido_lanza_422():
    with pytest.raises(HTTPException) as e:
        exigir_run_valido("12.345.678-9", "del estudiante")
    assert e.value.status_code == 422
    assert "del estudiante" in e.value.detail


def test_exigir_run_valido_ok_no_lanza():
    exigir_run_valido("12.345.678-5", "del estudiante")
    exigir_run_valido("100123456", "del estudiante")
