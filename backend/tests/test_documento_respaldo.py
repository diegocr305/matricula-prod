"""Pruebas del nombre generado de documentos y del documento pendiente (lógica pura, sin base de datos)."""
from datetime import date, datetime

import pytest
from fastapi import HTTPException

from services.respaldo_service import (
    MARCADOR_DOCUMENTO_PENDIENTE, TIPOS_DOCUMENTO, nombre_documento, observacion_documento_pendiente,
)


def test_nombre_generado():
    assert nombre_documento("certificado_promocion", "12345678-5", date(2026, 3, 2), ".pdf") == \
        "Certificado de promoción - 12345678-5 - 2026-03-02.pdf"


def test_nombre_acepta_fecha_datetime_texto_y_extension_sin_punto():
    assert nombre_documento("resolucion", "1-9", datetime(2026, 3, 2, 10, 5), "PDF") == "Resolución - 1-9 - 2026-03-02.pdf"
    assert nombre_documento("otro", "1-9", "2026-03-02T10:00:00", ".jpg") == "Otro respaldo - 1-9 - 2026-03-02.jpg"


def test_nombre_sanitiza_caracteres_de_ruta():
    nombre = nombre_documento("certificado_traslado", "12/34\\5:6*?", date(2026, 1, 1), ".pdf")
    for ch in '/\\:*?"<>|':
        assert ch not in nombre


def test_nombre_sin_run():
    assert "sin RUN" in nombre_documento("otro", None, date(2026, 1, 1), ".pdf")


def test_traslado_incluye_alumno_regular():
    assert "alumno regular" in TIPOS_DOCUMENTO["certificado_traslado"]


def test_pendiente_sin_datos_no_aplica():
    assert observacion_documento_pendiente(None, None) is None
    assert observacion_documento_pendiente("", "  ") is None


def test_pendiente_genera_observacion():
    obs = observacion_documento_pendiente("convalidacion_estudios", "  Llegó del extranjero   sin papeles ")
    assert obs.startswith(MARCADOR_DOCUMENTO_PENDIENTE)
    assert "Convalidación de estudios: Llegó del extranjero sin papeles" in obs


@pytest.mark.parametrize("motivo", [None, "", "  ", "no"])
def test_pendiente_exige_motivo_de_5_caracteres(motivo):
    with pytest.raises(HTTPException) as e:
        observacion_documento_pendiente("certificado_promocion", motivo)
    assert e.value.status_code == 422


def test_pendiente_valida_tipo():
    with pytest.raises(HTTPException) as e:
        observacion_documento_pendiente("inventado", "motivo suficiente")
    assert e.value.status_code == 422


def test_pendiente_con_motivo_pero_sin_tipo_da_422():
    with pytest.raises(HTTPException):
        observacion_documento_pendiente(None, "motivo suficiente")
