"""Utilidades de la capa CRUDA (landing): lo que llegó en el archivo, sin interpretar.

El dato crudo nunca se corrige. Se guarda tal como se leyó, con el archivo de origen (hash SHA-256),
el número de fila y la fecha de carga, para poder demostrar qué llegó y cuándo.
"""
import datetime as dt
import hashlib
import math
from decimal import Decimal

from .textos import primera_linea


def sha256_archivo(ruta) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as fh:
        for bloque in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def a_json(valor):
    """Valor de celda -> valor serializable a JSON, sin perder información (fechas en ISO)."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (dt.datetime, dt.date, dt.time)):
        return valor.isoformat()
    if isinstance(valor, float):
        return None if (math.isnan(valor) or math.isinf(valor)) else valor
    if isinstance(valor, (int, str)):
        return valor
    if isinstance(valor, Decimal):
        return str(valor)
    return str(valor)


def claves_unicas(encabezados):
    """Claves JSON para una fila: primera línea del encabezado; repetidas con sufijo ' (2)'; sin encabezado 'col_N'."""
    vistas, claves = {}, []
    for j, h in enumerate(encabezados):
        base = primera_linea(h) or f"col_{j}"
        vistas[base] = vistas.get(base, 0) + 1
        claves.append(base if vistas[base] == 1 else f"{base} ({vistas[base]})")
    return claves


def conservar_hasta(anio: int) -> dt.date:
    """Política acordada: año escolar + 1 año más. Para 2026 se conserva hasta el 31-12-2027."""
    return dt.date(int(anio) + 1, 12, 31)


def cortar(texto, n):
    s = "" if texto is None else str(texto).strip()
    return s[:n] if s else None
