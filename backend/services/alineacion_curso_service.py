"""Alineacion del texto libre `matricula.curso` con la estructura de cursos del colegio (tabla `curso`).

El mismo curso llega con nombres distintos segun el origen («Kinder A» de la pre-matricula automatica contra
«2° nivel de Transicion (Kinder) A» de la estructura confirmada). Se une por (tipo, grado, letra) y, si el texto de la
matricula no es una variante conocida del curso, se reemplaza por la etiqueta del curso. No toca correlativos ni estados,
ni matriculas anuladas, ni las que no tienen un curso equivalente en la estructura.
"""
from typing import Optional

from alcance_cursos import clave_texto_curso as clave_curso  # sin alias: aqui interesa el NOMBRE exacto


def alinear_texto_curso(cur, anio: int, id_establecimiento: Optional[int] = None, rbd: Optional[str] = None,
                        aplicar: bool = True) -> list:
    """Alinea las matriculas del anio (de un colegio o de todos) con la etiqueta de su curso. Escribe con el cursor dado
    (el llamador confirma o revierte). Con aplicar=False solo calcula.
    Devuelve [{id_matricula, rbd, curso_anterior, curso_nuevo}]."""
    cur.execute(
        "SELECT m.id_matricula, es.rbd, m.curso, c.curso_etiqueta, c.curso_textos "
        "FROM matriculas.matricula m "
        "JOIN matriculas.establecimiento es ON es.id_establecimiento = m.id_establecimiento "
        "JOIN matriculas.curso c ON c.anio = m.anio_escolar AND c.id_establecimiento = m.id_establecimiento "
        "AND c.cod_tipo_ensenanza = m.cod_tipo_ensenanza AND c.cod_grado = m.cod_grado "
        "AND upper(c.letra) = upper(COALESCE(m.letra_curso, '')) "
        "WHERE m.anio_escolar = %s AND m.estado <> 'Anulada' "
        "AND (%s::int IS NULL OR m.id_establecimiento = %s) AND (%s::text IS NULL OR es.rbd = %s)",
        (anio, id_establecimiento, id_establecimiento, rbd, rbd))
    cambios = []
    for id_mat, rbd_fila, texto, etiqueta, textos in cur.fetchall():
        if not etiqueta:
            continue
        claves = {clave_curso(t) for t in (textos or [])} | {clave_curso(etiqueta)}
        if clave_curso(texto) not in claves:
            cambios.append({"id_matricula": id_mat, "rbd": rbd_fila, "curso_anterior": texto, "curso_nuevo": etiqueta})
    if aplicar:
        for c in cambios:
            cur.execute("UPDATE matriculas.matricula SET curso = %s WHERE id_matricula = %s AND estado <> 'Anulada'",
                        (c["curso_nuevo"], c["id_matricula"]))
    return cambios
