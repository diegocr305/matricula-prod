"""Pruebas de validación de teléfonos chilenos (lógica pura, sin base de datos)."""
import pytest
from fastapi import HTTPException

from telefonos import normalizar_telefono_cl, telefono_advertencia, validar_telefono_cl


@pytest.mark.parametrize("entrada, esperado", [
    ("+56 9 1234 5678", "912345678"),
    ("56912345678", "912345678"),
    ("0912345678", "912345678"),
    ("9 1234 5678", "912345678"),
    ("(9) 1234-5678", "912345678"),
    ("32 234 5678", "322345678"),
    ("12345", ""),
    ("", ""),
    (None, ""),
])
def test_normalizar(entrada, esperado):
    assert normalizar_telefono_cl(entrada) == esperado


@pytest.mark.parametrize("valor, esperado", [
    ("987654321", "987654321"),
    ("+56 9 8765 4321", "987654321"),
    ("956781234", "956781234"),
])
def test_movil_valido(valor, esperado):
    assert validar_telefono_cl(valor, "el teléfono", "movil") == esperado


@pytest.mark.parametrize("valor, esperado", [
    ("322345678", "322345678"),
    ("419876543", "419876543"),
    ("2 2345 6789", "223456789"),
    ("+56 32 234 5678", "322345678"),
])
def test_fijo_valido(valor, esperado):
    assert validar_telefono_cl(valor, "el teléfono", "fijo") == esperado


@pytest.mark.parametrize("valor", ["012345678", "112345678", "0", "1"])
def test_inicio_0_o_1_da_mensaje_del_usuario(valor):
    with pytest.raises(HTTPException) as e:
        validar_telefono_cl(valor, "el teléfono", "movil")
    assert e.value.status_code == 422
    assert "comienzan con 9" in e.value.detail


@pytest.mark.parametrize("valor", ["98765432", "9876543210", "9876"])
def test_largo_incorrecto(valor):
    with pytest.raises(HTTPException) as e:
        validar_telefono_cl(valor, "el teléfono", "movil")
    assert e.value.status_code == 422


@pytest.mark.parametrize("valor", ["911111111", "900000000", "999999999", "912345678"])
def test_relleno_se_bloquea(valor):
    with pytest.raises(HTTPException) as e:
        validar_telefono_cl(valor, "el teléfono", "movil")
    assert e.value.status_code == 422


def test_movil_debe_empezar_con_9():
    with pytest.raises(HTTPException) as e:
        validar_telefono_cl("812345678", "el teléfono", "movil")
    assert "celular" in e.value.detail


def test_fijo_con_codigo_de_area_invalido():
    with pytest.raises(HTTPException):
        validar_telefono_cl("812345678", "el teléfono", "fijo")


def test_fijo_de_8_digitos_sin_codigo_de_area():
    with pytest.raises(HTTPException):
        validar_telefono_cl("22345678", "el teléfono", "fijo")


def test_vacio_exige_ingresarlo():
    with pytest.raises(HTTPException) as e:
        validar_telefono_cl("", "el teléfono del apoderado titular", "movil")
    assert "Ingrese" in e.value.detail


def test_advertencia_99():
    assert telefono_advertencia("991234567")
    assert telefono_advertencia("987654321") == ""
    assert telefono_advertencia("322345678") == ""
    assert telefono_advertencia("") == ""
