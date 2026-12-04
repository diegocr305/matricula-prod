"""Versión del aviso de términos y privacidad: backend y frontend deben coincidir."""
import re
from pathlib import Path

import pytest
from fastapi import HTTPException

from services import seguridad_service

TS = Path(__file__).resolve().parents[2] / "frontend-matriculas" / "src" / "config" / "avisoPrivacidad.ts"


def test_version_backend_es_la_nueva():
    assert seguridad_service.AVISO_VERSION == "2026-12-v2"
    assert seguridad_service.AVISO_VERSION != "2026-11-v1"


def test_version_frontend_coincide_con_backend():
    m = re.search(r"AVISO_VERSION\s*=\s*'([^']+)'", TS.read_text(encoding="utf-8"))
    assert m, "no se encontró AVISO_VERSION en avisoPrivacidad.ts"
    assert m.group(1) == seguridad_service.AVISO_VERSION


def test_texto_no_afirma_certificaciones():
    texto = TS.read_text(encoding="utf-8").lower()
    for frase in ("certificado por", "cumplimos la ley", "certificación iso"):
        assert frase not in texto


def test_aceptar_version_vieja_responde_409(monkeypatch):
    def _no_debe_conectar():
        raise AssertionError("no debe abrir conexión con una versión vieja")
    monkeypatch.setattr(seguridad_service, "get_db_connection", _no_debe_conectar)
    with pytest.raises(HTTPException) as e:
        seguridad_service.aceptar_aviso({"sub": "a@slepvalparaiso.cl"}, "2026-11-v1", "ua")
    assert e.value.status_code == 409
