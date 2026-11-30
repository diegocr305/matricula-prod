"""Pruebas de la dirección estructurada al crear estudiante (lógica pura, sin base de datos)."""
import pytest
from fastapi import HTTPException

from services.estudiante_service import (
    direccion_apoderado_desde_payload, direccion_estudiante_desde_payload,
)


def test_estudiante_compone_domicilio_y_normaliza_numero():
    d = direccion_estudiante_desde_payload(
        {"calle": " Av.  Brasil ", "numero": "sin número", "sector": "Cerro Alegre", "comuna": "Valparaíso"})
    assert d == {"calle": "Av. Brasil", "numero": "S/N", "sector": "Cerro Alegre", "comuna": "Valparaíso",
                 "domicilio": "Av. Brasil S/N, Cerro Alegre, Valparaíso"}


def test_estudiante_sector_es_opcional():
    d = direccion_estudiante_desde_payload({"calle": "Pasaje 1", "numero": "45", "comuna": "Viña del Mar"})
    assert d["sector"] is None
    assert d["domicilio"] == "Pasaje 1 45, Viña del Mar"


@pytest.mark.parametrize("faltante", ["calle", "numero", "comuna"])
def test_estudiante_sin_calle_numero_o_comuna_da_422(faltante):
    payload = {"calle": "Pasaje 1", "numero": "45", "comuna": "Valparaíso"}
    payload[faltante] = "  "
    with pytest.raises(HTTPException) as e:
        direccion_estudiante_desde_payload(payload)
    assert e.value.status_code == 422


def test_apoderado_estructurado_compone_domicilio():
    d = direccion_apoderado_desde_payload(
        {"calle_apoderado": "Errázuriz", "numero_apoderado": "100", "comuna_apoderado": "Valparaíso",
         "domicilio_apoderado": "texto viejo"}, "apoderado", "del apoderado titular")
    assert d["domicilio"] == "Errázuriz 100, Valparaíso"
    assert d["calle"] == "Errázuriz"


def test_apoderado_sin_estructura_conserva_el_texto():
    d = direccion_apoderado_desde_payload({"domicilio_apoderado": " Calle X 5 "}, "apoderado", "del apoderado titular")
    assert d == {"calle": None, "numero": None, "sector": None, "comuna": None, "domicilio": "Calle X 5"}


def test_apoderado_estructura_incompleta_da_422():
    with pytest.raises(HTTPException) as e:
        direccion_apoderado_desde_payload({"calle_suplente": "Errázuriz"}, "suplente", "del apoderado suplente")
    assert e.value.status_code == 422
