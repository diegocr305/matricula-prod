"""Reglas puras de promocion de curso entre anios escolares (sin BD).

Mapa por (cod_tipo_ensenanza, cod_grado) del curso de origen. No se inventan codigos: un par sin regla
(por ejemplo sala cuna o nivel medio de parvularia, que son VTF) devuelve 'sin_regla' y el script lo informa.
Los codigos de parvularia (10, grados 4 y 5) deben confirmarse con el diagnostico del DRY-RUN antes de --apply
(plan proceso-anual-2027, decision 11).

Uso: destino_promocion(cod_tipo, cod_grado, tipos_impartidos) -> dict con 'accion':
  promueve | egresa | egresa_establecimiento | excluido | sin_regla
"""
from catalogo_ensenanza import codigos_grupo_nivel
from services.utils import normalizar_texto_curso

ACCION_PROMUEVE = "promueve"
ACCION_EGRESA = "egresa"
ACCION_EGRESA_ESTABLECIMIENTO = "egresa_establecimiento"
ACCION_EXCLUIDO = "excluido"
ACCION_SIN_REGLA = "sin_regla"

OBS_EGRESA_ESTABLECIMIENTO = "[Egresa del establecimiento]"

NIVEL_PARVULARIA = "Educación Parvularia"
NIVEL_BASICA = "Educación Básica"
NIVEL_MEDIA = "Educación Media"

TIPOS_PARVULARIA = (10,)
TIPOS_BASICA = (110,)
TIPOS_MEDIA_HC = (310,)
TIPOS_MEDIA_TP = (410, 510, 610, 810)
TIPOS_MEDIA = TIPOS_MEDIA_HC + TIPOS_MEDIA_TP

# Tipos que no entran a la pre-matricula ni a la proyeccion (adultos y especial, steering 08).
TIPOS_EXCLUIDOS = frozenset((codigos_grupo_nivel("adultos") or []) + (codigos_grupo_nivel("especial") or []))

# Tipos con Sistema de Admision Escolar (decision 5 del plan).
TIPOS_CON_SAE = frozenset(TIPOS_BASICA + TIPOS_MEDIA)

_NOMBRE_NIVEL = {10: NIVEL_PARVULARIA, 110: NIVEL_BASICA}


# Texto canonico del curso de parvularia: el mismo que ya traen matricula.curso y curso.curso_textos (RBD 1534, 2026).
ETIQUETA_PARVULARIA = {
    3: "Nivel Medio Mayor", 4: "1er nivel de Transición (Pre-kinder)", 5: "2° nivel de Transición (Kinder)",
    6: "Sala Cuna Menor", 7: "Sala Cuna Heterogéneo", 8: "Nivel Medio Heterogéneo", 10: "Heterogéneo",
}
# Educación especial (212 a 218): grados propios del tipo. Grados 1 a 8 = «N° Básico»; 31 y 32 = Laboral.
ETIQUETA_ESPECIAL = {
    22: "Nivel Medio Menor", 23: "Nivel Medio Mayor", 24: "Nivel de Transición 1", 25: "Nivel de Transición 2",
    **{g: f"{g}° Básico" for g in range(1, 9)}, 31: "Laboral 1", 32: "Laboral 2",
}
TIPOS_ESPECIAL_RANGO = range(212, 219)
def es_especial(cod_tipo) -> bool:
    try:
        return int(cod_tipo) in TIPOS_ESPECIAL_RANGO
    except (TypeError, ValueError):
        return False
def etiqueta_grado_curso(cod_tipo, cod_grado):
    """Texto canonico del grado para armar el nombre del curso («Nivel Medio Mayor» + letra). None si no hay etiqueta."""
    try:
        tipo, grado = int(cod_tipo), int(cod_grado)
    except (TypeError, ValueError):
        return None
    if tipo in TIPOS_PARVULARIA:
        return ETIQUETA_PARVULARIA.get(grado)
    if tipo == 110:
        return f"{grado}° Básico"
    if tipo in TIPOS_MEDIA:
        return f"{grado}° Medio"
    if es_especial(tipo):
        return ETIQUETA_ESPECIAL.get(grado)
    return None
# Grados de entrada sin curso de origen que los alimente (ingresan por SAE o matricula nueva): se proponen con la
# misma estructura del anio anterior.
GRADOS_DE_INGRESO = frozenset({(10, 3), (10, 4)})


def nivel_de_tipo(cod_tipo):
    if cod_tipo in TIPOS_MEDIA:
        return NIVEL_MEDIA
    return _NOMBRE_NIVEL.get(cod_tipo)


def _destino(tipo, grado, label):
    return {"cod_tipo_ensenanza": tipo, "cod_grado": grado, "nivel": nivel_de_tipo(tipo), "label": label}


