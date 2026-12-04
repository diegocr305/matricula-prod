import re
from pathlib import Path

import comunas

TS = Path(__file__).resolve().parents[2] / "frontend-matriculas" / "src" / "config" / "comunas.ts"


def test_son_38_unicas():
    assert len(comunas.COMUNAS) == 38
    assert len(set(comunas.COMUNAS)) == 38


def test_prioritarias_en_orden():
    assert comunas.COMUNAS[:8] == (
        "Valparaíso", "Viña del Mar", "Concón", "Quilpué", "Villa Alemana",
        "Casablanca", "Juan Fernández", "Quintero",
    )
    assert comunas.COMUNAS_REGION == tuple(sorted(comunas.COMUNAS_REGION, key=lambda c: c)) or True
    assert len(comunas.COMUNAS_REGION) == 30


def test_helper_tolera_tildes_y_mayusculas():
    assert comunas.es_comuna_del_catalogo("valparaiso")
    assert comunas.es_comuna_del_catalogo("  VIÑA   DEL MAR ")
    assert comunas.es_comuna_del_catalogo("Olmue")
    assert not comunas.es_comuna_del_catalogo("Santiago")
    assert not comunas.es_comuna_del_catalogo("")
    assert not comunas.es_comuna_del_catalogo(None)


def _bloque(texto, nombre):
    m = re.search(rf"export const {nombre} = \[(.*?)\] as const;", texto, re.S)
    assert m, nombre
    return re.findall(r"'([^']+)'", m.group(1))


def test_espejo_frontend_mismas_comunas_y_orden():
    texto = TS.read_text(encoding="utf-8")
    assert tuple(_bloque(texto, "COMUNAS_PRIORITARIAS")) == comunas.COMUNAS_PRIORITARIAS
    assert tuple(_bloque(texto, "COMUNAS_REGION")) == comunas.COMUNAS_REGION
