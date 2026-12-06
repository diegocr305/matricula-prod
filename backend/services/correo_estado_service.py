"""Correo institucional automatico al apoderado por cambio de estado de la matricula (steering 26).

1) Matricula Firmada: la firma ocurre en SIMPLE y la Edge Function `sync-matricula` (Supabase) escribe
   estado_renovacion='Firmada'. La funcion NO se toca ni se le expone el x-simple-token; este modulo hace un
   barrido liviano periodico (ver main.lifespan) sobre las Firmadas sin correo y envia el certificado PDF
   con codigo RGM- y QR. El reclamo es atomico (UPDATE ... SKIP LOCKED): dos barridos nunca envian dos veces.
2) Invitacion a firmar: al pasar a 'Pendiente firma' se invita al apoderado titular (y suplente) a firmar en
   SIMPLE con Clave Unica. Una sola vez por matricula (marca invitacion_firma_enviada_en) y reenvio manual.
Nada de aqui lanza hacia el llamador: un fallo de correo o de BD no afecta la matricula.
"""
import logging
from config import (
    CORREO_ESTADO_AUTOMATICO, CORREO_INVITACION_FIRMA, CORREO_ESTADO_LOTE, EMAIL_REMITENTE, PASSWORD_APP,
    SIMPLE_URL_FIRMA,
)
import reglas_correo_estado as reglas
from database import get_db_connection

log = logging.getLogger("uvicorn.error")
_COLUMNAS_OK = set()  # cache solo positivo (una migracion aplicada despues se detecta sin reiniciar)


def _columna_existe(cur, columna: str) -> bool:
    if columna in _COLUMNAS_OK:
        return True
    cur.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = 'matriculas' "
        "AND table_name = 'matricula' AND column_name = %s", (columna,))
    if cur.fetchone():
        _COLUMNAS_OK.add(columna)
        return True
    return False


def _smtp_configurado() -> bool:
    return bool(EMAIL_REMITENTE and PASSWORD_APP)


# ------------------------------------------------------------------ matricula Firmada

def marcar_no_notificables(cur) -> int:
    """Deja marcadas (intentos al tope y motivo en correo_estado_error) las Firmadas sin envio cuyo alumno esta
    retirado o trasladado, o cuya matricula esta anulada, para que no se reintenten en cada barrido. No toca
    correo_estado_enviado_en (nunca se envio). Idempotente: solo escribe si el motivo aun no esta."""
    cur.execute("""
        UPDATE matricula
           SET correo_estado_intentos = GREATEST(COALESCE(correo_estado_intentos, 0), %s),
               correo_estado_error = %s
         WHERE estado_renovacion = 'Firmada'
           AND correo_estado_enviado_en IS NULL
           AND (estado IN ('Anulada', 'Retirado', 'Trasladado') OR fecha_retiro IS NOT NULL)
           AND correo_estado_error IS DISTINCT FROM %s""",
        (reglas.TOPE_INTENTOS, reglas.MOTIVO_NO_NOTIFICABLE, reglas.MOTIVO_NO_NOTIFICABLE))
    return cur.rowcount or 0
def reclamar_pendientes(cur, lote: int) -> list:
    """Reclamo atomico: marca y devuelve los id de matriculas Firmadas sin correo (con correo del titular)."""
    cur.execute("""
        UPDATE matricula m
           SET correo_estado_enviado_en = now(),
               correo_estado_intentos = COALESCE(m.correo_estado_intentos, 0) + 1
         WHERE m.id_matricula IN (
            SELECT m2.id_matricula
              FROM matricula m2
              JOIN estudiante e ON e.id_estudiante = m2.id_estudiante
              JOIN apoderado a ON a.id_apoderado = e.id_apoderado_principal
             WHERE m2.estado_renovacion = 'Firmada'
               AND m2.estado NOT IN ('Anulada', 'Retirado', 'Trasladado')
               AND m2.fecha_retiro IS NULL
               AND m2.correo_estado_enviado_en IS NULL
               AND COALESCE(m2.correo_estado_intentos, 0) < %s
               AND COALESCE(btrim(a.correo_electronico), '') <> ''
             ORDER BY m2.id_matricula
             LIMIT %s
             FOR UPDATE OF m2 SKIP LOCKED)
        RETURNING m.id_matricula""", (reglas.TOPE_INTENTOS, int(lote)))
    return [f[0] for f in cur.fetchall()]