def _construir_mapa():
    mapa = {}
    # Parvularia: solo los pares reales conocidos (NT1 = 4, NT2 = 5). Grados 1 a 3 (sala cuna/medio) no tienen regla.
    mapa[(10, 3)] = _destino(10, 4, ETIQUETA_PARVULARIA[4])
    mapa[(10, 4)] = _destino(10, 5, ETIQUETA_PARVULARIA[5])
    mapa[(10, 5)] = _destino(110, 1, "1° básico")
    # Basica 1..7 -> siguiente; 8 -> 1 medio HC (si el colegio no imparte 310, egresa del establecimiento).
    for g in range(1, 8):
        mapa[(110, g)] = _destino(110, g + 1, f"{g + 1}° básico")
    mapa[(110, 8)] = _destino(310, 1, "1° medio")
    # Media HC y TP: 1..3 -> siguiente del mismo tipo; 4 egresa.
    for tipo in TIPOS_MEDIA:
        for g in range(1, 4):
            mapa[(tipo, g)] = _destino(tipo, g + 1, f"{g + 1}° medio")
        mapa[(tipo, 4)] = None
    return mapa


MAPA_PROMOCION = _construir_mapa()


def _tp_de_grado(grado, tipos_impartidos, media_por_grado):
    """Tipo TP al que se promueve a un alumno de media HC (310) cuando el colegio no tiene 310 en el grado destino.
    Con `media_por_grado` ({grado: {tipo: peso}}, en orden de estructura) se elige el TP del grado con mas matricula
    (peso); en empate, el primero de la estructura. Si el grado no tiene TP pero el colegio imparte TP en otro grado, el menor
    de los TP impartidos. None si el colegio no imparte ningun TP."""
    en_grado = {t: p for t, p in ((media_por_grado or {}).get(grado) or {}).items() if t in TIPOS_MEDIA_TP}
    if en_grado:
        mejor, peso = None, None
        for t, p in en_grado.items():
            if peso is None or (p or 0) > peso:
                mejor, peso = t, (p or 0)
        return mejor
    tp = sorted(t for t in (tipos_impartidos or ()) if t in TIPOS_MEDIA_TP)
    return tp[0] if tp else None
def letra_destino(letra, letras_estructura):
    """Letra del curso destino cuando el tipo cambio (310 -> TP): la misma si existe en la estructura de ese tipo y grado;
    si no, la primera letra de esa estructura; sin estructura, la misma."""
    letra = (letra or "").strip().upper()
    letras = sorted({(x or "").strip().upper() for x in (letras_estructura or ()) if (x or "").strip()})
    if not letras or letra in letras:
        return letra
    return letras[0]
def destino_promocion(cod_tipo, cod_grado, tipos_impartidos=None, media_por_grado=None):
    """Decide que pasa con un alumno del curso (cod_tipo, cod_grado).
    tipos_impartidos: conjunto de tipos que el colegio imparte (None = no verificar).
    media_por_grado: {grado: {tipo: matricula}} de media segun la estructura del anio destino y la matricula de origen (opcional).
    Si el tipo de destino no se imparte, el alumno egresa del establecimiento. Excepcion (steering 28, equivalencia de media):
    un destino 310 (de 8 basico o de media HC) en un grado donde el colegio NO tiene 310 pero si TP (410-810) se promueve a ese
    TP (el de mas matricula; en empate el primero de la estructura) y la respuesta lleva `redirigido_tp`. Solo egresa del
    establecimiento si no imparte ningun tipo de media."""
    try:
        tipo, grado = int(cod_tipo), int(cod_grado)
    except (TypeError, ValueError):
        return {"accion": ACCION_SIN_REGLA}
    if tipo in TIPOS_EXCLUIDOS:
        return {"accion": ACCION_EXCLUIDO}
    if (tipo, grado) not in MAPA_PROMOCION:
        return {"accion": ACCION_SIN_REGLA}
    destino = MAPA_PROMOCION[(tipo, grado)]
    if destino is None:
        return {"accion": ACCION_EGRESA}
    if destino["cod_tipo_ensenanza"] == 310 and (tipos_impartidos is not None or media_por_grado):
        g = destino["cod_grado"]
        if media_por_grado and g in media_por_grado:
            hay_310 = 310 in media_por_grado[g]
        else:
            hay_310 = tipos_impartidos is None or 310 in tipos_impartidos
        if not hay_310:
            tp = _tp_de_grado(g, tipos_impartidos, media_por_grado)
            if tp is not None:
                return {"accion": ACCION_PROMUEVE, **_destino(tp, g, destino["label"]), "redirigido_tp": True}
    if tipos_impartidos is not None and destino["cod_tipo_ensenanza"] not in tipos_impartidos:
        return {"accion": ACCION_EGRESA_ESTABLECIMIENTO}
    return {"accion": ACCION_PROMUEVE, **destino}


def construir_curso(label: str, letra: str) -> str:
    """'8° básico' + 'A' -> '8° Básico A': texto canonico (services.utils.normalizar_texto_curso), el mismo del wizard."""
    letra = (letra or "").strip()
    return normalizar_texto_curso(f"{label} {letra}".strip() if letra else label)
