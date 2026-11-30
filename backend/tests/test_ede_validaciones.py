"""Validaciones puras del exportador EDE (sin BD)."""
import datetime

import pytest

from ede_export.exclusiones import rbd_excluido
from ede_export.validaciones import (fecha_corta, fecha_larga_zona, formatear_run, normalizar_telefono_e164,
                                     validar_email, validar_ipe, validar_numero_matricula, validar_run)


def test_run_modulo_11():
    assert validar_run("12.345.678-5")
    assert validar_run("123456785")
    assert not validar_run("12345678-9")
    assert not validar_run("") and not validar_run(None) and not validar_run("abc")


def test_run_con_k():
    # 6.000.019-K: suma ponderada da resto 10 -> 'K'
    cuerpo = "6000019"
    from ede_export.validaciones import _modulo11
    dv = next(d for d in [*"0123456789", "K"] if _modulo11(cuerpo, d))
    assert validar_run(f"{cuerpo}-{dv}")


def test_run_limite_47_millones():
    # 47.000.000 y 47.000.001 con su dv correcto: solo el primero es RUN
    from ede_export.validaciones import _modulo11
    for n, esperado in ((47_000_000, True), (47_000_001, False)):
        dv = next(d for d in [*"0123456789", "K"] if _modulo11(str(n), d))
        assert validar_run(f"{n}-{dv}") is esperado


def test_ipe_desde_100_millones():
    from ede_export.validaciones import _modulo11
    n = 100_000_000
    dv = next(d for d in [*"0123456789", "K"] if _modulo11(str(n), d))
    assert validar_ipe(f"{n}-{dv}")
    assert not validar_run(f"{n}-{dv}")
    m = 99_999_999
    dv = next(d for d in [*"0123456789", "K"] if _modulo11(str(m), d))
    assert not validar_ipe(f"{m}-{dv}")


def test_formatear_run():
    assert formatear_run("12.345.678-5") == "12345678-5"
    assert formatear_run("123456785") == "12345678-5"


@pytest.mark.parametrize("entrada,esperado", [
    ("982810561", "+56982810561"),
    ("+56997008814", "+56997008814"),
    ("56982810561", "+56982810561"),
    ("+56 9 8281 0561", "+56982810561"),
    ("5698734701410", None),   # dos números pegados
    ("95624564", None),        # 8 dígitos
    ("5692212613710", None),
    ("", None), (None, None),
])
def test_telefono_e164(entrada, esperado):
    assert normalizar_telefono_e164(entrada) == esperado


def test_email():
    assert validar_email("a.b@dominio.cl")
    assert not validar_email("sin-arroba") and not validar_email("a@b") and not validar_email(None)


def test_numero_matricula():
    assert validar_numero_matricula("1234") and validar_numero_matricula("")
    assert not validar_numero_matricula("12345") and not validar_numero_matricula("12a")


def test_fechas():
    assert fecha_corta(datetime.date(2026, 3, 2)) == "2026-03-02"
    assert fecha_corta(None) is None
    assert fecha_larga_zona(datetime.date(2026, 1, 15)) == "2026-01-15 00:00:00-03:00"  # verano
    assert fecha_larga_zona(datetime.date(2026, 6, 15)) == "2026-06-15 00:00:00-04:00"  # invierno
    assert fecha_larga_zona(None) is None


def test_rbd_excluido():
    for r in ("1234-5", "33425", "33442", 33430, "33430-7"):
        assert rbd_excluido(r), r
    for r in ("33424", "33443", "1520", 1520, "abc"):
        assert not rbd_excluido(r), r
