"""Pasa a 'Activa' las matriculas 'Pendiente Firma' cuya firma digital ya llego (estado_firma = 'Firmada').
La Edge Function sync-matricula (no se toca) al firmar solo escribe estado_firma / estado_renovacion / metodo_firma y las
respuestas; no cambia `estado`. La firma manual (papel) ya pasa a 'Activa' por su cuenta (firma_manual_service).
UPDATE condicional e idempotente: una segunda corrida no cambia nada. No toca el correo automatico (que se guia por
estado_renovacion = 'Firmada') ni correlativos.

Conciliacion de firmas parciales: la Edge Function guarda la firma (firma_matricula) y luego actualiza la matricula en
dos operaciones separadas. Si la segunda falla, queda una firma 'firmado' con la matricula sin 'Firmada'. Una vez al dia
el barrido cuenta esos casos y, si hay, lo deja en el log y avisa a TI por la campana (no corrige nada solo)."""
import logging
from datetime import date
from database import get_db_connection
log = logging.getLogger("uvicorn.error")
_FILTRO = ("estado = 'Pendiente Firma' AND lower(COALESCE(estado_firma, '')) = 'firmada' "
           "AND fecha_retiro IS NULL")
SQL_FIRMAS_PARCIALES = """
    SELECT m.id_matricula FROM matriculas.firma_matricula f
      JOIN matriculas.matricula m ON m.id_matricula = f.id_matricula
     WHERE f.estado = 'firmado' AND lower(COALESCE(m.estado_firma, '')) <> 'firmada' AND m.estado <> 'Anulada'
     ORDER BY m.id_matricula"""
TIPO_AVISO_PARCIAL = "firma_parcial_simple"
_ultima_revision = None


def contar_pendientes(cur) -> int:
    cur.execute(f"SELECT COUNT(*) FROM matricula WHERE {_FILTRO}")
    return cur.fetchone()[0]


def activar(cur) -> int:
    """UPDATE condicional. Devuelve cuantas matriculas pasaron a 'Activa'."""
    cur.execute(f"UPDATE matricula SET estado = 'Activa' WHERE {_FILTRO}")
    return cur.rowcount or 0


def firmas_parciales(cur) -> list:
    """id_matricula con firma SIMPLE guardada pero matricula sin 'Firmada' (excluye anuladas)."""
    cur.execute(SQL_FIRMAS_PARCIALES)
    return [r[0] for r in cur.fetchall()]


def _avisar_ti(cur, ids: list) -> None:
    from services import aviso_service
    from services.modulo_academico import existe_tabla
    if not existe_tabla(cur, "aviso_usuario"):
        return
    cur.execute("SELECT id_usuario FROM matriculas.usuario WHERE lower(rol) = 'admin_slep' AND COALESCE(activo, true)")
    muestra = ", ".join(str(i) for i in ids[:10]) + (" ..." if len(ids) > 10 else "")
    for (id_usuario,) in cur.fetchall():
        aviso_service.crear_aviso(cur, id_usuario, TIPO_AVISO_PARCIAL, "Firmas SIMPLE sin reflejar en la matricula",
                                  f"{len(ids)} firma(s) quedaron guardadas sin actualizar la matricula. id_matricula: {muestra}. "
                                  "Revisar con produccion/31_conciliar_firmas.py.")


def revisar_parciales_diario(cur, hoy=None) -> list:
    """Una vez por dia (por proceso): cuenta firmas parciales; si hay, log y aviso a TI. Devuelve los id encontrados."""
    global _ultima_revision
    hoy = hoy or date.today()
    if _ultima_revision == hoy:
        return []
    _ultima_revision = hoy
    ids = firmas_parciales(cur)
    if ids:
        log.warning("[FIRMAS_PARCIALES] %s firma(s) SIMPLE sin reflejar en la matricula: %s", len(ids), ids[:20])
        _avisar_ti(cur, ids)
    return ids


def barrer() -> int:
    """Un barrido con su propia conexion y commit. Nunca lanza (devuelve 0 ante un fallo)."""
    try:
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            n = activar(cur)
            conn.commit()
            try:
                revisar_parciales_diario(cur)
                conn.commit()
            except Exception as e:  # la revision nunca impide la activacion
                conn.rollback()
                log.warning("[FIRMAS_PARCIALES] Revision fallida: %s", e)
            cur.close()
        finally:
            conn.close()
        if n:
            log.info("[ACTIVAR_FIRMADAS] %s matriculas Pendiente Firma + Firmada pasaron a Activa", n)
        return n
    except Exception as e:
        log.warning("[ACTIVAR_FIRMADAS] Barrido fallido: %s", e)
        return 0