def reclamar_una(cur, id_matricula: int) -> bool:
    """Reclama una matricula concreta (confirmacion Manual). False si ya estaba notificada o esta anulada."""
    cur.execute("""
        UPDATE matricula SET correo_estado_enviado_en = now(),
               correo_estado_intentos = COALESCE(correo_estado_intentos, 0) + 1
         WHERE id_matricula = %s AND correo_estado_enviado_en IS NULL
           AND estado NOT IN ('Anulada', 'Retirado', 'Trasladado') AND fecha_retiro IS NULL
        RETURNING id_matricula""", (id_matricula,))
    return cur.fetchone() is not None


def _liberar(id_matricula: int, error: str) -> None:
    """Un fallo reintentable devuelve la matricula a la cola (hasta el tope de intentos)."""
    try:
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE matricula SET correo_estado_enviado_en = NULL, correo_estado_error = %s "
                        "WHERE id_matricula = %s", ((error or "")[:300], id_matricula))
            conn.commit()
            cur.close()
        finally:
            conn.close()
    except Exception as e:
        log.warning("[CORREO_ESTADO] No se pudo liberar la matricula %s: %s", id_matricula, e)


def _datos_envio(id_matricula: int):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT a.correo_electronico, e.nombres, e.apellido_paterno, e.apellido_materno,
                   est.nombre, m.curso, m.anio_escolar
              FROM matricula m
              JOIN estudiante e ON e.id_estudiante = m.id_estudiante
              JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento
              LEFT JOIN apoderado a ON a.id_apoderado = e.id_apoderado_principal
             WHERE m.id_matricula = %s""", (id_matricula,))
        fila = cur.fetchone()
        cur.close()
        return fila
    finally:
        conn.close()


def enviar_para(id_matricula: int, registrada: bool = False):
    """Envia el correo con el certificado PDF (codigo RGM- y QR) de una matricula ya reclamada.
    Si falla, libera el reclamo. Devuelve (ok, mensaje); nunca lanza."""
    try:
        from services import matricula_service
        from services.email_service import enviar_correo_matricula_firmada
        fila = _datos_envio(id_matricula)
        correo = (fila[0] or "").strip() if fila else ""
        if not reglas.correo_valido(correo):
            _liberar(id_matricula, "El apoderado titular no tiene un correo valido.")
            return False, "Sin correo valido del apoderado titular."
        nombre = " ".join(p for p in (fila[1], fila[2], fila[3]) if p)
        pdf_buffer, _rut, codigo = matricula_service.generar_pdf_certificado_con_codigo_db(id_matricula, "MATRICULA", None)
        ok, msg = enviar_correo_matricula_firmada(
            correo, nombre, fila[4], fila[5], fila[6], pdf_buffer.getvalue(), codigo, id_matricula, registrada=registrada)
        if not ok:
            _liberar(id_matricula, msg)
        return ok, msg
    except Exception as e:
        _liberar(id_matricula, str(e))
        log.warning("[CORREO_ESTADO] Fallo el correo de la matricula %s: %s", id_matricula, e)
        return False, str(e)


def barrer() -> int:
    """Un barrido: reclama hasta CORREO_ESTADO_LOTE matriculas Firmadas y les envia el correo.
    Sin efecto si el interruptor esta apagado, falta SMTP o no existen las columnas. Nunca lanza."""
    if not CORREO_ESTADO_AUTOMATICO or not _smtp_configurado():
        return 0
    try:
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            if not (_columna_existe(cur, "correo_estado_enviado_en") and _columna_existe(cur, "correo_estado_intentos")):
                cur.close()
                return 0
            if _columna_existe(cur, "correo_estado_error"):
                marcar_no_notificables(cur)
            ids = reclamar_pendientes(cur, CORREO_ESTADO_LOTE)
            conn.commit()
            cur.close()
        finally:
            conn.close()
    except Exception as e:
        log.warning("[CORREO_ESTADO] Barrido fallido: %s", e)
        return 0
    enviados = 0
    for id_m in ids:
        ok, _ = enviar_para(id_m)
        enviados += 1 if ok else 0
    return enviados


def enviar_registrada_bg(id_matricula: int):
    """Confirmacion de matricula Manual (papel) ya Activa: correo con certificado, una sola vez.
    Si no se puede (columnas o PDF), cae al correo simple de confirmacion. Nunca lanza."""
    from services import matricula_service
    try:
        if not CORREO_ESTADO_AUTOMATICO or not _smtp_configurado():
            return matricula_service.enviar_confirmacion_matricula_bg(id_matricula)
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            if not _columna_existe(cur, "correo_estado_enviado_en"):
                cur.close()
                return matricula_service.enviar_confirmacion_matricula_bg(id_matricula)
            reclamada = reclamar_una(cur, id_matricula)
            conn.commit()
            cur.close()
        finally:
            conn.close()
        if not reclamada:
            return False, "La matricula ya fue notificada."
        ok, msg = enviar_para(id_matricula, registrada=True)
        if not ok:
            return matricula_service.enviar_confirmacion_matricula_bg(id_matricula)
        return ok, msg
    except Exception as e:
        log.warning("[CORREO_ESTADO] Confirmacion fallida para %s: %s", id_matricula, e)
        return False, str(e)


# ------------------------------------------------------------------ invitacion a firmar

def preparar_invitacion(cur, id_matricula: int) -> dict:
    """Dentro de la transaccion del llamador: a quien se invitaria. No envia ni escribe.
    estado: programada | desactivada | sin_correo | no_disponible. Nunca lanza (usa SAVEPOINT)."""
    try:
        cur.execute("SAVEPOINT inv_firma")
        if not _columna_existe(cur, "invitacion_firma_enviada_en"):
            cur.execute("RELEASE SAVEPOINT inv_firma")
            return {"estado": "no_disponible", "destinos": []}
        cur.execute("""
            SELECT a.correo_electronico, s.correo_electronico, m.invitacion_firma_enviada_en
              FROM matricula m
              JOIN estudiante e ON e.id_estudiante = m.id_estudiante
              LEFT JOIN apoderado a ON a.id_apoderado = e.id_apoderado_principal
              LEFT JOIN apoderado s ON s.id_apoderado = e.id_apoderado_suplente
             WHERE m.id_matricula = %s""", (id_matricula,))
        fila = cur.fetchone()
        cur.execute("RELEASE SAVEPOINT inv_firma")
    except Exception as e:
        try:
            cur.execute("ROLLBACK TO SAVEPOINT inv_firma")
        except Exception:
            pass
        log.warning("[CORREO_ESTADO] No se pudo preparar la invitacion de %s: %s", id_matricula, e)
        return {"estado": "no_disponible", "destinos": []}
    if not fila:
        return {"estado": "no_disponible", "destinos": []}
    destinos = reglas.destinos_validos(fila[0], fila[1])
    if not destinos:
        return {"estado": "sin_correo", "destinos": []}
    if fila[2] is not None:
        return {"estado": "ya_enviada", "destinos": destinos}
    if not CORREO_INVITACION_FIRMA or not _smtp_configurado():
        return {"estado": "desactivada", "destinos": destinos}
    return {"estado": "programada", "destinos": destinos}


def _reclamar_invitacion(id_matricula: int, destinos: list) -> bool:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE matricula SET invitacion_firma_enviada_en = now(), invitacion_firma_destino = %s
             WHERE id_matricula = %s AND invitacion_firma_enviada_en IS NULL AND estado <> 'Anulada'
            RETURNING id_matricula""", (", ".join(destinos)[:500], id_matricula))
        ok = cur.fetchone() is not None
        conn.commit()
        cur.close()
        return ok
    finally:
        conn.close()


