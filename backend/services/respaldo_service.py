"""Documentos de respaldo de la matrícula y procedimiento de baja por ausencia prolongada (Res. Ex. 0432/2023).

Documentos: certificado de promoción (alta, fn2DA), declaración de baja (fn2CA), convalidación de estudios
de migrantes (fn28A), certificado de traslado, resolución, informe de ausencia. Archivos en storage_service.
"""
import os
import re
import uuid
from datetime import date, datetime, timezone

from fastapi import HTTPException

import reglas_ausencia as ra
from database import get_db_connection
from services import storage_service
from services.matricula_service import _es_usuario_acotado
from alcance_cursos import exigir_curso_en_alcance, curso_en_alcance

TIPOS_DOCUMENTO = {
    "certificado_promocion": "Certificado de promoción / estudios (alta)",
    "declaracion_baja": "Declaración de baja firmada por el apoderado",
    "convalidacion_estudios": "Convalidación / reconocimiento de estudios (migrante)",
    "certificado_traslado": "Certificado de traslado / alumno regular",
    "resolucion": "Resolución (excedente, intercambio, otra)",
    "informe_ausencia": "Informe de ausencia prolongada ratificado por la dirección",
    "otro": "Otro respaldo",
}
# Etiqueta corta de cada tipo para el nombre visible del archivo ("<Tipo> - <RUN> - <fecha>.<ext>").
ETIQUETAS_CORTAS = {
    "certificado_promocion": "Certificado de promoción",
    "declaracion_baja": "Declaración de baja",
    "convalidacion_estudios": "Convalidación de estudios",
    "certificado_traslado": "Certificado de traslado",
    "resolucion": "Resolución",
    "informe_ausencia": "Informe de ausencia",
    "otro": "Otro respaldo",
}
MARCADOR_DOCUMENTO_PENDIENTE = "[Documento pendiente]"
MOTIVO_PENDIENTE_MIN = 5

