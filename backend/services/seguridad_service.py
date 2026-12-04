"""Aviso de protección de datos + PIN de 6 dígitos (segundo factor y verificador de identidad).

Flujo: login (Google o contraseña) -> token con mfa=False -> /seguridad/estado ->
  1) aceptar el aviso vigente (queda registro con versión, fecha, IP y navegador),
  2) crear el PIN si no tiene, o verificarlo,
  -> token con mfa=True (el único que aceptan los demás endpoints).
El PIN se guarda con hash bcrypt. Tras PIN_MAX_INTENTOS fallidos queda bloqueado
PIN_BLOQUEO_MINUTOS; el usuario puede recuperarlo con un codigo enviado a su correo institucional
(services/pin_recuperacion.py) o pedir a TI (admin_slep) que lo reinicie. Cambiar el PIN exige el PIN actual.
Sirve también como verificador de identidad de la firma docente (V2, regla EDE fn3C5).
"""
import os
import re
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

import roles
from contexto_auditoria import contexto
from database import get_db_connection
import bcrypt

from config import SECRET_KEY
from security import crear_token_acceso
from services import email_service, pin_recuperacion
from services.modulo_academico import existe_tabla

AVISO_VERSION = "2026-12-v2"


def pin_ingreso_obligatorio() -> bool:
    """PIN_INGRESO_OBLIGATORIO (defecto true). Con false el ingreso solo exige el aviso de protección de datos:
    la identidad ya la acredita Google (cuenta institucional) y la firma de documentos usa la OTP del Mineduc.
    El PIN creado sigue guardado y se puede volver a exigir cambiando la variable (decisión del dueño, dic 2026)."""
    return (os.getenv("PIN_INGRESO_OBLIGATORIO", "true").strip().lower() not in ("false", "0", "no"))


PIN_MAX_INTENTOS = 5
PIN_BLOQUEO_MINUTOS = 15
_TRIVIALES = {"123456", "654321", "012345", "543210", "123123", "112233", "121212"}


def _hash_pin(pin: str) -> str:
    # bcrypt directo: passlib 1.7 es incompatible con bcrypt >= 4.1 (falla al detectar backend).
    return bcrypt.hashpw(pin.encode(), bcrypt.gensalt()).decode()


def _pin_ok(pin: str, pin_hash: str) -> bool:
    try:
        return bcrypt.checkpw((pin or "").encode(), pin_hash.encode())
    except ValueError:
        return False


def validar_formato_pin(pin: str) -> str | None:
    """Devuelve el motivo de rechazo, o None si el PIN es aceptable."""
    if not re.fullmatch(r"\d{6}", pin or ""):
        return "El PIN debe tener exactamente 6 dígitos."
    if len(set(pin)) == 1 or pin in _TRIVIALES:
        return "El PIN es demasiado fácil de adivinar. Elija otro."
    return None


def _correo(usuario: dict) -> str:
    return (usuario.get("sub") or "").strip().lower()


def _registrar_ingreso(cur, correo: str) -> None:
    """Registra el último ingreso en todas las vías que entregan el token completo (verificar PIN, crear PIN,
    recuperar PIN, ingreso sin PIN). Antes solo se registraba al verificar el PIN, por lo que con el PIN
    desactivado o al crearlo por primera vez la columna quedaba vacía («Nunca» en Usuarios y perfiles)."""
    cur.execute("""INSERT INTO matriculas.usuario_seguridad (correo, ultimo_ingreso) VALUES (%s, now())
                   ON CONFLICT (correo) DO UPDATE SET ultimo_ingreso = now()""", (correo,))


def _token_completo(usuario: dict) -> str:
    datos = {k: v for k, v in usuario.items() if k not in ("exp", "mfa")}
    datos["mfa"] = True
    return crear_token_acceso(datos)


def estado(usuario: dict) -> dict:
    correo = _correo(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM matriculas.aviso_aceptacion WHERE correo = %s AND version = %s LIMIT 1",
                    (correo, AVISO_VERSION))
        aceptado = cur.fetchone() is not None
        cur.execute("SELECT pin_hash IS NOT NULL, bloqueado_hasta FROM matriculas.usuario_seguridad WHERE correo = %s",
                    (correo,))
        fila = cur.fetchone()
        bloqueado = fila[1] if fila and fila[1] and fila[1] > datetime.now(timezone.utc) else None
        return {"aviso_version": AVISO_VERSION, "aviso_aceptado": aceptado,
                "tiene_pin": bool(fila and fila[0]), "bloqueado_hasta": bloqueado.isoformat() if bloqueado else None,
                "pin_requerido": pin_ingreso_obligatorio()}
    finally:
        cur.close()
        conn.close()


