# -*- coding: utf-8 -*-
import datetime as dt

from reglas_estudiante import FECHA_NACIMIENTO_PENDIENTE, fecha_nacimiento_pendiente


def test_constante_acordada():
    assert FECHA_NACIMIENTO_PENDIENTE == dt.date(1900, 1, 1)


def test_pendiente():
    for v in (None, "", dt.date(1900, 1, 1), dt.datetime(1900, 1, 1), "1900-01-01", "1900-01-01 00:00:00"):
        assert fecha_nacimiento_pendiente(v), v


def test_fecha_real_no_es_pendiente():
    for v in (dt.date(2012, 5, 1), "2012-05-01", dt.date(1950, 3, 2)):
        assert not fecha_nacimiento_pendiente(v), v
