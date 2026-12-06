# services/anulacion_matricula_service.py
"""Anulación de matrícula por error de registro (steering 26).
Director/a (Colegio) y TI anulan con motivo; Matriculador y Docente_Jefe solicitan y el Director/a aprueba o rechaza.
Nada se borra: la matrícula queda en estado 'Anulada' con motivo, autor y fecha. El correlativo EDE no se reutiliza
(correlativo_contador es monótono; este módulo no lo toca). Sin la migración responde 503 nombrando el script."""
from fastapi import HTTPException
import roles
from alcance_cursos import exigir_curso_en_alcance
from database import get_db_connection
from reglas_anulacion import validar_estado_anulable, validar_motivo
from services import aviso_service
from services.matricula_service import bloquear_estudiante
from services.modulo_academico import existe_tabla

MIGRACION = "apply_anulacion_matricula_migration.py"
TABLA_SOLICITUD = "matricula_anulacion_solicitud"
ENLACE_MATRICULAS = "/matriculas"


def _exigir_migracion(cur) -> None:
    if not existe_tabla(cur, TABLA_SOLICITUD) or not existe_tabla(cur, aviso_service.TABLA):
        raise HTTPException(status_code=503, detail=f"Anulación de matrícula no disponible: falta aplicar la migración {MIGRACION}.")


def _es_ti(usuario: dict) -> bool:
    """Opera sobre cualquier colegio: TI y Admision SLEP (nombre historico)."""
    return roles.opera_en_cualquier_colegio(usuario.get("rol"))


def _leer_matricula(cur, id_matricula: int, bloquear: bool = False):
    sql = ("SELECT m.id_matricula, m.id_estudiante, m.id_establecimiento, m.anio_escolar, m.curso, m.estado, "
           "m.id_usuario_ejecutor, e.nombres, e.apellido_paterno, est.nombre "
           "FROM matricula m INNER JOIN estudiante e ON e.id_estudiante = m.id_estudiante "
           "INNER JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento "
           "WHERE m.id_matricula = %s")
    if bloquear:
        sql += " FOR UPDATE OF m"
    cur.execute(sql, (id_matricula,))
    fila = cur.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
    return fila


def _validar_colegio(usuario: dict, fila) -> None:
    """403 si la matrícula es de otro colegio o está fuera del alcance por curso. TI opera en cualquiera."""
    if _es_ti(usuario):
        return
    id_est = usuario.get("id_establecimiento")
    if not id_est or int(fila[2]) != int(id_est):
        raise HTTPException(status_code=403, detail="No tiene permisos sobre matrículas de otro establecimiento.")
    exigir_curso_en_alcance(usuario, fila[3], fila[4])


def _nombre_alumno(fila) -> str:
    return f"{fila[7] or ''} {fila[8] or ''}".strip()


def _nombre_actor(usuario: dict) -> str:
    return usuario.get("nombre") or usuario.get("sub") or "Un funcionario"


def _correos_de(cur, ids) -> list:
    ids = sorted({int(i) for i in ids if i})
    if not ids:
        return []
    cur.execute("SELECT email_institucional FROM usuario WHERE id_usuario = ANY(%s)", (ids,))
    return [f[0] for f in cur.fetchall() if f[0]]


def _despachar(tareas, background_tasks) -> None:
    """Programa los correos (nunca bloquean ni lanzan)."""
    for fn, args in tareas:
        if background_tasks is not None:
            background_tasks.add_task(fn, *args)
        else:
            fn(*args)


def _aplicar_anulacion(cur, fila, usuario: dict, motivo: str):
    """Marca la matrícula como Anulada. Devuelve el id de solicitud pendiente que cerró (o None) y el solicitante."""
    cur.execute(
        "UPDATE matricula SET estado = 'Anulada', estado_previo_anulacion = %s, anulada_por = %s, anulada_en = now(), "
        "motivo_anulacion = %s, "
        "observaciones = CONCAT(COALESCE(observaciones, ''), CASE WHEN COALESCE(observaciones, '') = '' THEN '' ELSE ' | ' END, %s) "
        "WHERE id_matricula = %s",
        (fila[5], usuario.get("id_usuario"), motivo, f"[Anulada] {motivo}", fila[0]),
    )
    if existe_tabla(cur, "documento_verificacion"):
        cur.execute("UPDATE documento_verificacion SET estado = 'anulado' WHERE ref_tipo = 'matricula' AND ref_id = %s", (fila[0],))
    cur.execute(
        "UPDATE matricula_anulacion_solicitud SET estado = 'aprobada', resuelta_por = %s, resuelta_en = now() "
        "WHERE id_matricula = %s AND estado = 'pendiente' RETURNING id, id_solicitante",
        (usuario.get("id_usuario"), fila[0]),
    )
    return cur.fetchone()


