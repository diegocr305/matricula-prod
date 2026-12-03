"""Validacion pura del alcance (todo el colegio o un curso) y de las fechas de modificaciones y suspensiones.

Las usan `calendario_service.agregar_modificacion` y `suspension_service.registrar_suspension`; el frontend repite las
mismas reglas en `config/alcanceCalendario.ts` para avisar antes de enviar. Sin acceso a la base de datos.
"""
import re
from datetime import date
from typing import Optional

ANIO_MIN, ANIO_MAX = 2000, 2100
GRADO_MAX = 99
TIPO_MAX = 999
_RE_LETRA = re.compile(r"^[A-Z\u00d1]{1,3}$")


def _entero_positivo(valor, nombre: str, maximo: int) -> Optional[int]:
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ValueError(f"{nombre} debe ser un numero entero.")
    if valor < 1:
        raise ValueError(f"{nombre} debe ser un numero positivo (no se aceptan negativos ni cero).")
    if valor > maximo:
        raise ValueError(f"{nombre} no puede ser mayor que {maximo}.")
    return valor


def validar_alcance(cod_tipo_ensenanza, cod_grado, letra) -> tuple:
    """Devuelve (tipo, grado, letra) normalizados; (None, None, None) = todo el colegio.
    Un curso se identifica por tipo de ensenanza + grado + letra: el grado exige el tipo y la letra exige ambos."""
    tipo = _entero_positivo(cod_tipo_ensenanza, "El codigo de tipo de ensenanza", TIPO_MAX)
    grado = _entero_positivo(cod_grado, "El grado", GRADO_MAX)
    letra_n = str(letra or "").strip().upper() or None
    if letra_n is not None and not _RE_LETRA.match(letra_n):
        raise ValueError("La letra del curso debe tener de 1 a 3 letras (por ejemplo A o B), sin numeros ni simbolos.")
    if grado is not None and tipo is None:
        raise ValueError("Para indicar un grado hay que indicar tambien el tipo de ensenanza (elija el curso de la lista).")
    if letra_n is not None and (tipo is None or grado is None):
        raise ValueError("Para indicar una letra hay que indicar tipo de ensenanza y grado (elija el curso de la lista).")
    return tipo, grado, letra_n


def validar_anio(anio) -> int:
    if isinstance(anio, bool) or not isinstance(anio, int) or not ANIO_MIN <= anio <= ANIO_MAX:
        raise ValueError(f"El anio debe estar entre {ANIO_MIN} y {ANIO_MAX}.")
    return anio


def validar_fecha_en_anio(fecha: date, anio: int, nombre: str = "La fecha") -> None:
    validar_anio(anio)
    if not isinstance(fecha, date):
        raise ValueError(f"{nombre} no es valida.")
    if fecha.year != anio:
        raise ValueError(f"{nombre} ({fecha.strftime('%d-%m-%Y')}) debe estar dentro del anio {anio}.")


def validar_fecha_documento(fecha: Optional[date], nombre: str) -> None:
    """Fecha de REX u oficio: opcional, pero no puede ser absurda (antes del 2000 o despues del 2100)."""
    if fecha is None:
        return
    if not ANIO_MIN <= fecha.year <= ANIO_MAX:
        raise ValueError(f"{nombre} no es valida.")
