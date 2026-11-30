"""Carga de las instantáneas de catálogos (datos/*.json) y búsquedas por nombre normalizado."""
import json
import os
import unicodedata
from functools import lru_cache

DIR_DATOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos")


def normalizar_texto(t) -> str:
    """Minúsculas, sin tildes, espacios colapsados (para comparar nombres de comuna/país)."""
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(t.split())


def _cargar(nombre):
    with open(os.path.join(DIR_DATOS, nombre), encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def ref_chile() -> dict:
    return _cargar("ref_chile.json")


@lru_cache(maxsize=1)
def listas_validacion() -> dict:
    return _cargar("listas_validacion.json")


def lista_oficial(nombre: str) -> list:
    """Lista oficial de nombres válidos (hoja ListValidations), p. ej. 'nivelList', 'gradoList'."""
    return listas_validacion()[nombre]


@lru_cache(maxsize=1)
def _comunas_por_nombre() -> dict:
    return {normalizar_texto(c["description"]): c for c in ref_chile()["RefCounty"]}


@lru_cache(maxsize=1)
def _regiones_por_codigo() -> dict:
    return {r["code"]: r for r in ref_chile()["RefState"]}


@lru_cache(maxsize=1)
def _paises_por_iso() -> dict:
    return {p["code"]: p for p in ref_chile()["RefCountry"]}


def comuna_por_nombre(nombre):
    """Comuna oficial (dict id/code/description) a partir de un texto libre; None si no coincide exactamente
    tras normalizar mayúsculas y tildes (no se adivina)."""
    return _comunas_por_nombre().get(normalizar_texto(nombre)) if nombre else None


def region_de_comuna(comuna):
    """Región (dict) de una comuna: los 2 primeros dígitos del código de la comuna son el código de región."""
    return _regiones_por_codigo().get(comuna["code"][:2]) if comuna else None


def pais_por_iso(iso):
    return _paises_por_iso().get(iso)
