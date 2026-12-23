"""Cierre del SAE (23-12-2026): ingresos nuevos por «Anótate en la lista»; y tolerancia de sobrecupo."""
from datetime import datetime

import pytest

import config
import reglas_declaracion_admision as rda
import reglas_oferta
import reglas_sae as rs


def ev(estado, del_colegio, **k):
    return rs.evaluar(estado, del_colegio, True, tipo_elegido=110, sae_cerrado=True, anotate_activo=True, **k)


def test_cierre_nuevo_sae_requiere_declaracion():
    assert ev(rs.ESTADO_NUEVO, False)["accion"] == rs.ACCION_DECLARAR
    assert ev(rs.ESTADO_NUEVO, False)["codigo"] == "sae_cerrado"


def test_cierre_no_figura_requiere_declaracion():
    assert ev(None, False)["accion"] == rs.ACCION_DECLARAR


def test_cierre_se_va_puede_quedarse_con_declaracion():
    assert ev(rs.ESTADO_SE_VA, True)["accion"] == rs.ACCION_DECLARAR
    assert ev(rs.ESTADO_SE_VA, False)["accion"] == rs.ACCION_DECLARAR


def test_cierre_continua_del_colegio_sin_cambio():
    assert ev(rs.ESTADO_CONTINUA, True)["accion"] in (rs.ACCION_PERMITIR, rs.ACCION_ADVERTIR)


def test_cierre_no_afecta_especial_ni_adultos():
    r = rs.evaluar(None, False, True, tipo_elegido=212, sae_cerrado=True, anotate_activo=True)
    assert r["codigo"] != "sae_cerrado"


def test_sin_cierre_nuevo_sae_se_permite():
    r = rs.evaluar(rs.ESTADO_NUEVO, False, True, tipo_elegido=110, sae_cerrado=False)
    assert r["accion"] == rs.ACCION_PERMITIR


def test_fecha_de_cierre(monkeypatch):
    monkeypatch.setattr(config, "SAE_CIERRE_FECHA", "2026-12-23")
    assert config.sae_cerrado(datetime(2026, 12, 23, 0, 5)) is True
    assert config.sae_cerrado(datetime(2026, 12, 22, 23, 59)) is False


def test_declaracion_registro_papel_exige_motivo():
    with pytest.raises(ValueError):
        rda.validar_declaracion({"opcion": rda.OPCION_PAPEL, "version": rda.VERSION, "motivo": "corto"})
    op, mot = rda.validar_declaracion({"opcion": rda.OPCION_PAPEL, "version": rda.VERSION, "motivo": "Ficha en papel del 18-12-2026"})
    assert op == rda.OPCION_PAPEL and "papel" in rda.linea_observacion(op, mot, "a@b.cl", "Matriculador")


def test_tolerancia_sobrecupo():
    assert reglas_oferta.bloquea_matricula_por_cupos(30, 35, tolerancia=10) is False
    assert reglas_oferta.bloquea_matricula_por_cupos(30, 40, tolerancia=10) is True
    assert reglas_oferta.bloquea_matricula_por_cupos(30, 30, tolerancia=0) is True