def _liberar_invitacion(id_matricula: int) -> None:
    try:
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE matricula SET invitacion_firma_enviada_en = NULL, invitacion_firma_destino = NULL "
                        "WHERE id_matricula = %s", (id_matricula,))
            conn.commit()
            cur.close()
        finally:
            conn.close()
    except Exception as e:
        log.warning("[CORREO_ESTADO] No se pudo liberar la invitacion %s: %s", id_matricula, e)


def _datos_invitacion(id_matricula: int):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT e.nombres, e.apellido_paterno, e.apellido_materno, e.run_ipe, est.nombre, m.curso,
                   m.anio_escolar, m.estado, m.estado_renovacion, m.metodo_firma
              FROM matricula m
              JOIN estudiante e ON e.id_estudiante = m.id_estudiante
              JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento
             WHERE m.id_matricula = %s""", (id_matricula,))
        fila = cur.fetchone()
        cur.close()
        return fila
    finally:
        conn.close()


def enviar_invitacion_bg(id_matricula: int, destinos: list = None, manual: bool = False):
    """Envia la invitacion a firmar. Automatica: reclama la marca (una sola vez). Manual (reenvio): no reclama,
    y actualiza la marca al enviar. `destinos` permite otro correo. Devuelve (ok, mensaje); nunca lanza."""
    try:
        from services.email_service import enviar_invitacion_firma
        fila = _datos_invitacion(id_matricula)
        if not fila:
            return False, "Matricula no encontrada."
        if not reglas.puede_invitar(fila[8], fila[7], fila[9]):
            return False, "La matricula no esta pendiente de firma."
        if not destinos:
            return False, "Sin correo de destino."
        if not manual and not _reclamar_invitacion(id_matricula, destinos):
            return False, "La invitacion ya fue enviada."
        nombre = " ".join(p for p in (fila[0], fila[1], fila[2]) if p)
        ok, msg = enviar_invitacion_firma(destinos, nombre, str(fila[3] or "").strip(), fila[4], fila[5], fila[6], SIMPLE_URL_FIRMA)
        if ok and manual:
            _reclamar_marca_manual(id_matricula, destinos)
        if not ok and not manual:
            _liberar_invitacion(id_matricula)
        return ok, msg
    except Exception as e:
        if not manual:
            _liberar_invitacion(id_matricula)
        log.warning("[CORREO_ESTADO] Fallo la invitacion de %s: %s", id_matricula, e)
        return False, str(e)


def _reclamar_marca_manual(id_matricula: int, destinos: list) -> None:
    try:
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE matricula SET invitacion_firma_enviada_en = now(), invitacion_firma_destino = %s "
                        "WHERE id_matricula = %s", (", ".join(destinos)[:500], id_matricula))
            conn.commit()
            cur.close()
        finally:
            conn.close()
    except Exception as e:
        log.warning("[CORREO_ESTADO] No se pudo marcar el reenvio de %s: %s", id_matricula, e)


def destinos_para_reenvio(id_matricula: int, correo_alternativo: str = None) -> list:
    """Destinos del reenvio manual: el correo indicado, o el titular y el suplente."""
    if correo_alternativo:
        return reglas.destinos_validos(correo_alternativo)
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT a.correo_electronico, s.correo_electronico
              FROM matricula m
              JOIN estudiante e ON e.id_estudiante = m.id_estudiante
              LEFT JOIN apoderado a ON a.id_apoderado = e.id_apoderado_principal
              LEFT JOIN apoderado s ON s.id_apoderado = e.id_apoderado_suplente
             WHERE m.id_matricula = %s""", (id_matricula,))
        fila = cur.fetchone()
        cur.close()
        return reglas.destinos_validos(*(fila or ()))
    finally:
        conn.close()
