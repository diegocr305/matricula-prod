"""Filtros de curso por CLAVE normalizada (sin depender de mayusculas, tildes ni espacios).

`matricula.curso` es texto libre: '1° Medio A' (2026) y '1° medio A' (pre-matriculas 2027) son el mismo curso.
Los desplegables listan una sola etiqueta canonica por clave y el filtro SQL compara por la misma clave, de modo
que elegir '3° Medio A' trae todas sus variantes. La clave es `alcance_cursos.clave_curso`; la expresion SQL
`sql_clave` produce el mismo resultado en la base (minusculas, sin tildes, sin signos de grado, espacios colapsados).
"""
from typing import Iterable, Optional

from alcance_cursos import ALIAS_PARVULARIA, clave_curso, etiqueta_curso

_CON_TILDE = "\u00e1\u00e9\u00ed\u00f3\u00fa\u00c1\u00c9\u00cd\u00d3\u00da\u00fc\u00dc\u00f1\u00d1"
_SIN_TILDE = "aeiouaeiouuunn"


def sql_clave(columna: str) -> str:
    """Expresion SQL equivalente a clave_curso(columna). `columna` es un identificador fijo del codigo, nunca texto del usuario."""
    expr = (
        "lower(btrim(regexp_replace(translate(replace(replace(" + columna + ", '\u00b0', ' '), '\u00ba', ' '), "
        "'" + _CON_TILDE + "', '" + _SIN_TILDE + "'), '\\s+', ' ', 'g')))"
    )
    # Alias de parvularia: mismos patrones que alcance_cursos.ALIAS_PARVULARIA (\y es el limite de palabra de Postgres).
    for patron, reemplazo in ALIAS_PARVULARIA:
        expr = "regexp_replace(" + expr + ", '" + patron.replace("\\b", "\\y") + "', '" + reemplazo + "', 'g')"
    return "btrim(regexp_replace(" + expr + ", '\\s+', ' ', 'g'))"


def condicion_curso(columna: str, texto: Optional[str]) -> tuple:
    """(fragmento SQL, parametros) para filtrar por curso por clave. Texto vacio: sin condicion."""
    clave = clave_curso(texto) if texto and str(texto).strip() else ""
    if not clave:
        return "", []
    return f"{sql_clave(columna)} = %s", [clave]


def agrupar_cursos(textos: Iterable) -> list:
    """Una sola etiqueta canonica por clave, ordenada. Ignora vacios."""
    vistos = {}
    for t in textos:
        clave = clave_curso(t)
        if clave and clave not in vistos:
            vistos[clave] = etiqueta_curso(t)
    return sorted(vistos.values(), key=lambda e: clave_curso(e))


def cursos_por_anio_y_plan(filas: Iterable) -> dict:
    """filas: (anio, cod_tipo_ensenanza, curso). Devuelve {'cursos_por_anio': {anio: [..]},
    'cursos_por_anio_plan': {'anio|cod': [..]}, 'cursos_por_plan': {cod: [..]}, 'cursos': [..]} sin duplicados por clave."""
    por_anio, por_anio_plan, por_plan, todos = {}, {}, {}, []
    for anio, cod, curso in filas:
        if not clave_curso(curso):
            continue
        todos.append(curso)
        if anio is not None:
            por_anio.setdefault(str(anio), []).append(curso)
        if cod is not None:
            por_plan.setdefault(str(cod), []).append(curso)
            if anio is not None:
                por_anio_plan.setdefault(f"{anio}|{cod}", []).append(curso)
    return {
        "cursos": agrupar_cursos(todos),
        "cursos_por_plan": {k: agrupar_cursos(v) for k, v in por_plan.items()},
        "cursos_por_anio": {k: agrupar_cursos(v) for k, v in por_anio.items()},
        "cursos_por_anio_plan": {k: agrupar_cursos(v) for k, v in por_anio_plan.items()},
    }
