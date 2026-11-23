# -*- coding: utf-8 -*-
"""Tests del ETL: RUT, fechas y cursos. Datos ficticios, sin base de datos."""
import datetime as dt

from etl.rut import clave_rgm, dv_rut, es_ipe, separar_rut
from etl.textos import curso_canonico, cursos_equivalentes, es_vacio, parsear_fecha


def test_dv_conocido():
    assert dv_rut("12345678") == "5"
    assert dv_rut("11111111") == "1"


def test_rut_float_de_excel():
    r = separar_rut(24301212.0)
    assert r["cuerpo"] == "24301212" and r["tipo"] == "RUN" and r["plausible"]


def test_rut_con_puntos_y_guion():
    dv = dv_rut("24301212")
    r = separar_rut(f"24.301.212-{dv}")
    assert r["cuerpo"] == "24301212" and r["dv"] == dv and r["valido"] is True


def test_rut_dv_en_otra_celda_y_dv_incorrecto():
    ok = separar_rut(24301212, dv_rut("24301212"))
    assert ok["valido"] is True
    mal = separar_rut(24301212, "9" if dv_rut("24301212") != "9" else "8")
    assert mal["valido"] is False and mal["cuerpo"] == "24301212"


def test_rut_pegado_sin_guion():
    assert separar_rut("123456785")["cuerpo"] == "12345678"
    assert separar_rut("12345678-5")["valido"] is True


def test_ipe_se_reconoce_y_no_se_le_quita_digito():
    assert es_ipe("1008135254")
    r = separar_rut("1008135254")
    assert r["tipo"] == "IPE" and r["cuerpo"] == "1008135254"
    assert clave_rgm("1008135254") == "1008135254"


def test_clave_rgm():
    assert clave_rgm("12345678-5") == "12345678"
    assert clave_rgm("") == ""


def test_rut_vacio():
    assert separar_rut(None)["cuerpo"] == ""
    assert separar_rut("  ")["cuerpo"] == ""


def test_fechas():
    assert parsear_fecha(dt.datetime(2026, 3, 1, 10)) == dt.date(2026, 3, 1)
    assert parsear_fecha("2026-03-01") == dt.date(2026, 3, 1)
    assert parsear_fecha("01-03-2026") == dt.date(2026, 3, 1)
    assert parsear_fecha("1900-01-01") is None          # centinela de SIGE: sin retiro
    assert parsear_fecha("abc") is None
    assert parsear_fecha(7350857.0) is None             # serial imposible (celda corrupta)
    assert parsear_fecha(46082) == dt.date(2026, 3, 1)  # serial de Excel válido


def test_relleno_se_considera_vacio():
    assert es_vacio(dt.date(2000, 1, 1))
    assert es_vacio("Sin registro") and es_vacio("No Informado") and es_vacio(None)
    assert not es_vacio("Av. Principal 123")


def test_cursos_equivalentes_formatos_distintos():
    assert cursos_equivalentes("7° básico A", 110, "7º Básico a", 110)
    assert cursos_equivalentes("SEPTIMO", 110, "7° básico A", 110)          # palabra, sin letra
    assert cursos_equivalentes("1ro medio C", 310, "1° Medio C", 310)
    assert cursos_equivalentes("PRIMERO", 310, "1° Medio C", 310)           # el código dice que es media
    assert cursos_equivalentes("KINDER", 10, "Kínder A", 10)


def test_cursos_distintos():
    assert not cursos_equivalentes("7° básico A", 110, "7° básico B", 110)  # letra distinta
    assert not cursos_equivalentes("PRIMERO", 110, "1° Medio C", 310)        # básica vs media
    assert not cursos_equivalentes("SEXTO", 10, "6° básico A", 110)          # código parvularia vs básica
    assert not cursos_equivalentes("5° básico A", 110, "6° básico A", 110)


def test_curso_adultos_no_se_interpreta():
    c = curso_canonico("1er nivel (1° y 2° medio) A", 363)
    assert c["nivel"] == "adultos"
    assert not cursos_equivalentes("1er nivel (1° y 2° medio) A", 363, "1° Medio A", 310)

# ---- Formatos reales vistos en las planillas de los colegios (nov 2026)
import pytest

EQUIVALENTES = [
    ("8° básico A", 110, "8A", 110), ("4° medio A", 310, "4M", 310),
    ("1er nivel de Transición (Pre-kinder) A", 10, "PKA", 10), ("Nivel de Transición 1 A", 214, "NT1 A", 214),
    ("Nivel Medio Mayor A", 214, "NMM A", 214), ("Nivel de Transición 2 B", 216, "NT2 B", 216),
    ("2do nivel (3° y 4° medio) B", 363, "2NMB", 363), ("1er nivel (1° y 2° medio) A", 363, "1NMA", 363),
    ("Nivel Básico 3(7° y 8° básico) A", 165, "3NBA", 165), ("Laboral 2 C", 212, "LABORAL 2C PELUQUERIA", 212),
    ("Laboral 1 A", 215, "LABORAL INICIAL", 215), ("Laboral 2 A", 212, "LABORAL 2A ARTE Y RECICLAJE", 212),
    ("Laboral 1 A", 212, "LABORAL 1A HUERTO", 212),
    ("1° medio A", 310, "I° medio", 310), ("3° medio A", 310, "III° medio", 310), ("4° medio A", 310, "IV° medio", 310),
    ("Nivel de Transición 1 A", 215, "N T 1", 215), ("Nivel Medio Mayor A", 215, "N.M.MAYOR", 215),
]
DISTINTOS = [
    ("8° básico A", 110, "8B", 110), ("4° medio A", 310, "3M", 310), ("2do nivel (3° y 4° medio) B", 363, "1NMB", 363),
    ("2do nivel (3° y 4° medio) B", 363, "2NMA", 363), ("Nivel de Transición 1 A", 214, "NT1 B", 214),
    ("Nivel de Transición 1 A", 214, "NT2 A", 214), ("Laboral 2 C", 212, "LABORAL 1C", 212),
    ("8° básico A", 110, "8° Medio A", 310), ("2° medio A", 310, "IV° medio", 310),
    ("Nivel Medio Mayor A", 215, "N T 1", 215),
]


@pytest.mark.parametrize("a,ca,b,cb", EQUIVALENTES)
def test_formatos_reales_equivalentes(a, ca, b, cb):
    assert cursos_equivalentes(a, ca, b, cb) and cursos_equivalentes(b, cb, a, ca)


@pytest.mark.parametrize("a,ca,b,cb", DISTINTOS)
def test_formatos_reales_distintos(a, ca, b, cb):
    assert not cursos_equivalentes(a, ca, b, cb)
