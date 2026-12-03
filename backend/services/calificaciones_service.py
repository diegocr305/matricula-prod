# services/calificaciones_service.py
"""Calificaciones finales históricas del alumno (ficha). Sin datos de salud (steering 21)."""
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from fastapi import HTTPException

import roles
from database import get_db_connection
from services.estudiante_service import exigir_estudiante_en_alcance, verificar_acceso_estudiante_db
from services.modulo_academico import exigir_tablas

_RUN_NORMALIZADO = "REPLACE(REPLACE(REPLACE(UPPER(e.run_ipe), '.', ''), '-', ''), ' ', '')"


def promedio(notas) -> Optional[float]:
    """Promedio de las notas numéricas (las conceptuales y eximidas no entran), 1 decimal."""
    validas = [Decimal(str(n)) for n in notas if n is not None]
    if not validas:
        return None
    return float((sum(validas) / len(validas)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def armar_respuesta(filas) -> dict:
    """filas: (anio, curso_etiqueta, id_establecimiento, cod_subsector, asignatura, nota, concepto, eximido)."""
    por_anio = {}
    for anio, curso, id_est, cod, nombre, nota, concepto, eximido in filas:
        a = por_anio.setdefault(anio, {"anio": anio, "curso": curso, "id_establecimiento": id_est, "asignaturas": []})
        a["asignaturas"].append({
            "cod_subsector": cod, "asignatura": nombre,
            "nota": float(nota) if nota is not None else None, "concepto": concepto, "eximido": bool(eximido),
        })
    anios = []
    for anio in sorted(por_anio, reverse=True):
        a = por_anio[anio]
        a["asignaturas"].sort(key=lambda x: x["asignatura"] or "")
        a["promedio"] = promedio(x["nota"] for x in a["asignaturas"])
        anios.append(a)
    return {"anios": anios}


def obtener_calificaciones(rut: str, usuario: dict, anio: Optional[int] = None) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "calificacion_final", "asignatura")
        verificar_acceso_estudiante_db(rut, usuario, cur)
        exigir_estudiante_en_alcance(rut, usuario, cur)
        cur.execute(
            f"SELECT e.id_estudiante FROM matriculas.estudiante e WHERE {_RUN_NORMALIZADO} = "
            "REPLACE(REPLACE(REPLACE(UPPER(%s), '.', ''), '-', ''), ' ', '') LIMIT 1", (rut,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="El estudiante no existe.")
        id_estudiante = f[0]
        id_colegio = None
        if not roles.es_slep(usuario.get("rol")):
            id_colegio = usuario.get("id_establecimiento")
            if not id_colegio:
                raise HTTPException(status_code=403, detail="No tiene un establecimiento asociado.")
            # Las notas son de uso del colegio: debe haber estado matriculado o tener notas en el suyo.
            cur.execute(
                "SELECT 1 FROM matriculas.matricula WHERE id_estudiante = %s AND id_establecimiento = %s "
                "UNION ALL SELECT 1 FROM matriculas.calificacion_final WHERE id_estudiante = %s AND id_establecimiento = %s LIMIT 1",
                (id_estudiante, id_colegio, id_estudiante, id_colegio))
            if not cur.fetchone():
                raise HTTPException(status_code=403, detail="El estudiante no pertenece a su establecimiento.")
        sql = (
            "SELECT c.anio, COALESCE(cu.curso_etiqueta, TRIM(COALESCE(c.cod_grado::text, '') || ' ' || COALESCE(c.letra, ''))), "
            "c.id_establecimiento, c.cod_subsector, a.nombre, c.nota, c.concepto, c.eximido "
            "FROM matriculas.calificacion_final c "
            "JOIN matriculas.asignatura a ON a.cod_subsector = c.cod_subsector "
            "LEFT JOIN matriculas.curso cu ON cu.id_curso = c.id_curso "
            "WHERE c.id_estudiante = %s"
        )
        params = [id_estudiante]
        if id_colegio:
            sql += " AND c.id_establecimiento = %s"
            params.append(id_colegio)
        if anio:
            sql += " AND c.anio = %s"
            params.append(anio)
        cur.execute(sql, tuple(params))
        return armar_respuesta(cur.fetchall())
    finally:
        cur.close()
        conn.close()
