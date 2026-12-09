"""Pasa a 'Activa' las matriculas 'Pendiente Firma' cuya firma digital ya llego (estado_firma = 'Firmada').

La Edge Function sync-matricula (no se toca) al firmar solo escribe estado_firma / estado_renovacion / metodo_firma y las
respuestas; no cambia `estado`. La firma manual (papel) ya pasa a 'Activa' por su cuenta (firma_manual_service).
UPDATE condicional e idempotente: una segunda corrida no cambia nada. No toca el correo automatico (que se guia por
estado_renovacion = 'Firmada') ni correlativos."""
import logging

from database import get_db_connection

log = logging.getLogger("uvicorn.error")

_FILTRO = ("estado = 'Pendiente Firma' AND lower(COALESCE(estado_firma, '')) = 'firmada' "
           "AND fecha_retiro IS NULL")


def contar_pendientes(cur) -> int:
    cur.execute(f"SELECT COUNT(*) FROM matricula WHERE {_FILTRO}")
    return cur.fetchone()[0]


def activar(cur) -> int:
    """UPDATE condicional. Devuelve cuantas matriculas pasaron a 'Activa'."""
    cur.execute(f"UPDATE matricula SET estado = 'Activa' WHERE {_FILTRO}")
    return cur.rowcount or 0


def barrer() -> int:
    """Un barrido con su propia conexion y commit. Nunca lanza (devuelve 0 ante un fallo)."""
    try:
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            n = activar(cur)
            conn.commit()
            cur.close()
        finally:
            conn.close()
        if n:
            log.info("[ACTIVAR_FIRMADAS] %s matriculas Pendiente Firma + Firmada pasaron a Activa", n)
        return n
    except Exception as e:
        log.warning("[ACTIVAR_FIRMADAS] Barrido fallido: %s", e)
        return 0
