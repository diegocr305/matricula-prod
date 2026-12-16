# -*- coding: utf-8 -*-
"""Coherencia plan de estudio / curso al matricular (reglas puras, sin BD).

El plan (cod_tipo_ensenanza) y el grado (cod_grado) que envia el cliente deben corresponder al curso elegido para
ese colegio y año. Si no calzan, el servidor usa los valores del curso (o responde 422 si es ambiguo), de modo que
un payload incoherente nunca produzca un falso bloqueo de «curso inferior».
"""
from typing import Iterable, Optional

# obtener_rango_curso: laboral / taller de educacion especial = 250 + grado. No es comparable con la escala regular.
RANGO_ESPECIAL_MIN = 251
RANGO_ESPECIAL_MAX = 259


def es_rango_especial(rango: int) -> bool:
    return RANGO_ESPECIAL_MIN <= (rango or 0) <= RANGO_ESPECIAL_MAX


def es_regresion(rank_solicitado: int, rank_previo: int) -> bool:
    """Regresion real: curso solicitado estrictamente inferior al ya cursado dentro de la misma escala.
    Pasar de educacion especial (laboral) a un curso regular no es una regresion: son escalas distintas."""
    if not (rank_solicitado > 0 and rank_previo > 0 and rank_solicitado < rank_previo):
        return False
    if es_rango_especial(rank_previo) and not es_rango_especial(rank_solicitado):
        return False
    return True


def nivel_por_plan(cod_tipo: Optional[int]) -> Optional[str]:
    """Nivel de ensenanza que corresponde al plan (misma regla que el cliente). None si no se puede afirmar."""
    try:
        c = int(cod_tipo)
    except (TypeError, ValueError):
        return None
    if c == 10:
        return "Educación Parvularia"
    if 110 <= c <= 119:
        return "Educación Básica"
    if c >= 300:
        return "Educación Media"
    return None


def reconciliar(cod_tipo, cod_grado, letra, candidatos: Iterable[tuple]) -> dict:
    """candidatos: (cod_tipo, cod_grado, letra) de los cursos del colegio/año cuya clave coincide con el curso elegido.
    Devuelve {'cod_tipo_ensenanza','cod_grado','letra_curso','cambio': bool}. Sin candidatos no cambia nada.
    Lanza ValueError con mensaje en español si el plan no se puede determinar sin ambiguedad."""
    cands = []
    for c in candidatos or []:
        if c and c[0] is not None and c[1] is not None:
            par = (int(c[0]), int(c[1]), str(c[2] or "").strip().upper())
            if par not in cands:
                cands.append(par)
    original = {"cod_tipo_ensenanza": cod_tipo, "cod_grado": cod_grado, "letra_curso": letra, "cambio": False}
    if not cands:
        return original
    try:
        tipo = int(cod_tipo) if cod_tipo not in (None, "") else None
    except (TypeError, ValueError):
        tipo = None
    del_plan = [c for c in cands if c[0] == tipo]
    if del_plan:
        elegido = next((c for c in del_plan if cod_grado is not None and c[1] == int(cod_grado)), del_plan[0])
    else:
        planes = {c[0] for c in cands}
        if len(planes) > 1:
            raise ValueError(
                "El plan de estudio enviado no corresponde al curso elegido y el curso existe en más de un plan. "
                "Elija el plan de estudio del curso y vuelva a intentar.")
        elegido = cands[0]
    nuevo = {"cod_tipo_ensenanza": elegido[0], "cod_grado": elegido[1], "letra_curso": elegido[2] or letra}
    nuevo["cambio"] = (tipo != elegido[0]) or (cod_grado is None or int(cod_grado) != elegido[1])
    return nuevo