EXTENSIONES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def _sin_caracteres_de_ruta(texto) -> str:
    """Quita caracteres no permitidos en nombres de archivo y colapsa espacios."""
    return " ".join(re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", str(texto or "")).split())


def nombre_documento(tipo, run, fecha, ext) -> str:
    """Nombre visible del archivo: '<Tipo> - <RUN> - <YYYY-MM-DD><.ext>'. Función pura."""
    etiqueta = ETIQUETAS_CORTAS.get(tipo) or _sin_caracteres_de_ruta(tipo) or "Documento"
    if hasattr(fecha, "isoformat"):
        fecha_txt = fecha.date().isoformat() if isinstance(fecha, datetime) else fecha.isoformat()
    else:
        fecha_txt = str(fecha or "")[:10]
    ext = str(ext or "").lower()
    if ext and not ext.startswith("."):
        ext = "." + ext
    ext = _sin_caracteres_de_ruta(ext)
    run_txt = _sin_caracteres_de_ruta(run) or "sin RUN"
    return f"{etiqueta} - {run_txt} - {_sin_caracteres_de_ruta(fecha_txt)}{ext}"[:255]


def observacion_documento_pendiente(tipo, motivo):
    """Texto para matricula.observaciones cuando el documento de respaldo no se presentó, o None si no aplica.
    Lanza 422 si el tipo no existe o el motivo tiene menos de 5 caracteres. Función pura."""
    tipo = (tipo or "").strip()
    motivo_limpio = " ".join(str(motivo or "").split())
    if not tipo and not motivo_limpio:
        return None
    if tipo not in TIPOS_DOCUMENTO:
        raise HTTPException(status_code=422, detail="Tipo de documento pendiente no válido.")
    if len(motivo_limpio) < MOTIVO_PENDIENTE_MIN:
        raise HTTPException(status_code=422, detail="Indique el motivo por el que no se presentó el documento (mínimo 5 caracteres).")
    return f"{MARCADOR_DOCUMENTO_PENDIENTE} {ETIQUETAS_CORTAS.get(tipo, tipo)}: {motivo_limpio}"


def _matricula(cur, id_matricula, usuario):
    cur.execute("SELECT m.id_establecimiento, m.estado, m.anio_escolar, e.run_ipe, m.curso FROM matriculas.matricula m "
                "JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante WHERE m.id_matricula = %s",
                (id_matricula,))
    fila = cur.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
    if _es_usuario_acotado(usuario):
        if not usuario.get("id_establecimiento") or fila[0] != usuario.get("id_establecimiento"):
            raise HTTPException(status_code=403, detail="No tiene permisos sobre esta matrícula.")
        # Alcance por curso (None = todo el colegio).
        exigir_curso_en_alcance(usuario, fila[2], fila[4])
    return fila


def _listar_docs(cur, id_matricula):
    cur.execute("""SELECT id_documento, tipo, nombre_archivo, fecha_documento, observacion, correo, fecha_carga
                   FROM matriculas.documento_matricula WHERE id_matricula = %s AND NOT anulado ORDER BY fecha_carga DESC""",
                (id_matricula,))
    return [{"id_documento": r[0], "tipo": r[1], "tipo_texto": TIPOS_DOCUMENTO.get(r[1], r[1]), "nombre_archivo": r[2],
             "fecha_documento": r[3].isoformat() if r[3] else None, "observacion": r[4], "subido_por": r[5],
             "fecha_carga": r[6].isoformat()} for r in cur.fetchall()]


def listar_documentos(id_matricula, usuario):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _matricula(cur, id_matricula, usuario)
        return {"documentos": _listar_docs(cur, id_matricula), "tipos": TIPOS_DOCUMENTO}
    finally:
        cur.close()
        conn.close()


def _guardar_doc(cur, id_matricula, tipo, contenido, filename, usuario, fecha_documento=None, observacion=None, run=None):
    if tipo not in TIPOS_DOCUMENTO:
        raise HTTPException(status_code=422, detail="Tipo de documento no válido.")
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in EXTENSIONES:
        raise HTTPException(status_code=422, detail="Formato no permitido: use PDF, JPG o PNG.")
    clave = f"respaldos/{tipo}/mat_{id_matricula}_{uuid.uuid4().hex[:10]}{ext}"
    storage_service.guardar_archivo(contenido, clave, content_type=EXTENSIONES[ext])
    # Nombre visible generado; el nombre original queda como metadata en la observación.
    nombre = nombre_documento(tipo, run, fecha_documento or date.today(), ext)
    obs_final = " | ".join(x for x in (observacion, f"Archivo original: {_sin_caracteres_de_ruta(filename)[:150]}") if x)
    cur.execute("""INSERT INTO matriculas.documento_matricula (id_matricula, tipo, nombre_archivo, ruta, fecha_documento,
                       observacion, id_usuario, correo) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id_documento""",
                (id_matricula, tipo, nombre, clave, fecha_documento, obs_final,
                 usuario.get("id_usuario"), usuario.get("sub")))
    return cur.fetchone()[0]


def subir_documento(id_matricula, tipo, contenido, filename, usuario, fecha_documento=None, observacion=None):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        fila_mat = _matricula(cur, id_matricula, usuario)
        id_doc = _guardar_doc(cur, id_matricula, tipo, contenido, filename, usuario, fecha_documento, observacion,
                              run=fila_mat[3])
        conn.commit()
        return {"ok": True, "id_documento": id_doc}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def obtener_documento(id_documento, usuario):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_matricula, ruta, nombre_archivo FROM matriculas.documento_matricula "
                    "WHERE id_documento = %s AND NOT anulado", (id_documento,))
        fila = cur.fetchone()
        if not fila:
            raise HTTPException(status_code=404, detail="Documento no encontrado.")
        _matricula(cur, fila[0], usuario)
        return fila[1], fila[2]
    finally:
        cur.close()
        conn.close()


def anular_documento(id_documento, motivo, usuario):
    if not (motivo or "").strip():
        raise HTTPException(status_code=422, detail="Indique el motivo para anular el documento.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_matricula FROM matriculas.documento_matricula WHERE id_documento = %s AND NOT anulado",
                    (id_documento,))
        fila = cur.fetchone()
        if not fila:
            raise HTTPException(status_code=404, detail="Documento no encontrado.")
        _matricula(cur, fila[0], usuario)
        cur.execute("UPDATE matriculas.documento_matricula SET anulado = true, motivo_anulacion = %s WHERE id_documento = %s",
                    (motivo.strip()[:300], id_documento))
        conn.commit()
        return {"ok": True}
    finally:
        cur.close()
        conn.close()


