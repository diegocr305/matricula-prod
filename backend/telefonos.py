"""
Validación y normalización de teléfonos chilenos.

Formato de guardado: 9 dígitos nacionales SIN prefijo (ej. 912345678 celular, 322345678 fijo).
Es el formato dominante en apoderado.telefono; la interfaz muestra "+56" solo visualmente.
Lógica pura (sin BD). Espejo en el frontend: frontend-matriculas/src/utils/telefono.ts.
"""
import re
from fastapi import HTTPException

# Códigos de área de telefonía fija en Chile (2 = Región Metropolitana, el resto de 2 dígitos).
CODIGOS_AREA = {
    "2", "32", "33", "34", "35", "41", "42", "43", "44", "45", "51", "52", "53", "55", "57", "58",
    "61", "63", "64", "65", "67", "71", "72", "73", "75",
}

MENSAJE_INICIO = "Los teléfonos en Chile comienzan con 9 (celular) o código de área, ej. 2, 32, 41."

_RELLENO = {"11111111", "00000000", "12345678"}


def _digitos_nacionales(valor) -> str:
    """Deja solo dígitos y quita el prefijo país (+56 / 56) o el 0 inicial de marcación nacional."""
    d = re.sub(r"\D", "", str(valor or ""))
    if len(d) == 11 and d.startswith("56"):
        return d[2:]
    if len(d) == 10 and d.startswith("0"):
        return d[1:]
    return d


def normalizar_telefono_cl(valor) -> str:
    """Devuelve los 9 dígitos nacionales del teléfono, o "" si no calzan con 9 dígitos."""
    d = _digitos_nacionales(valor)
    return d if len(d) == 9 else ""


def _es_relleno(d: str) -> bool:
    abonado = d[-8:]
    return abonado in _RELLENO or len(set(abonado)) == 1


def _codigo_area_valido(d: str) -> bool:
    return d[:1] == "2" or d[:2] in CODIGOS_AREA


def validar_telefono_cl(valor, etiqueta: str = "el teléfono", tipo: str = "movil") -> str:
    """Valida el teléfono y devuelve los 9 dígitos a guardar. Lanza 422 si no es válido.
    tipo: 'movil' (empieza con 9) o 'fijo' (código de área chileno válido)."""
    d = _digitos_nacionales(valor)
    if not d:
        raise HTTPException(status_code=422, detail=f"Ingrese {etiqueta}.")
    if d[0] in "01":
        raise HTTPException(status_code=422, detail=MENSAJE_INICIO)
    if len(d) != 9:
        raise HTTPException(status_code=422, detail=f"{etiqueta[:1].upper()}{etiqueta[1:]} debe tener 9 dígitos.")
    if tipo == "fijo":
        if not _codigo_area_valido(d):
            raise HTTPException(status_code=422, detail=f"{etiqueta[:1].upper()}{etiqueta[1:]} fijo no tiene un código de área válido.")
    elif d[0] != "9":
        raise HTTPException(
            status_code=422,
            detail=f"{etiqueta[:1].upper()}{etiqueta[1:]} debe ser un celular: los celulares chilenos comienzan con 9.",
        )
    if _es_relleno(d):
        raise HTTPException(status_code=422, detail=f"{etiqueta[:1].upper()}{etiqueta[1:]} no parece un número real.")
    return d


def telefono_advertencia(valor) -> str:
    """Aviso suave (no bloquea) para celulares que comienzan con '99'. Devuelve "" si no hay aviso."""
    d = _digitos_nacionales(valor)
    if len(d) == 9 and d.startswith("99"):
        return "Revise el número: es poco común que un celular comience con 99."
    return ""
