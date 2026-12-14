"""Conteos por estado de matricula y Excel de pendientes de un colegio y anio (steering 30).
Solo lectura. Sin datos de salud ni de retiro. El Excel trae telefonos y correos del apoderado: solo lo descargan los roles
de roles.puede_descargar_pendientes (el router valida el permiso y el colegio)."""
import io
import openpyxl
from openpyxl.styles import Font
from fastapi import HTTPException
from database import get_db_connection
from alcance_cursos import condicion_alcance_matriculas
from filtros_curso import condicion_curso
import reglas_listado_matricula as rlm

CABECERAS = ["Curso", "RUN alumno", "Alumno", "Apoderado titular", "Teléfono titular", "Correo titular",
             "Apoderado suplente", "Teléfono suplente", "Estado", "Estado renovación", "Método firma", "Fecha matrícula"]
HOJAS = (("faltan_por_renovar", "Faltan por renovar"), ("pendientes_firma", "Pendientes de firma"), ("matriculados", "Matriculados"))
_ANCHOS = (22, 13, 34, 32, 16, 30, 28, 16, 14, 16, 14, 14)


def _filtros(cur, establecimiento_id, anio, curso, alcance):
    where, params = "m.id_establecimiento = %s AND m.anio_escolar = %s", [establecimiento_id, anio]
    if curso:
        sql_c, p_c = condicion_curso("m.curso", curso)
        if sql_c:
            where += f" AND {sql_c}"
            params.extend(p_c)
    if alcance is not None:
        sql_a, p_a = condicion_alcance_matriculas(cur, alcance, establecimiento_id, anio)
        if sql_a:
            where += f" AND {sql_a}"
            params.extend(p_a)
    return where, params


def conteos(establecimiento_id, anio, curso=None, alcance=None) -> dict:
    """Cantidad de matriculas por cada filtro (mismas condiciones que la grilla y el Excel)."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        where, params = _filtros(cur, establecimiento_id, anio, curso, alcance)
        cols = ", ".join(f"COUNT(*) FILTER (WHERE {rlm.SQL_POR_CLAVE[k]})" for k in rlm.CLAVES)
        cur.execute(f"SELECT {cols} FROM matricula m WHERE {where}", tuple(params))
        fila = cur.fetchone()
        return {k: int(fila[i] or 0) for i, k in enumerate(rlm.CLAVES)}
    finally:
        cur.close()
        conn.close()


def obtener_filas(establecimiento_id, anio, curso=None, alcance=None) -> dict:
    """{clave: [filas]} con las 12 columnas de CABECERAS (la fecha ya como texto)."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        where, params = _filtros(cur, establecimiento_id, anio, curso, alcance)
        cur.execute(f"""
            SELECT m.curso, e.run_ipe, trim(e.nombres || ' ' || e.apellido_paterno || ' ' || COALESCE(e.apellido_materno, '')),
                   trim(COALESCE(a.nombres, '') || ' ' || COALESCE(a.apellido_paterno, '') || ' ' || COALESCE(a.apellido_materno, '')),
                   a.telefono, a.correo_electronico,
                   trim(COALESCE(s.nombres, '') || ' ' || COALESCE(s.apellido_paterno, '')), s.telefono,
                   m.estado, COALESCE(m.estado_renovacion, ''), COALESCE(m.metodo_firma, ''), m.fecha_matricula,
                   CASE WHEN {rlm.SQL_FALTAN_POR_RENOVAR} THEN 'faltan_por_renovar'
                        WHEN {rlm.SQL_PENDIENTES_FIRMA} THEN 'pendientes_firma'
                        WHEN {rlm.SQL_MATRICULADOS} THEN 'matriculados' END
            FROM matricula m
            JOIN estudiante e ON e.id_estudiante = m.id_estudiante
            LEFT JOIN apoderado a ON a.id_apoderado = e.id_apoderado_principal
            LEFT JOIN apoderado s ON s.id_apoderado = e.id_apoderado_suplente
            WHERE {where}
            ORDER BY m.cod_tipo_ensenanza, m.cod_grado, m.curso, e.apellido_paterno, e.nombres""", tuple(params))
        grupos = {k: [] for k in rlm.CLAVES}
        for f in cur.fetchall():
            if f[12] in grupos:
                grupos[f[12]].append([*f[:11], f[11].isoformat() if hasattr(f[11], "isoformat") else (f[11] or "")])
        return grupos
    finally:
        cur.close()
        conn.close()


def generar_excel(grupos: dict) -> io.BytesIO:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for clave, nombre in HOJAS:
        ws = wb.create_sheet(nombre)
        ws.append(CABECERAS)
        for c in ws[1]:
            c.font = Font(bold=True)
        for fila in grupos.get(clave, []):
            ws.append(fila)
        for col, ancho in zip("ABCDEFGHIJKL", _ANCHOS):
            ws.column_dimensions[col].width = ancho
        ws.freeze_panes = "A2"
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def exigir_colegio(establecimiento_id):
    if establecimiento_id is None:
        raise HTTPException(status_code=422, detail="Elija un establecimiento para descargar el listado de pendientes.")