# ------------------------------------------------------------------ ausencia prolongada (Res. 0432)
def _gestiones(cur, id_seg):
    cur.execute("""SELECT g.id_gestion, g.tipo, g.fecha_hora, g.medio, g.contacto_logrado, g.detalle, g.id_documento,
                          d.nombre_archivo
                   FROM matriculas.gestion_ausencia g
                   LEFT JOIN matriculas.documento_matricula d ON d.id_documento = g.id_documento AND NOT d.anulado
                   WHERE g.id_seguimiento = %s ORDER BY g.fecha_hora""", (id_seg,))
    return [{"id_gestion": r[0], "tipo": r[1], "fecha_hora": r[2], "medio": r[3], "contacto_logrado": r[4],
             "detalle": r[5], "id_documento": r[6], "tiene_documento": bool(r[7]), "nombre_archivo": r[7]}
            for r in cur.fetchall()]


def _seguimiento(cur, id_matricula):
    cur.execute("""SELECT id_seguimiento, fecha_inicio_ausencia, estado, resultado, observacion, creado_en
                   FROM matriculas.seguimiento_ausencia WHERE id_matricula = %s ORDER BY id_seguimiento DESC LIMIT 1""",
                (id_matricula,))
    s = cur.fetchone()
    if not s:
        return None
    gestiones = _gestiones(cur, s[0])
    out = {"id_seguimiento": s[0], "fecha_inicio_ausencia": s[1].isoformat(), "estado": s[2], "resultado": s[3],
           "observacion": s[4], "gestiones": [{**g, "fecha_hora": g["fecha_hora"].isoformat()} for g in gestiones]}
    if s[2] == "abierto":
        ev = ra.evaluar(s[1], gestiones, date.today())
        out["evaluacion"] = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in ev.items()}
    return out


def obtener_seguimiento(id_matricula, usuario):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _matricula(cur, id_matricula, usuario)
        return {"seguimiento": _seguimiento(cur, id_matricula)}
    finally:
        cur.close()
        conn.close()


