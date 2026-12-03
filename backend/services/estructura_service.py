# services/estructura_service.py
"""Estructura académica: cursos del colegio y catálogo de asignaturas (steering 21)."""
from typing import Optional

from fastapi import HTTPException

import alcance_cursos
from database import get_db_connection
from services.modulo_academico import exigir_tablas

JORNADAS = {1: "Mañana", 2: "Tarde", 3: "Mañana y tarde", 4: "Vespertina"}


def curso_en_alcance(alcance, anio, textos, clave, etiqueta=None) -> bool:
    """Un curso entra en el alcance si alguno de sus textos de matricula.curso (o su clave) está concedido."""
    if alcance is None:
        return True
    candidatos = list(textos or []) + [etiqueta or clave or ""]
    return any(alcance_cursos.curso_en_alcance(alcance, anio, t) for t in candidatos if t)


def _curso_a_dict(f) -> dict:
    return {
        "id_curso": f[0], "anio": f[1], "id_establecimiento": f[2], "cod_tipo_ensenanza": f[3], "cod_grado": f[4],
        "letra": f[5], "curso_clave": f[6], "curso_etiqueta": f[7], "curso_textos": list(f[8] or []),
        "jornada": f[9], "jornada_texto": JORNADAS.get(f[9]) if f[9] else None,
        "run_profesor_jefe": f[10], "nombre_profesor_jefe": f[11],
    }


_COLUMNAS_CURSO = (
    "id_curso, anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, curso_clave, curso_etiqueta, "
    "curso_textos, jornada, run_profesor_jefe, nombre_profesor_jefe"
)


def listar_cursos(id_establecimiento: int, anio: int, alcance) -> list:
    """Cursos del colegio y año. Un acceso acotado (alcance frozenset) solo recibe sus cursos; alcance vacío = ninguno."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "curso")
        cur.execute(
            f"SELECT {_COLUMNAS_CURSO} FROM matriculas.curso WHERE id_establecimiento = %s AND anio = %s "
            "ORDER BY cod_tipo_ensenanza, cod_grado, letra",
            (id_establecimiento, anio),
        )
        cursos = [_curso_a_dict(f) for f in cur.fetchall()]
    finally:
        cur.close()
        conn.close()
    return [c for c in cursos if curso_en_alcance(alcance, anio, c["curso_textos"], c["curso_clave"], c["curso_etiqueta"])]


def establecimiento_de_curso(id_curso: int) -> int:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "curso")
        cur.execute("SELECT id_establecimiento FROM matriculas.curso WHERE id_curso = %s", (id_curso,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="El curso no existe.")
        return f[0]
    finally:
        cur.close()
        conn.close()


def actualizar_curso(id_curso: int, campos: dict) -> dict:
    """campos: subconjunto de jornada (1-4 o None), run_profesor_jefe, nombre_profesor_jefe. Solo se tocan los presentes."""
    permitidos = ("jornada", "run_profesor_jefe", "nombre_profesor_jefe")
    sets, params = [], []
    for clave in permitidos:
        if clave in campos:
            valor = campos[clave]
            if clave == "jornada":
                if valor is not None and valor not in JORNADAS:
                    raise HTTPException(status_code=422, detail="La jornada debe ser 1 (mañana), 2 (tarde), 3 (mañana y tarde) o 4 (vespertina).")
            else:
                valor = (str(valor).strip() or None) if valor is not None else None
            sets.append(f"{clave} = %s")
            params.append(valor)
    if not sets:
        raise HTTPException(status_code=422, detail="No hay campos para actualizar.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "curso")
        cur.execute(
            f"UPDATE matriculas.curso SET {', '.join(sets)} WHERE id_curso = %s RETURNING {_COLUMNAS_CURSO}",
            tuple(params) + (id_curso,),
        )
        f = cur.fetchone()
        if not f:
            conn.rollback()
            raise HTTPException(status_code=404, detail="El curso no existe.")
        conn.commit()
        return _curso_a_dict(f)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def listar_asignaturas(q: Optional[str], limite: int = 100) -> list:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "asignatura")
        limite = max(1, min(int(limite), 500))
        if q and q.strip():
            cur.execute(
                "SELECT cod_subsector, nombre FROM matriculas.asignatura WHERE nombre ILIKE %s ORDER BY nombre LIMIT %s",
                (f"%{q.strip()}%", limite),
            )
        else:
            cur.execute("SELECT cod_subsector, nombre FROM matriculas.asignatura ORDER BY nombre LIMIT %s", (limite,))
        return [{"cod_subsector": r[0], "nombre": r[1]} for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()
