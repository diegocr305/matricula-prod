"""Reglas puras de nivel de ensenanza y edad esperada (steering 27). Sin BD ni red.
- Nivel: parvularia (10), basica (110) y media (310 y TP 410/510/610/810, el MISMO nivel: equivalencia SAE 310 a TP).
  Educacion especial, adultos y cualquier otro codigo no tienen nivel (None): no se comparan.
- Edad: aviso informativo (nunca bloquea) cuando la edad al 31 de marzo del anio escolar se aleja mas de
  TOLERANCIA_EDAD_ANIOS de la edad esperada del grado."""
from datetime import date, datetime

NIVEL_PARVULARIA = "parvularia"
NIVEL_BASICA = "basica"
NIVEL_MEDIA = "media"

TIPO_PARVULARIA = 10
TIPO_BASICA = 110
TIPOS_MEDIA = (310, 410, 510, 610, 810)
TIPOS_SIN_EDAD = (212, 213, 214, 215, 216, 217, 218, 165, 167, 363, 463, 563, 663)  # especial y adultos

NOMBRE_NIVEL = {
    NIVEL_PARVULARIA: "Educación Parvularia",
    NIVEL_BASICA: "Educación Básica",
    NIVEL_MEDIA: "Educación Media",
}

# Edad esperada al 31 de marzo (pre-kinder 4, kinder 5, 1° basico 6 ... 8° basico 13, 1° medio 14 ... 4° medio 17).
EDAD_PREKINDER = 4
EDAD_KINDER = 5
EDAD_BASE_BASICA = 5    # 1° basico = 6
EDAD_BASE_MEDIA = 13    # 1° medio = 14
TOLERANCIA_EDAD_ANIOS = 2
MES_CORTE, DIA_CORTE = 3, 31

MSG_NIVEL_DISTINTO = ("El SAE asignó a este alumno a {sae}{grado_sae}; no se puede matricular en {elegido}. "
                      "Si corresponde, el Director/a puede autorizar una excepción SAE.")
MSG_EDAD = ("La edad del estudiante al 31 de marzo de {anio} es de {edad} años y el curso elegido ({curso}) corresponde "
            "a unos {esperada} años. Verifique el curso antes de continuar. Es solo un aviso.")


def nivel_de_tipo(cod_tipo):
    """Nivel (parvularia|basica|media) de un codigo de ensenanza, o None si no se compara."""
    try:
        t = int(cod_tipo)
    except (TypeError, ValueError):
        return None
    if t == TIPO_PARVULARIA:
        return NIVEL_PARVULARIA
    if t == TIPO_BASICA:
        return NIVEL_BASICA
    if t in TIPOS_MEDIA:
        return NIVEL_MEDIA
    return None


def etiqueta_grado(nivel, cod_grado) -> str:
    """'Pre-kínder', 'Kínder', '6° básico', '1° medio'; '' si no se puede nombrar."""
    try:
        g = int(cod_grado)
    except (TypeError, ValueError):
        return ""
    if nivel == NIVEL_PARVULARIA:
        return {4: "Pre-kínder", 5: "Kínder"}.get(g, "")
    if nivel == NIVEL_BASICA and 1 <= g <= 8:
        return f"{g}° básico"
    if nivel == NIVEL_MEDIA and 1 <= g <= 4:
        return f"{g}° medio"
    return ""


def mensaje_nivel_distinto(nivel_sae, grado_sae, nivel_elegido) -> str:
    g = etiqueta_grado(nivel_sae, grado_sae)
    return MSG_NIVEL_DISTINTO.format(sae=NOMBRE_NIVEL[nivel_sae], grado_sae=f" ({g})" if g else "",
                                     elegido=NOMBRE_NIVEL[nivel_elegido])


def niveles_distintos(tipo_sae, tipo_elegido) -> bool:
    """True solo si ambos tienen nivel comparable y son distintos. Media HC y TP son el mismo nivel."""
    a, b = nivel_de_tipo(tipo_sae), nivel_de_tipo(tipo_elegido)
    return a is not None and b is not None and a != b


def edad_esperada(cod_tipo, cod_grado):
    """Edad esperada al 31 de marzo para (tipo, grado), o None si no aplica (especial, adultos, grados sin regla)."""
    try:
        t, g = int(cod_tipo), int(cod_grado)
    except (TypeError, ValueError):
        return None
    if t in TIPOS_SIN_EDAD:
        return None
    nivel = nivel_de_tipo(t)
    if nivel == NIVEL_PARVULARIA:
        return {4: EDAD_PREKINDER, 5: EDAD_KINDER}.get(g)
    if nivel == NIVEL_BASICA and 1 <= g <= 8:
        return EDAD_BASE_BASICA + g
    if nivel == NIVEL_MEDIA and 1 <= g <= 4:
        return EDAD_BASE_MEDIA + g
    return None


def _a_fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except (TypeError, ValueError):
        return None


def edad_al_corte(fecha_nacimiento, anio):
    """Anios cumplidos al 31 de marzo de `anio`, o None si falta o es invalida la fecha."""
    nac = _a_fecha(fecha_nacimiento)
    if nac is None:
        return None
    try:
        corte = date(int(anio), MES_CORTE, DIA_CORTE)
    except (TypeError, ValueError):
        return None
    return corte.year - nac.year - ((corte.month, corte.day) < (nac.month, nac.day))


def aviso_edad(fecha_nacimiento, anio, cod_tipo, cod_grado):
    """None si no hay aviso; si no, {edad, esperada, mensaje}. Nunca bloquea."""
    esperada = edad_esperada(cod_tipo, cod_grado)
    edad = edad_al_corte(fecha_nacimiento, anio)
    if esperada is None or edad is None or abs(edad - esperada) <= TOLERANCIA_EDAD_ANIOS:
        return None
    curso = etiqueta_grado(nivel_de_tipo(cod_tipo), cod_grado)
    return {"edad": edad, "esperada": esperada,
            "mensaje": MSG_EDAD.format(anio=int(anio), edad=edad, curso=curso, esperada=esperada)}