def abrir_seguimiento(id_matricula, fecha_inicio, observacion, usuario):
    if fecha_inicio > date.today():
        raise HTTPException(status_code=422, detail="La fecha de inicio de la ausencia no puede ser futura.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        fila = _matricula(cur, id_matricula, usuario)
        if fila[1] not in ("Activa", "Promovido", "Repitente", "Pendiente Retiro"):
            raise HTTPException(status_code=409, detail="Solo se abre seguimiento a matrículas vigentes.")
        cur.execute("""INSERT INTO matriculas.seguimiento_ausencia (id_matricula, fecha_inicio_ausencia, observacion, id_usuario)
                       VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id_seguimiento""",
                    (id_matricula, fecha_inicio, observacion or None, usuario.get("id_usuario")))
        if cur.fetchone() is None:
            raise HTTPException(status_code=409, detail="Ya existe un seguimiento abierto para esta matrícula.")
        conn.commit()
        return {"seguimiento": _seguimiento(cur, id_matricula)}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def _seg_abierto(cur, id_matricula):
    cur.execute("SELECT id_seguimiento, fecha_inicio_ausencia FROM matriculas.seguimiento_ausencia "
                "WHERE id_matricula = %s AND estado = 'abierto'", (id_matricula,))
    s = cur.fetchone()
    if not s:
        raise HTTPException(status_code=404, detail="No hay un seguimiento abierto para esta matrícula.")
    return s


def registrar_gestion(id_matricula, tipo, fecha_hora, medio, contacto_logrado, detalle, archivo, usuario):
    if tipo not in ("llamada", "correo_carta", "visita", "informe_direccion"):
        raise HTTPException(status_code=422, detail="Tipo de gestión no válido.")
    if tipo == "informe_direccion" and not archivo:
        raise HTTPException(status_code=422, detail="Adjunte el informe ratificado por la dirección.")
    if fecha_hora.replace(tzinfo=None) > datetime.now():
        raise HTTPException(status_code=422, detail="La fecha de la gestión no puede ser futura.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        fila_mat = _matricula(cur, id_matricula, usuario)
        id_seg, _ = _seg_abierto(cur, id_matricula)
        id_doc = None
        if archivo:
            contenido, filename = archivo
            id_doc = _guardar_doc(cur, id_matricula, "informe_ausencia" if tipo == "informe_direccion" else "otro",
                                  contenido, filename, usuario, fecha_hora.date(), f"Respaldo gestión: {tipo}",
                                  run=fila_mat[3])
        cur.execute("""INSERT INTO matriculas.gestion_ausencia (id_seguimiento, tipo, fecha_hora, medio, contacto_logrado,
                           detalle, id_documento, id_usuario) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (id_seg, tipo, fecha_hora, (medio or None), bool(contacto_logrado), (detalle or None), id_doc,
                     usuario.get("id_usuario")))
        conn.commit()
        return {"seguimiento": _seguimiento(cur, id_matricula)}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def cerrar_seguimiento(id_matricula, resultado, observacion, usuario):
    if resultado not in ("reintegrado", "justificado", "derivado_tribunal", "anulado"):
        raise HTTPException(status_code=422, detail="Resultado no válido.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _matricula(cur, id_matricula, usuario)
        id_seg, _ = _seg_abierto(cur, id_matricula)
        cur.execute("UPDATE matriculas.seguimiento_ausencia SET estado = 'cerrado', resultado = %s, cerrado_en = now(), "
                    "observacion = COALESCE(%s, observacion) WHERE id_seguimiento = %s", (resultado, observacion or None, id_seg))
        conn.commit()
        return {"seguimiento": _seguimiento(cur, id_matricula)}
    finally:
        cur.close()
        conn.close()


def aplicar_baja(id_matricula, usuario):
    """Baja excepcional: solo si las reglas de la Res. 0432 la permiten. Deja el informe como respaldo."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _matricula(cur, id_matricula, usuario)
        id_seg, inicio = _seg_abierto(cur, id_matricula)
        ev = ra.evaluar(inicio, _gestiones(cur, id_seg), date.today())
        if not ev["puede_dar_baja"]:
            raise HTTPException(status_code=409, detail="Aún no procede la baja: " + ev["alerta"])
        cur.execute("""UPDATE matriculas.matricula SET estado = 'Retirada', fecha_retiro = CURRENT_DATE, motivo_retiro = %s
                       WHERE id_matricula = %s""", (ra.MOTIVO_BAJA, id_matricula))
        cur.execute("UPDATE matriculas.seguimiento_ausencia SET estado = 'cerrado', resultado = 'baja_aplicada', "
                    "cerrado_en = now() WHERE id_seguimiento = %s", (id_seg,))
        conn.commit()
        return {"ok": True, "mensaje": "Baja registrada por ausencia prolongada (Res. Ex. 0432/2023)."}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def alertas_ausencia(id_establecimiento, usuario):
    """Alumnos vigentes con último mes registrado en 0% de asistencia (posible ausencia prolongada) y
    seguimientos abiertos con su etapa. Con la asistencia diaria (V2) se calculará desde el día exacto."""
    if _es_usuario_acotado(usuario):
        id_establecimiento = usuario.get("id_establecimiento")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        filtro = "AND m.id_establecimiento = %s" if id_establecimiento else ""
        params = [id_establecimiento] if id_establecimiento else []
        cur.execute(f"""
            WITH ult AS (
                SELECT DISTINCT ON (a.id_estudiante, a.id_establecimiento) a.id_estudiante, a.id_establecimiento,
                       a.anio_academico, a.mes_glosa, a.pct_asist
                FROM matriculas.asistencia_mensual a WHERE a.segmento = 'escolar'
                ORDER BY a.id_estudiante, a.id_establecimiento, a.anio_academico DESC, a.mes_codigo DESC)
            SELECT m.id_matricula, e.run_ipe, e.nombres, e.apellido_paterno, m.curso, ult.mes_glosa, est.rbd,
                   (SELECT s.id_seguimiento FROM matriculas.seguimiento_ausencia s
                     WHERE s.id_matricula = m.id_matricula AND s.estado = 'abierto') AS seg,
                   m.anio_escolar
            FROM ult
            JOIN matriculas.matricula m ON m.id_estudiante = ult.id_estudiante AND m.id_establecimiento = ult.id_establecimiento
                 AND m.anio_escolar = ult.anio_academico AND m.estado IN ('Activa', 'Promovido', 'Repitente')
            JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante
            JOIN matriculas.establecimiento est ON est.id_establecimiento = m.id_establecimiento
            WHERE ult.pct_asist = 0 {filtro}
            ORDER BY est.rbd, m.curso, e.apellido_paterno""", params)
        return {"alertas": [{"id_matricula": r[0], "run": r[1], "estudiante": f"{r[2]} {r[3]}", "curso": r[4],
                             "ultimo_mes": r[5], "rbd": r[6], "con_seguimiento": bool(r[7])}
                            for r in cur.fetchall()
                            if curso_en_alcance(usuario.get("alcance_cursos"), r[8], r[4])]}
    finally:
        cur.close()
        conn.close()