def _avisar_anulacion(cur, fila, usuario: dict, motivo: str, id_solicitante, tipo_correo: str):
    """Avisos internos al funcionario que registró y al solicitante (si no son el actor). Devuelve la tarea de correo."""
    actor = _nombre_actor(usuario)
    alumno = _nombre_alumno(fila)
    titulo = "Matrícula anulada"
    mensaje = (f"La matrícula {fila[3]} de {alumno} ({fila[4]}) fue anulada por {actor}. Motivo: {motivo}. "
               "No se revierten retiros ni promociones que esa matrícula haya provocado en otros registros.")
    destinos = {d for d in (fila[6], id_solicitante) if d and d != usuario.get("id_usuario")}
    for id_u in destinos:
        aviso_service.crear_aviso(cur, id_u, "matricula_anulada", titulo, mensaje, id_matricula=fila[0], enlace=ENLACE_MATRICULAS)
    correos = _correos_de(cur, destinos)
    from services.email_service import enviar_aviso_anulacion_matricula
    return (enviar_aviso_anulacion_matricula, (correos, alumno, fila[9], fila[4], fila[3], motivo, actor, tipo_correo))


def anular_directo(id_matricula: int, motivo: str, usuario: dict, background_tasks=None) -> dict:
    if not roles.puede_anular_matricula(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a o TI pueden anular una matrícula.")
    motivo = validar_motivo(motivo)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        fila = _leer_matricula(cur, id_matricula)
        _validar_colegio(usuario, fila)
        bloquear_estudiante(cur, fila[1])
        fila = _leer_matricula(cur, id_matricula, bloquear=True)
        validar_estado_anulable(fila[5])
        cerrada = _aplicar_anulacion(cur, fila, usuario, motivo)
        tarea = _avisar_anulacion(cur, fila, usuario, motivo, cerrada[1] if cerrada else None, "anulada")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    _despachar([tarea], background_tasks)
    return {"ok": True, "id_matricula": id_matricula, "estado": "Anulada"}


def solicitar(id_matricula: int, motivo: str, usuario: dict, background_tasks=None) -> dict:
    if not roles.puede_solicitar_anulacion(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no solicita anulaciones. Solo Matriculador y Profesor jefe.")
    motivo = validar_motivo(motivo)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        fila = _leer_matricula(cur, id_matricula)
        _validar_colegio(usuario, fila)
        bloquear_estudiante(cur, fila[1])
        fila = _leer_matricula(cur, id_matricula, bloquear=True)
        validar_estado_anulable(fila[5])
        cur.execute("SELECT 1 FROM matricula_anulacion_solicitud WHERE id_matricula = %s AND estado = 'pendiente'", (id_matricula,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Ya existe una solicitud de anulación pendiente para esta matrícula.")
        cur.execute(
            "INSERT INTO matricula_anulacion_solicitud (id_matricula, id_establecimiento, id_solicitante, motivo) "
            "VALUES (%s, %s, %s, %s) RETURNING id",
            (id_matricula, fila[2], usuario.get("id_usuario"), motivo),
        )
        id_solicitud = cur.fetchone()[0]
        alumno = _nombre_alumno(fila)
        solicitante = _nombre_actor(usuario)
        directores = aviso_service.destinatarios_colegio(cur, fila[2], [roles.COLEGIO])
        for d in directores:
            aviso_service.crear_aviso(
                cur, d["id_usuario"], "anulacion_solicitada", "Solicitud de anulación de matrícula",
                f"{solicitante} solicita anular la matrícula {fila[3]} de {alumno} ({fila[4]}). Motivo: {motivo}",
                id_matricula=id_matricula, enlace=ENLACE_MATRICULAS,
            )
        correos = [d["correo"] for d in directores if d.get("correo")]
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    from services.email_service import enviar_aviso_solicitud_anulacion
    _despachar([(enviar_aviso_solicitud_anulacion, (correos, alumno, fila[9], fila[4], fila[3], motivo, solicitante))], background_tasks)
    return {"ok": True, "id_solicitud": id_solicitud, "estado": "pendiente"}


def listar_pendientes(usuario: dict, establecimiento_id=None) -> list:
    if not roles.puede_anular_matricula(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a o TI ven las solicitudes de anulación.")
    if _es_ti(usuario):
        id_est = establecimiento_id
    else:
        id_est = usuario.get("id_establecimiento")
        if not id_est:
            raise HTTPException(status_code=403, detail="Su usuario no tiene un establecimiento asignado.")
        if establecimiento_id is not None and int(establecimiento_id) != int(id_est):
            raise HTTPException(status_code=403, detail="No tiene permisos sobre otro establecimiento.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        sql = ("SELECT s.id, s.id_matricula, s.motivo, s.creado_en, m.curso, m.anio_escolar, e.nombres, e.apellido_paterno, "
               "u.nombre, s.id_establecimiento "
               "FROM matricula_anulacion_solicitud s "
               "INNER JOIN matricula m ON m.id_matricula = s.id_matricula "
               "INNER JOIN estudiante e ON e.id_estudiante = m.id_estudiante "
               "LEFT JOIN usuario u ON u.id_usuario = s.id_solicitante "
               "WHERE s.estado = 'pendiente'")
        params = []
        if id_est is not None:
            sql += " AND s.id_establecimiento = %s"
            params.append(int(id_est))
        sql += " ORDER BY s.creado_en"
        cur.execute(sql, tuple(params))
        return [{
            "id": f[0], "id_matricula": f[1], "motivo": f[2], "creado_en": f[3].isoformat() if f[3] else None,
            "curso": f[4], "anio_escolar": f[5], "estudiante": f"{f[6] or ''} {f[7] or ''}".strip(),
            "solicitante": f[8], "id_establecimiento": f[9],
        } for f in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def _leer_solicitud(cur, id_solicitud: int):
    cur.execute(
        "SELECT id, id_matricula, id_establecimiento, id_solicitante, motivo, estado "
        "FROM matricula_anulacion_solicitud WHERE id = %s FOR UPDATE", (id_solicitud,))
    sol = cur.fetchone()
    if not sol:
        raise HTTPException(status_code=404, detail="Solicitud de anulación no encontrada.")
    return sol


def aprobar(id_solicitud: int, usuario: dict, background_tasks=None) -> dict:
    if not roles.puede_anular_matricula(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a o TI resuelven solicitudes de anulación.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        sol = _leer_solicitud(cur, id_solicitud)
        fila = _leer_matricula(cur, sol[1])
        _validar_colegio(usuario, fila)
        if sol[5] != "pendiente":
            raise HTTPException(status_code=409, detail=f"La solicitud ya fue resuelta ({sol[5]}).")
        bloquear_estudiante(cur, fila[1])
        fila = _leer_matricula(cur, sol[1], bloquear=True)
        validar_estado_anulable(fila[5])
        cerrada = _aplicar_anulacion(cur, fila, usuario, sol[4])
        tarea = _avisar_anulacion(cur, fila, usuario, sol[4], cerrada[1] if cerrada else sol[3], "aprobada")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    _despachar([tarea], background_tasks)
    return {"ok": True, "id_matricula": sol[1], "estado": "Anulada"}


def rechazar(id_solicitud: int, motivo: str, usuario: dict, background_tasks=None) -> dict:
    if not roles.puede_anular_matricula(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a o TI resuelven solicitudes de anulación.")
    motivo = validar_motivo(motivo)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        sol = _leer_solicitud(cur, id_solicitud)
        fila = _leer_matricula(cur, sol[1])
        _validar_colegio(usuario, fila)
        if sol[5] != "pendiente":
            raise HTTPException(status_code=409, detail=f"La solicitud ya fue resuelta ({sol[5]}).")
        cur.execute(
            "UPDATE matricula_anulacion_solicitud SET estado = 'rechazada', resuelta_por = %s, resuelta_en = now(), "
            "motivo_resolucion = %s WHERE id = %s",
            (usuario.get("id_usuario"), motivo, id_solicitud),
        )
        actor = _nombre_actor(usuario)
        alumno = _nombre_alumno(fila)
        mensaje = (f"{actor} rechazó la solicitud de anular la matrícula {fila[3]} de {alumno} ({fila[4]}). "
                   f"Motivo del rechazo: {motivo}. La matrícula sigue vigente.")
        destinos = {d for d in (sol[3], fila[6]) if d and d != usuario.get("id_usuario")}
        for id_u in destinos:
            aviso_service.crear_aviso(cur, id_u, "anulacion_rechazada", "Solicitud de anulación rechazada", mensaje,
                                      id_matricula=fila[0], enlace=ENLACE_MATRICULAS)
        correos = _correos_de(cur, destinos)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    from services.email_service import enviar_aviso_anulacion_matricula
    _despachar([(enviar_aviso_anulacion_matricula, (correos, alumno, fila[9], fila[4], fila[3], motivo, actor, "rechazada"))], background_tasks)
    return {"ok": True, "id_solicitud": id_solicitud, "estado": "rechazada"}
