# services/asistencia_diaria_service.py
"""Asistencia diaria por curso: toma del día, grilla mensual formato SIGE y exportación (steering 21).
Las reglas (ventana de edición, estados, porcentaje) son puras y viven en reglas_asistencia.py."""
import csv
import io
from datetime import date, timedelta
from typing import Optional

from fastapi import HTTPException

import calendario_escolar as cal
import reglas_asistencia as reglas
import reglas_firma
import roles
from database import get_db_connection
from security import validar_acceso_colegio
from services import calendario_service, estructura_service, firma_service
from services.modulo_academico import exigir_tablas

TABLAS = ("curso", "asistencia_diaria", "asistencia_diaria_curso")
MESES = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
         "Septiembre", "Octubre", "Noviembre", "Diciembre"]
LEYENDA = "P presente, A ausente, NL no lectivo, NM no matriculado, SA sin asistencia"
_CURSOS_SIN_ACTIVAR = ("Por renovar", "No renueva")
_TIENE_INGRESO_CURSO = False


# ---------------------------------------------------------------- acceso
def obtener_curso(id_curso: int) -> dict:
    """Curso (dict de estructura_service) o 404. 503 si falta la migración de asistencia diaria."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, *TABLAS)
        cur.execute(
            f"SELECT {estructura_service._COLUMNAS_CURSO} FROM matriculas.curso WHERE id_curso = %s", (id_curso,)
        )
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="El curso no existe.")
        return estructura_service._curso_a_dict(f)
    finally:
        cur.close()
        conn.close()


def autorizar(usuario: dict, curso: dict) -> None:
    """403 si el curso es de otro colegio (perfiles de colegio) o queda fuera del alcance por curso."""
    validar_acceso_colegio(curso["id_establecimiento"], usuario)
    if not estructura_service.curso_en_alcance(
        usuario.get("alcance_cursos"), curso["anio"], curso["curso_textos"], curso["curso_clave"], curso["curso_etiqueta"]
    ):
        raise HTTPException(status_code=403, detail="Acceso denegado: el curso está fuera de los cursos asignados a su perfil.")


# ---------------------------------------------------------------- calendario del curso
def _contexto(cur, curso: dict) -> dict:
    ctx = calendario_service.cargar_contexto(cur, curso["id_establecimiento"], curso["anio"])
    if not ctx["periodos"] and not ctx["dias_especiales"]:
        raise HTTPException(status_code=404, detail=f"No hay calendario regional cargado para {curso['anio']}.")
    return ctx


def _motivo(ctx: dict, curso: dict, fecha: date) -> Optional[str]:
    return calendario_service.motivo_no_lectivo_en(
        ctx, fecha, curso["cod_tipo_ensenanza"], curso["cod_grado"], curso["letra"] or None
    )


def _lectivos_previos(ctx: dict, curso: dict, hoy: date, cantidad: int = reglas.VENTANA_EDICION_DIAS_LECTIVOS) -> list:
    """Los últimos `cantidad` días lectivos anteriores a hoy (busca hasta 120 días atrás)."""
    previos, f = [], hoy - timedelta(days=1)
    limite = hoy - timedelta(days=120)
    while len(previos) < cantidad and f >= limite:
        if _motivo(ctx, curso, f) is None:
            previos.append(f)
        f -= timedelta(days=1)
    return previos


# ---------------------------------------------------------------- alumnos
def _tiene_ingreso_curso(cur) -> bool:
    """matricula.fecha_ingreso_curso existe solo si se aplicó apply_fecha_ingreso_curso_migration.py."""
    global _TIENE_INGRESO_CURSO
    if _TIENE_INGRESO_CURSO:
        return True
    cur.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = 'matriculas' "
        "AND table_name = 'matricula' AND column_name = 'fecha_ingreso_curso'"
    )
    _TIENE_INGRESO_CURSO = cur.fetchone() is not None
    return _TIENE_INGRESO_CURSO


def _nombre(ap_pat, ap_mat, nombres) -> str:
    apellidos = " ".join(p for p in (ap_pat, ap_mat) if p and str(p).strip())
    return f"{apellidos}, {nombres}".strip(", ").strip() if nombres else apellidos


def _alumnos_en_rango(cur, curso: dict, desde: date, hasta: date) -> list:
    """Alumnos con matrícula en el curso que estuvo vigente en algún momento de [desde, hasta]."""
    ingreso = "COALESCE(m.fecha_ingreso_curso, m.fecha_matricula)" if _tiene_ingreso_curso(cur) else "m.fecha_matricula"
    cur.execute(
        f"""
        SELECT DISTINCT ON (m.id_estudiante)
               m.id_estudiante, e.run_ipe, e.apellido_paterno, e.apellido_materno, e.nombres,
               {ingreso} AS ingreso, m.fecha_retiro
        FROM matriculas.matricula m
        JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante
        WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND m.cod_tipo_ensenanza = %s
          AND m.curso = ANY(%s)
          AND m.estado <> 'Anulada'
          AND COALESCE(m.estado_renovacion, '') NOT IN %s
          AND ({ingreso} IS NULL OR {ingreso} <= %s)
          AND (m.fecha_retiro IS NULL OR m.fecha_retiro >= %s)
        ORDER BY m.id_estudiante, m.fecha_matricula DESC NULLS LAST, m.id_matricula DESC
        """,
        (curso["id_establecimiento"], curso["anio"], curso["cod_tipo_ensenanza"], list(curso["curso_textos"]),
         _CURSOS_SIN_ACTIVAR, hasta, desde),
    )
    alumnos = [
        {"id_estudiante": r[0], "run": r[1], "nombre": _nombre(r[2], r[3], r[4]), "ingreso": r[5], "retiro": r[6]}
        for r in cur.fetchall()
    ]
    alumnos.sort(key=lambda a: (a["nombre"] or "").upper())
    return alumnos


def alumnos_del_curso_en_fecha(cur, curso: dict, fecha: date) -> list:
    """Alumnos que pertenecen al curso en esa fecha (matriculados y no retirados antes de ella)."""
    return _alumnos_en_rango(cur, curso, fecha, fecha)


# ---------------------------------------------------------------- toma del día
def obtener_dia(curso: dict, fecha: date, usuario: dict, hoy: Optional[date] = None) -> dict:
    hoy = hoy or date.today()
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, *TABLAS)
        ctx = _contexto(cur, curso)
        motivo = _motivo(ctx, curso, fecha)
        razon = reglas.razon_no_editable(
            usuario.get("rol"), fecha, hoy, _lectivos_previos(ctx, curso, hoy), motivo
        )
        alumnos = alumnos_del_curso_en_fecha(cur, curso, fecha) if motivo is None else []
        cur.execute(
            "SELECT 1 FROM matriculas.asistencia_diaria_curso WHERE id_curso = %s AND fecha = %s AND id_bloque = 0",
            (curso["id_curso"], fecha),
        )
        tomada = cur.fetchone() is not None
        cur.execute(
            "SELECT id_estudiante, estado FROM matriculas.asistencia_diaria "
            "WHERE id_curso = %s AND fecha = %s AND id_bloque = 0",
            (curso["id_curso"], fecha),
        )
        guardados = {r[0]: r[1] for r in cur.fetchall()}
        firma_aplicada = firma_service.firma_disponible(cur)
        firma = firma_service.firma_vigente(cur, curso["id_curso"], fecha, 0)
        return {
            "id_curso": curso["id_curso"], "curso": curso["curso_etiqueta"], "fecha": fecha.isoformat(),
            "lectivo": motivo is None,
            "motivo_no_lectivo": cal.ETIQUETAS_TIPO.get(motivo, motivo) if motivo else None,
            "tomada": tomada,
            "editable": razon is None,
            "motivo_no_editable": razon,
            "ventana_dias_lectivos": reglas.VENTANA_EDICION_DIAS_LECTIVOS,
            "firma": firma,
            "firma_obligatoria": reglas_firma.firma_obligatoria(),
            "firma_disponible": firma_aplicada,
            "alumnos": [
                {"id_estudiante": a["id_estudiante"], "run": a["run"], "nombre": a["nombre"],
                 "estado": guardados.get(a["id_estudiante"])}
                for a in alumnos
            ],
        }
    finally:
        cur.close()
        conn.close()


def guardar_asistencia(curso: dict, fecha: date, lista: list, usuario: dict, hoy: Optional[date] = None,
                       firma: Optional[dict] = None) -> dict:
    """Guarda la asistencia del día en una transacción: UPSERT por alumno + fila de curso-día.
    lista: [{id_estudiante, estado 'P'|'A'}]. id_usuario sale siempre del JWT (usuario).
    firma: {'via': 'mineduc'|'totp_rgm', 'codigo': '123456'} opcional (steering 24). El código se verifica
    antes de abrir la escritura y nunca se guarda; la firma se escribe en la misma transacción."""
    hoy = hoy or date.today()
    if fecha > hoy:
        raise HTTPException(status_code=422, detail="No se puede registrar asistencia de una fecha futura.")
    if not lista:
        raise HTTPException(status_code=422, detail="No se enviaron alumnos.")
    vistos = set()
    for item in lista:
        if item.get("estado") not in reglas.ESTADOS_GUARDABLES:
            raise HTTPException(status_code=422, detail="El estado de cada alumno debe ser 'P' (presente) o 'A' (ausente).")
        if item["id_estudiante"] in vistos:
            raise HTTPException(status_code=422, detail="Hay alumnos repetidos en la lista.")
        vistos.add(item["id_estudiante"])
    codigo = (firma or {}).get("codigo")
    # Fase 1 (lectura): validaciones. La conexion se cierra antes de llamar a Mineduc (hasta 8 s).
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, *TABLAS)
        ctx = _contexto(cur, curso)
        motivo = _motivo(ctx, curso, fecha)
        razon = reglas.razon_no_editable(
            usuario.get("rol"), fecha, hoy, _lectivos_previos(ctx, curso, hoy), motivo
        )
        if razon:
            estado_http = 422 if motivo else 403
            raise HTTPException(status_code=estado_http, detail=razon)
        permitidos = {a["id_estudiante"] for a in alumnos_del_curso_en_fecha(cur, curso, fecha)}
        ajenos = sorted(vistos - permitidos)
        if ajenos:
            raise HTTPException(
                status_code=422, detail=f"Hay {len(ajenos)} alumno(s) que no pertenecen al curso en esa fecha."
            )
        if codigo:
            exigir_tablas(cur, *firma_service.TABLAS)
        vigente = firma_service.firma_vigente(cur, curso["id_curso"], fecha, 0)
        if not codigo:
            if vigente:
                raise HTTPException(
                    status_code=409,
                    detail="La asistencia ya está firmada: para modificarla debe firmar de nuevo.",
                )
            if reglas_firma.firma_obligatoria():
                exigir_tablas(cur, *firma_service.TABLAS)
                raise HTTPException(status_code=422, detail="Firme la asistencia para guardarla.")
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    verificada = None
    if codigo:
        verificada = firma_service.verificar_firma(usuario, (firma or {}).get("via") or "mineduc", codigo)
    # Fase 2 (escritura): asistencia y firma en la misma transaccion.
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        from psycopg2.extras import execute_values
        id_usuario = usuario.get("id_usuario")
        execute_values(
            cur,
            "INSERT INTO matriculas.asistencia_diaria (id_curso, fecha, id_bloque, id_estudiante, estado, registrado_por) "
            "VALUES %s ON CONFLICT (id_curso, fecha, id_bloque, id_estudiante) DO UPDATE SET "
            "estado = EXCLUDED.estado, registrado_por = EXCLUDED.registrado_por, actualizado_en = now()",
            [(curso["id_curso"], fecha, 0, i["id_estudiante"], i["estado"], id_usuario) for i in lista],
        )
        cur.execute(
            "INSERT INTO matriculas.asistencia_diaria_curso (id_curso, fecha, id_bloque, registrado_por) "
            "VALUES (%s, %s, 0, %s) ON CONFLICT (id_curso, fecha, id_bloque) DO UPDATE SET "
            "registrado_por = EXCLUDED.registrado_por, registrado_en = now()",
            (curso["id_curso"], fecha, id_usuario),
        )
        if verificada:
            firma_service.registrar_firma(cur, curso, fecha, 0, lista, usuario, verificada["via"], verificada["run"])
        conn.commit()
        return {"ok": True, "guardados": len(lista), "fecha": fecha.isoformat(), "tomada": True,
                "firmada": verificada is not None, "firma_via": verificada["via"] if verificada else None}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------- grilla mensual
def grilla_mensual(curso: dict, anio: int, mes: int, hoy: Optional[date] = None) -> dict:
    hoy = hoy or date.today()
    if not 1 <= mes <= 12:
        raise HTTPException(status_code=422, detail="El mes debe estar entre 1 y 12.")
    if anio != curso["anio"]:
        raise HTTPException(status_code=422, detail=f"El curso pertenece al año escolar {curso['anio']}.")
    dias = reglas.dias_de_mes(anio, mes)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, *TABLAS)
        ctx = _contexto(cur, curso)
        lectivos = {d for d in dias if _motivo(ctx, curso, d) is None}
        alumnos = _alumnos_en_rango(cur, curso, dias[0], dias[-1])
        cur.execute(
            "SELECT id_estudiante, fecha, estado FROM matriculas.asistencia_diaria "
            "WHERE id_curso = %s AND id_bloque = 0 AND fecha BETWEEN %s AND %s",
            (curso["id_curso"], dias[0], dias[-1]),
        )
        registros = {(r[0], r[1]): r[2] for r in cur.fetchall()}
        cur.execute(
            "SELECT fecha FROM matriculas.asistencia_diaria_curso "
            "WHERE id_curso = %s AND id_bloque = 0 AND fecha BETWEEN %s AND %s",
            (curso["id_curso"], dias[0], dias[-1]),
        )
        tomados = sorted(r[0] for r in cur.fetchall())
        firmas = firma_service.firmas_del_rango(cur, curso["id_curso"], dias[0], dias[-1])
    finally:
        cur.close()
        conn.close()
    filas = reglas.construir_grilla(alumnos, dias, lectivos, registros, hoy)
    return {
        "id_curso": curso["id_curso"], "curso": curso["curso_etiqueta"], "anio": anio, "mes": mes,
        "mes_nombre": MESES[mes],
        "dias": [{"dia": d.day, "fecha": d.isoformat(), "lectivo": d in lectivos, "tomado": d in tomados,
                  "dia_semana": "LMXJVSD"[d.weekday()]} for d in dias],
        "dias_trabajados_mes": len(lectivos),
        "dias_tomados": [d.isoformat() for d in tomados],
        "firmas": firmas,
        "alumnos": filas,
    }


# ---------------------------------------------------------------- exportación
def _cabecera(grilla: dict) -> list:
    return (["N°", "RUN", "Nombre"] + [str(d["dia"]) for d in grilla["dias"]]
            + ["Días trabajados", "Asistentes", "% asistencia"])


def _fila(n: int, a: dict) -> list:
    pct = a["porcentaje"]
    return ([n, a["run"] or "", a["nombre"]] + list(a["celdas"])
            + [a["dias_trabajados"], a["presentes"], "" if pct is None else pct])


def exportar_grilla_csv(grilla: dict) -> io.BytesIO:
    """CSV UTF-8 con BOM y ';' como separador (el Excel en español lo abre directo)."""
    texto = io.StringIO()
    w = csv.writer(texto, delimiter=";", lineterminator="\r\n")
    w.writerow([f"Asistencia {grilla['mes_nombre']} {grilla['anio']} - {grilla['curso']}"])
    w.writerow([f"Días trabajados del mes: {grilla['dias_trabajados_mes']}", LEYENDA])
    w.writerow(_cabecera(grilla))
    for n, a in enumerate(grilla["alumnos"], 1):
        w.writerow(_fila(n, a))
    return io.BytesIO(texto.getvalue().encode("utf-8-sig"))


def exportar_grilla_excel(grilla: dict) -> io.BytesIO:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"{grilla['mes_nombre']} {grilla['anio']}"[:31]
    ws.append([f"Asistencia {grilla['mes_nombre']} {grilla['anio']} - {grilla['curso']}"])
    ws.append([f"Días trabajados del mes: {grilla['dias_trabajados_mes']}. {LEYENDA}."])
    ws.append(_cabecera(grilla))
    cabecera = ws.max_row
    for n, a in enumerate(grilla["alumnos"], 1):
        ws.append(_fila(n, a))
    ws["A1"].font = Font(bold=True, size=13)
    relleno = PatternFill("solid", fgColor="25306B")
    for celda in ws[cabecera]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = relleno
        celda.alignment = Alignment(horizontal="center")
    colores = {"A": "FCA5A5", "NL": "E5E7EB", "NM": "D1D5DB", "SA": "FDE68A"}
    primera_dia = 4
    for fila in ws.iter_rows(min_row=cabecera + 1):
        for celda in fila[primera_dia - 1: primera_dia - 1 + len(grilla["dias"])]:
            celda.alignment = Alignment(horizontal="center")
            if celda.value in colores:
                celda.fill = PatternFill("solid", fgColor=colores[celda.value])
    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 13
    ws.column_dimensions["C"].width = 38
    for i in range(len(grilla["dias"])):
        ws.column_dimensions[get_column_letter(primera_dia + i)].width = 4.5
    for i in range(3):
        ws.column_dimensions[get_column_letter(primera_dia + len(grilla["dias"]) + i)].width = 14
    ws.freeze_panes = ws.cell(row=cabecera + 1, column=primera_dia)
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