def aceptar_aviso(usuario: dict, version: str, user_agent: str) -> dict:
    if version != AVISO_VERSION:
        raise HTTPException(status_code=409, detail="El aviso cambió. Recargue la página y léalo de nuevo.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""INSERT INTO matriculas.aviso_aceptacion (correo, id_usuario, version, ip, user_agent)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (_correo(usuario), usuario.get("id_usuario"), version,
                     contexto.get().get("ip") or None, (user_agent or "")[:300]))
        if not pin_ingreso_obligatorio():
            _registrar_ingreso(cur, _correo(usuario))
            conn.commit()
            return {"ok": True, "access_token": _token_completo(usuario), "token_type": "bearer"}
        conn.commit()
        return {"ok": True}
    finally:
        cur.close()
        conn.close()


def continuar_sin_pin(usuario: dict) -> dict:
    """Con PIN_INGRESO_OBLIGATORIO=false: entrega el token completo si el aviso vigente ya fue aceptado."""
    if pin_ingreso_obligatorio():
        raise HTTPException(status_code=403, detail="El ingreso exige PIN.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_aviso(cur, _correo(usuario))
        _registrar_ingreso(cur, _correo(usuario))
        conn.commit()
        return {"access_token": _token_completo(usuario), "token_type": "bearer"}
    finally:
        cur.close()
        conn.close()


def _exigir_aviso(cur, correo):
    cur.execute("SELECT 1 FROM matriculas.aviso_aceptacion WHERE correo = %s AND version = %s LIMIT 1",
                (correo, AVISO_VERSION))
    if cur.fetchone() is None:
        raise HTTPException(status_code=403, detail="Debe aceptar el aviso de protección de datos.")


def crear_pin(usuario: dict, pin: str, confirmacion: str) -> dict:
    if pin != confirmacion:
        raise HTTPException(status_code=422, detail="Los PIN no coinciden.")
    motivo = validar_formato_pin(pin)
    if motivo:
        raise HTTPException(status_code=422, detail=motivo)
    correo = _correo(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_aviso(cur, correo)
        cur.execute("""INSERT INTO matriculas.usuario_seguridad (correo, pin_hash, pin_creado_en, intentos_fallidos)
                       VALUES (%s, %s, now(), 0)
                       ON CONFLICT (correo) DO UPDATE SET pin_hash = EXCLUDED.pin_hash, pin_creado_en = now(),
                           intentos_fallidos = 0, bloqueado_hasta = NULL, actualizado_en = now()
                       WHERE matriculas.usuario_seguridad.pin_hash IS NULL
                       RETURNING correo""", (correo, _hash_pin(pin)))
        if cur.fetchone() is None:
            raise HTTPException(status_code=409, detail="Ya tiene un PIN. Ingréselo o pida a TI reiniciarlo.")
        _registrar_ingreso(cur, correo)
        conn.commit()
        return {"access_token": _token_completo(usuario), "token_type": "bearer"}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def _comprobar_pin(cur, conn, correo: str, pin: str, ingreso: bool) -> None:
    """Compara el PIN con el guardado contando intentos y bloqueo (comun al ingreso y al cambio de PIN).
    Si es correcto reinicia los intentos (y registra el ultimo ingreso cuando `ingreso`); si no, lanza 401/423."""
    cur.execute("SELECT pin_hash, intentos_fallidos, bloqueado_hasta FROM matriculas.usuario_seguridad "
                "WHERE correo = %s FOR UPDATE", (correo,))
    fila = cur.fetchone()
    if not fila or not fila[0]:
        raise HTTPException(status_code=404, detail="Aún no tiene PIN. Debe crearlo.")
    pin_hash, intentos, bloqueado = fila
    ahora = datetime.now(timezone.utc)
    if bloqueado and bloqueado > ahora:
        raise HTTPException(status_code=423, detail=f"PIN bloqueado por intentos fallidos hasta las "
                                                    f"{bloqueado.astimezone().strftime('%H:%M')}. Si lo olvidó, use «¿Olvidó su PIN?» o pida a TI reiniciarlo.")
    if _pin_ok(pin, pin_hash):
        cur.execute("UPDATE matriculas.usuario_seguridad SET intentos_fallidos = 0, bloqueado_hasta = NULL"
                    + (", ultimo_ingreso = now()" if ingreso else "") + " WHERE correo = %s", (correo,))
        conn.commit()
        return
    intentos = (intentos or 0) + 1
    hasta = ahora + timedelta(minutes=PIN_BLOQUEO_MINUTOS) if intentos >= PIN_MAX_INTENTOS else None
    cur.execute("UPDATE matriculas.usuario_seguridad SET intentos_fallidos = %s, bloqueado_hasta = %s "
                "WHERE correo = %s", (0 if hasta else intentos, hasta, correo))
    conn.commit()
    restantes = PIN_MAX_INTENTOS - intentos
    raise HTTPException(status_code=422 if not hasta else 423,
                        detail=("PIN incorrecto. " + (f"Le quedan {restantes} intentos." if not hasta
                                else f"PIN bloqueado por {PIN_BLOQUEO_MINUTOS} minutos.")))
def verificar_pin(usuario: dict, pin: str) -> dict:
    correo = _correo(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_aviso(cur, correo)
        _comprobar_pin(cur, conn, correo, pin, ingreso=True)
        return {"access_token": _token_completo(usuario), "token_type": "bearer"}
    except HTTPException:
        raise
    finally:
        cur.close()
        conn.close()
def _validar_pin_nuevo(pin: str, confirmacion: str) -> None:
    if pin != confirmacion:
        raise HTTPException(status_code=422, detail="Los PIN no coinciden.")
    motivo = validar_formato_pin(pin)
    if motivo:
        raise HTTPException(status_code=422, detail=motivo)
def cambiar_pin(usuario: dict, pin_actual: str, pin_nuevo: str, confirmacion: str) -> dict:
    """Cambio voluntario: exige el PIN actual (con el mismo conteo de intentos y bloqueo del ingreso)."""
    _validar_pin_nuevo(pin_nuevo, confirmacion)
    if pin_nuevo == pin_actual:
        raise HTTPException(status_code=422, detail="El PIN nuevo debe ser distinto del actual.")
    correo = _correo(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_aviso(cur, correo)
        _comprobar_pin(cur, conn, correo, pin_actual, ingreso=False)
        cur.execute("UPDATE matriculas.usuario_seguridad SET pin_hash = %s, pin_creado_en = now(), intentos_fallidos = 0, "
                    "bloqueado_hasta = NULL, actualizado_en = now() WHERE correo = %s", (_hash_pin(pin_nuevo), correo))
        conn.commit()
        return {"ok": True, "mensaje": "PIN actualizado."}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
def _exigir_tabla_recuperacion(cur) -> None:
    if not existe_tabla(cur, "usuario_pin_recuperacion"):
        raise HTTPException(status_code=503, detail="Recuperación de PIN no disponible: falta aplicar la migración "
                                                    "apply_pin_recuperacion_migration.py. Pida a TI reiniciar su PIN.")
def solicitar_recuperacion(usuario: dict) -> dict:
    """Envia un codigo de un solo uso al correo de la sesion (nunca a un correo indicado por el cliente)."""
    correo = _correo(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_aviso(cur, correo)
        _exigir_tabla_recuperacion(cur)
        return pin_recuperacion.solicitar_codigo(
            pin_recuperacion.RepoBD(conn, cur), correo, SECRET_KEY, email_service.enviar_correo_codigo_pin,
            ip=contexto.get().get("ip") or "")
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
def confirmar_recuperacion(usuario: dict, codigo: str, pin: str, confirmacion: str) -> dict:
    """Valida el codigo y fija el PIN nuevo (levanta el bloqueo). Devuelve el token completo, igual que verificar_pin."""
    _validar_pin_nuevo(pin, confirmacion)
    if not re.fullmatch(r"\d{6}", (codigo or "").strip()):
        raise HTTPException(status_code=422, detail="El código tiene 6 dígitos.")
    correo = _correo(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_aviso(cur, correo)
        _exigir_tabla_recuperacion(cur)

        def aplicar():
            cur.execute("""INSERT INTO matriculas.usuario_seguridad (correo, pin_hash, pin_creado_en, intentos_fallidos)
                           VALUES (%s, %s, now(), 0)
                           ON CONFLICT (correo) DO UPDATE SET pin_hash = EXCLUDED.pin_hash, pin_creado_en = now(),
                               intentos_fallidos = 0, bloqueado_hasta = NULL, actualizado_en = now()""",
                        (correo, _hash_pin(pin)))
            _registrar_ingreso(cur, correo)
        pin_recuperacion.confirmar_codigo(pin_recuperacion.RepoBD(conn, cur), correo, codigo.strip(), SECRET_KEY, aplicar)
        return {"access_token": _token_completo(usuario), "token_type": "bearer"}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
def reiniciar_pin(usuario_admin: dict, correo_objetivo: str) -> dict:
    if not roles.es_slep(usuario_admin.get("rol")) or not roles.puede_escribir(usuario_admin.get("rol")):
        raise HTTPException(status_code=403, detail="Solo TI (administrador SLEP) puede reiniciar un PIN.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE matriculas.usuario_seguridad SET pin_hash = NULL, intentos_fallidos = 0, "
                    "bloqueado_hasta = NULL, actualizado_en = now() WHERE correo = %s RETURNING correo",
                    ((correo_objetivo or "").strip().lower(),))
        ok = cur.fetchone() is not None
        conn.commit()
        if not ok:
            raise HTTPException(status_code=404, detail="Ese usuario no tiene PIN registrado.")
        return {"ok": True, "mensaje": "PIN reiniciado: el usuario creará uno nuevo en su próximo ingreso."}
    finally:
        cur.close()
        conn.close()
