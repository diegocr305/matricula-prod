"""Transformaciones puras RGM -> CEDS (sin BD). Reutiliza catalogos_ede y catalogo_ensenanza (fuente única del RGM)."""
import re

from catalogo_ensenanza import nivel_ede
from catalogos_ede import normalizar_nacionalidad, normalizar_nivel_educacional, normalizar_pueblo

from . import constantes as K
from .referencias import comuna_por_nombre, lista_oficial, normalizar_texto, pais_por_iso, region_de_comuna

# país (nombre en español usado por catalogos_ede) -> ISO-2 de RefCountry
_ISO_POR_PAIS = {
    "Chile": "CL", "Venezuela": "VE", "Colombia": "CO", "Perú": "PE", "Haití": "HT", "Argentina": "AR",
    "Ecuador": "EC", "Bolivia": "BO", "Cuba": "CU", "Brasil": "BR", "Paraguay": "PY", "Uruguay": "UY",
    "México": "MX", "Panamá": "PA", "República Dominicana": "DO", "España": "ES", "Italia": "IT",
    "Alemania": "DE", "Suecia": "SE", "China": "CN", "Rusia": "RU", "Jamaica": "JM",
    "Estados Unidos": "US", "Francia": "FR",
}

# pueblo normalizado (catalogos_ede) -> RefTribalAffiliationId de la plantilla. Chango, Selk'nam, Otro y
# "No pertenece" no tienen equivalente y quedan en NULL.
_ETNIA_ID = {
    "Mapuche": 583, "Quechua": 584, "Aymara": 586, "Rapa Nui": 585, "Lickanantay (Atacameño)": 582,
    "Colla": 581, "Diaguita": 578, "Kawésqar": 580, "Yagán": 579,
}

# nivel educacional normalizado -> (RefDegreeOrCertificateTypeId, título). "Sin estudios" no genera fila.
# El RGM no distingue media H-C de T-P: se usa el tipo H-C (punto abierto del informe).
_GRADO_ID = {
    "Básica incompleta": (16, None), "Básica completa": (17, None),
    "Media incompleta": (18, None), "Media completa": (19, None),
    "Técnica superior incompleta": (22, None), "Técnica superior completa": (23, None),
    "Superior incompleta": (24, None), "Superior completa": (25, None),
    "Postgrado": (15, "Postgrado"),
}

_ESTADOS_RETIRO = {"retirada", "retirado", "trasladado", "trasladada", "inactiva"}


def separar_nombres(nombres):
    """'Juan Carlos' -> ('Juan', 'Carlos'); el RGM guarda los nombres en un solo campo (se parte en el primer espacio)."""
    partes = " ".join(str(nombres or "").split()).split(" ", 1)
    primero = partes[0] or None
    segundo = partes[1] if len(partes) > 1 else None
    return primero, segundo


def sexo_a_ref(valor):
    t = normalizar_texto(valor)
    if t in ("masculino", "m"):
        return K.SEXO_MASCULINO
    if t in ("femenino", "f"):
        return K.SEXO_FEMENINO
    return None


def comuna_a_ref(texto):
    """Texto libre -> (RefCountyId, RefStateId, nombre oficial) o (None, None, None) si no se resuelve."""
    comuna = comuna_por_nombre(texto)
    if not comuna:
        return None, None, None
    region = region_de_comuna(comuna)
    return comuna["id"], (region["id"] if region else None), comuna["description"]


def pais_a_ref(*textos):
    """Nacionalidad o país de origen (texto libre) -> RefCountryId; None si no se reconoce."""
    for t in textos:
        pais = normalizar_nacionalidad(t)
        iso = _ISO_POR_PAIS.get(pais)
        if iso:
            ref = pais_por_iso(iso)
            if ref:
                return ref["id"]
    return None


def id_pais_chile():
    return pais_por_iso(K.PAIS_CHILE_ISO)["id"]


def pueblo_a_etnia_id(valor):
    return _ETNIA_ID.get(normalizar_pueblo(valor))


def nivel_educacional_a_grado(valor):
    """-> (RefDegreeOrCertificateTypeId, título) o None."""
    return _GRADO_ID.get(normalizar_nivel_educacional(valor))


def es_retirada(estado, fecha_retiro) -> bool:
    return fecha_retiro is not None or normalizar_texto(estado) in _ESTADOS_RETIRO


def estado_matricula_ede(tipo_matricula, promovido: bool) -> int:
    """27 definitiva, 28 promovido (tiene matrícula del año anterior en el RGM), 29 provisoria."""
    if normalizar_texto(tipo_matricula) == "provisoria":
        return K.EST_PROVISORIA
    return K.EST_PROMOVIDO if promovido else K.EST_MATRICULA_DEFINITIVA


# ---------- Nombres oficiales de la jerarquía de cursos (deben existir en listas_validacion.json) ----------

def _buscar_prefijo(lista, prefijo):
    for v in lista_oficial(lista):
        if v.startswith(prefijo + ":"):
            return v
    return None


def modalidad_oficial(cod_ense):
    """Regular | Especial | Adulto según el nivel EDE del código; None si el código no está catalogado."""
    n = nivel_ede(cod_ense)
    if n is None:
        return None
    return "Especial" if n == "04" else ("Adulto" if n in ("03", "06", "08") else "Regular")


def nivel_oficial(cod_ense):
    n = nivel_ede(cod_ense)
    return _buscar_prefijo("nivelList", n) if n else None


def codigo_ense_oficial(cod_ense):
    try:
        return _buscar_prefijo("codigoEnseList", f"{int(cod_ense):03d}")
    except (TypeError, ValueError):
        return None


def grado_oficial(cod_ense, grado):
    """'310', 1 -> '310.01:1º medio'; None si no existe en la lista oficial."""
    try:
        return _buscar_prefijo("gradoList", f"{int(cod_ense):03d}.{int(grado):02d}")
    except (TypeError, ValueError):
        return None


def letra_curso_valida(letra):
    t = str(letra or "").strip().upper()
    return t if re.fullmatch(r"[A-Z]{1,2}", t) else None


def ruta_oficial_curso(cod_ense, grado, letra):
    """Cadena de nombres oficiales (modalidad, nivel, código, grado, letra) o None si algún eslabón no existe."""
    mod, niv = modalidad_oficial(cod_ense), nivel_oficial(cod_ense)
    cod, gra = codigo_ense_oficial(cod_ense), grado_oficial(cod_ense, grado)
    let = letra_curso_valida(letra)
    if not all((mod, niv, cod, gra, let)):
        return None
    return {"modalidad": mod, "nivel": niv, "codigo": cod, "grado": gra, "letra": let}
