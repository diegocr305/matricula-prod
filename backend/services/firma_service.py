"""Firma docente de la asistencia diaria con OTP (steering 24).

Verificación del código (Mineduc, con respaldo TOTP del RGM solo ante caída de Mineduc) FUERA de la
transacción de guardado; la firma se escribe en la MISMA transacción que la asistencia (registrar_firma).
El código ingresado nunca se guarda, se loguea ni viaja en excepciones. Cada verificación deja una fila en
firma_verificacion_log en una transacción propia que se confirma siempre.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException

import reglas_firma as reglas
import roles
from database import get_db_connection
from services import firma_otp_mineduc, totp
from services.modulo_academico import exigir_tablas, existe_tabla
from services.utils import normalizar_rut, validar_rut

logger = logging.getLogger(__name__)

TABLAS = ("firma_docente_perfil", "firma_asistencia", "firma_verificacion_log")
MIGRACION = "apply_firma_docente_migration.py"
MINEDUC_NO_DISPONIBLE = "MINEDUC_NO_DISPONIBLE"


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- acceso a datos (aislado para tests)
def _perfil(id_usuario: int) -> Optional[dict]:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, *TABLAS)
        cur.execute(
            "SELECT run, totp_secreto_cifrado, totp_confirmado_en, totp_ultimo_contador, "
            "intentos_fallidos, bloqueado_hasta FROM matriculas.firma_docente_perfil WHERE id_usuario = %s",
            (id_usuario,),
        )
        f = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    if not f:
        return None
    return {"run": f[0], "totp_secreto_cifrado": f[1], "totp_confirmado_en": f[2],
            "totp_ultimo_contador": f[3], "intentos_fallidos": f[4] or 0, "bloqueado_hasta": f[5]}


def _escribir(sql: str, params: tuple) -> int:
    """Una sentencia en transacción propia. Devuelve filas afectadas."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, *TABLAS)
        cur.execute(sql, params)
        n = cur.rowcount
        conn.commit()
        return n
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def _guardar_intentos(id_usuario: int, intentos: int, bloqueado_hasta) -> None:
    _escribir(
        "UPDATE matriculas.firma_docente_perfil SET intentos_fallidos = %s, bloqueado_hasta = %s, "
        "actualizado_en = now() WHERE id_usuario = %s",
        (intentos, bloqueado_hasta, id_usuario),
    )


def _sumar_fallo(id_usuario: int, ahora: datetime) -> None:
    """Suma un intento fallido de forma atómica en SQL (sin leer-modificar-escribir)."""
    bloqueo = ahora + timedelta(minutes=reglas.FIRMA_BLOQUEO_MINUTOS)
    _escribir(
        "UPDATE matriculas.firma_docente_perfil SET "
        "intentos_fallidos = CASE WHEN COALESCE(intentos_fallidos, 0) + 1 >= %s THEN 0 ELSE COALESCE(intentos_fallidos, 0) + 1 END, "
        "bloqueado_hasta = CASE WHEN COALESCE(intentos_fallidos, 0) + 1 >= %s THEN %s ELSE bloqueado_hasta END, "
        "actualizado_en = now() WHERE id_usuario = %s",
        (reglas.FIRMA_MAX_INTENTOS, reglas.FIRMA_MAX_INTENTOS, bloqueo, id_usuario),
    )


def _log(id_usuario: Optional[int], rut: Optional[str], via: str, resultado: str,
         http_status: Optional[int] = None, cruda: Optional[str] = None, latencia_ms: Optional[int] = None) -> None:
    """Bitácora de verificación en transacción propia. `cruda` ya viene redactada (sin el código)."""
    _escribir(
        "INSERT INTO matriculas.firma_verificacion_log "
        "(id_usuario, rut, via, resultado, http_status, respuesta_cruda, latencia_ms) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (id_usuario, rut, via, resultado, http_status, cruda, latencia_ms),
    )


def _eventos_mineduc(id_usuario: int, ahora: datetime) -> list:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, *TABLAS)
        cur.execute(
            "SELECT resultado, creado_en FROM matriculas.firma_verificacion_log "
            "WHERE id_usuario = %s AND via = 'mineduc' AND creado_en >= %s - (%s * interval '1 minute')",
            (id_usuario, ahora, reglas.RESPALDO_VENTANA_MINUTOS),
        )
        return [(r[0], r[1]) for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------- perfil, RUN, TOTP
def _id_usuario(usuario: dict) -> int:
    id_usuario = usuario.get("id_usuario")
    if not id_usuario:
        raise HTTPException(status_code=403, detail="Su sesión no tiene un usuario del sistema asociado.")
    return int(id_usuario)


def _run_valido(run: str) -> str:
    """RUN con dígito verificador (no se aceptan IPE: la firma usa el RUN de la persona)."""
    normalizado = normalizar_rut(run)
    if "-" not in normalizado or not validar_rut(normalizado):
        raise HTTPException(status_code=422, detail="El RUN no es válido. Escríbalo con dígito verificador.")
    return normalizado


def enmascarar_run(run: Optional[str]) -> Optional[str]:
    return f"***{run[-5:]}" if run else None


def estado_firma(usuario: dict) -> dict:
    """Estado para la pantalla 'Mi firma'. Responde 200 aun sin la migración."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        aplicada = all(existe_tabla(cur, t) for t in TABLAS)
    finally:
        cur.close()
        conn.close()
    base = {"migracion_aplicada": aplicada, "firma_obligatoria": reglas.firma_obligatoria(),
            "respaldo_configurado": totp.configurado(), "configurado": totp.configurado(),
            "tiene_run": False, "run": None, "totp_enrolado": False, "totp_pendiente": False,
            "bloqueado_hasta": None}
    if not aplicada:
        return base
    p = _perfil(_id_usuario(usuario))
    if not p:
        return base
    base.update({
        "tiene_run": True, "run": enmascarar_run(p["run"]),
        "totp_enrolado": bool(p["totp_secreto_cifrado"] and p["totp_confirmado_en"]),
        "totp_pendiente": bool(p["totp_secreto_cifrado"] and not p["totp_confirmado_en"]),
        "bloqueado_hasta": p["bloqueado_hasta"].isoformat() if reglas.bloqueado(p["bloqueado_hasta"], _ahora()) else None,
    })
    return base


def registrar_run(usuario: dict, run: str) -> dict:
    id_usuario = _id_usuario(usuario)
    normalizado = _run_valido(run)
    if _perfil(id_usuario):
        raise HTTPException(status_code=409, detail="Ya tiene un RUN registrado. Para cambiarlo, solicite a TI.")
    n = _escribir(
        "INSERT INTO matriculas.firma_docente_perfil (id_usuario, run) VALUES (%s, %s) ON CONFLICT (id_usuario) DO NOTHING",
        (id_usuario, normalizado),
    )
    if n != 1:
        raise HTTPException(status_code=409, detail="Ya tiene un RUN registrado. Para cambiarlo, solicite a TI.")
    return {"ok": True, "run": enmascarar_run(normalizado)}


def _exigir_ti(usuario: dict) -> None:
    if not roles.puede_gestionar_usuarios_slep(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo TI puede realizar esta acción.")


def cambiar_run_ti(usuario_ti: dict, id_usuario: int, run: str) -> dict:
    _exigir_ti(usuario_ti)
    normalizado = _run_valido(run)
    n = _escribir(
        "INSERT INTO matriculas.firma_docente_perfil (id_usuario, run) "
        "SELECT u.id_usuario, %s FROM matriculas.usuario u WHERE u.id_usuario = %s "
        "ON CONFLICT (id_usuario) DO UPDATE SET run = EXCLUDED.run, intentos_fallidos = 0, bloqueado_hasta = NULL, "
        "run_registrado_en = now(), actualizado_en = now()",
        (normalizado, id_usuario),
    )
    if not n:
        raise HTTPException(status_code=404, detail="El usuario no existe.")
    return {"ok": True, "run": enmascarar_run(normalizado)}


def enrolar_totp_iniciar(usuario: dict) -> dict:
    """Genera el secreto, lo guarda CIFRADO sin confirmar y lo devuelve UNA vez (con la URI otpauth)."""
    id_usuario = _id_usuario(usuario)
    p = _perfil(id_usuario)
    if not p:
        raise HTTPException(status_code=409, detail="Registre su RUN antes de activar el respaldo.")
    if p["totp_secreto_cifrado"] and p["totp_confirmado_en"]:
        raise HTTPException(status_code=409, detail="Ya tiene el respaldo activo. Revóquelo para crear uno nuevo.")
    secreto = totp.generar_secreto()
    cifrado = totp.cifrar(secreto)  # 503 si falta la clave: antes de escribir nada
    _escribir(
        "UPDATE matriculas.firma_docente_perfil SET totp_secreto_cifrado = %s, totp_confirmado_en = NULL, "
        "totp_ultimo_contador = NULL, actualizado_en = now() WHERE id_usuario = %s",
        (cifrado, id_usuario),
    )
    return {"secreto": secreto, "uri_otpauth": totp.uri_otpauth(secreto, usuario.get("sub") or "")}


def _fallo(id_usuario: int, intentos: int, ahora: datetime) -> tuple:
    nuevos, bloqueo = reglas.siguiente_estado_intentos(intentos, True, ahora)
    _sumar_fallo(id_usuario, ahora)
    return nuevos, bloqueo


def _validar_formato(codigo: str) -> None:
    if not re.fullmatch(r"\d{6}", codigo or ""):
        raise HTTPException(status_code=422, detail="El código debe tener 6 dígitos.")


def _exigir_no_bloqueado(id_usuario: int, p: dict, via: str, ahora: datetime) -> None:
    if reglas.bloqueado(p["bloqueado_hasta"], ahora):
        _log(id_usuario, p["run"], via, "bloqueado")
        raise HTTPException(
            status_code=429,
            detail=f"Firma bloqueada por intentos fallidos. Intente en {reglas.minutos_restantes(p['bloqueado_hasta'], ahora)} minuto(s).",
        )


def enrolar_totp_confirmar(usuario: dict, codigo: str, ahora: Optional[datetime] = None) -> dict:
    ahora = ahora or _ahora()
    id_usuario = _id_usuario(usuario)
    _validar_formato(codigo)
    p = _perfil(id_usuario)
    if not p or not p["totp_secreto_cifrado"]:
        raise HTTPException(status_code=409, detail="Primero inicie la activación del respaldo.")
    if p["totp_confirmado_en"]:
        raise HTTPException(status_code=409, detail="El respaldo ya está activo.")
    _exigir_no_bloqueado(id_usuario, p, "totp_rgm", ahora)
    resultado, contador = totp.estado(totp.descifrar(p["totp_secreto_cifrado"]), codigo, ahora.timestamp(), None,
                                      reglas.TOTP_VENTANA_PASOS)
    if resultado != "ok":
        _fallo(id_usuario, p["intentos_fallidos"], ahora)
        raise HTTPException(status_code=401, detail="El código no coincide. Revise la hora de su celular y reintente.")
    _escribir(
        "UPDATE matriculas.firma_docente_perfil SET totp_confirmado_en = now(), totp_ultimo_contador = %s, "
        "intentos_fallidos = 0, bloqueado_hasta = NULL, actualizado_en = now() WHERE id_usuario = %s",
        (contador, id_usuario),
    )
    return {"ok": True}


def revocar_totp(usuario: dict, id_usuario: Optional[int] = None) -> dict:
    """El propio usuario revoca el suyo; TI puede revocar el de otro (y eso reinicia intentos y bloqueo)."""
    propio = _id_usuario(usuario)
    objetivo = propio if id_usuario is None else int(id_usuario)
    if objetivo != propio:
        _exigir_ti(usuario)
    n = _escribir(
        "UPDATE matriculas.firma_docente_perfil SET totp_secreto_cifrado = NULL, totp_confirmado_en = NULL, "
        "totp_ultimo_contador = NULL, intentos_fallidos = 0, bloqueado_hasta = NULL, actualizado_en = now() "
        "WHERE id_usuario = %s",
        (objetivo,),
    )
    if not n:
        raise HTTPException(status_code=404, detail="El usuario no tiene perfil de firma.")
    return {"ok": True}


# ---------------------------------------------------------------- verificación del código
def _tiene_respaldo(p: dict) -> bool:
    return bool(p["totp_secreto_cifrado"] and p["totp_confirmado_en"])


def verificar_firma(usuario: dict, via: str, codigo: str, ahora: Optional[datetime] = None) -> dict:
    """Verifica el código de firma. Devuelve {'via', 'run'} si es válido; lanza HTTPException si no.
    Errores: 409 sin RUN / sin respaldo habilitado, 422 formato, 429 bloqueado, 401 inválido,
    503 con detail {'codigo': 'MINEDUC_NO_DISPONIBLE', 'respaldo_disponible': bool, 'mensaje': ...}."""
    ahora = ahora or _ahora()
    if via not in reglas.VIAS:
        raise HTTPException(status_code=422, detail="Vía de firma no válida.")
    id_usuario = _id_usuario(usuario)
    _validar_formato(codigo)
    p = _perfil(id_usuario)
    if not p or not p["run"]:
        raise HTTPException(status_code=409, detail="Registre su RUN para firmar.")
    _exigir_no_bloqueado(id_usuario, p, via, ahora)

    if via == "mineduc":
        r = firma_otp_mineduc.verificar(p["run"], codigo, ahora)
        _log(id_usuario, p["run"], "mineduc", r.resultado, r.http_status, r.respuesta_cruda_sin_otp, r.latencia_ms)
        if r.resultado == "valido":
            _guardar_intentos(id_usuario, 0, None)
            return {"via": "mineduc", "run": p["run"]}
        if r.resultado == "error_red":
            raise HTTPException(status_code=503, detail={
                "codigo": MINEDUC_NO_DISPONIBLE, "respaldo_disponible": _tiene_respaldo(p),
                "mensaje": "El verificador de Mineduc no está disponible en este momento."})
        _, bloqueo = _fallo(id_usuario, p["intentos_fallidos"], ahora)
        if bloqueo:
            raise HTTPException(status_code=429, detail=f"Demasiados intentos fallidos. Firma bloqueada {reglas.FIRMA_BLOQUEO_MINUTOS} minutos.")
        if r.resultado == "invalido":
            raise HTTPException(status_code=401, detail="El código no es válido. Revíselo y reintente.")
        raise HTTPException(status_code=422, detail="No se pudo validar el código con Mineduc. Reintente o contacte a TI.")

    # via == 'totp_rgm': solo como respaldo ante caída de Mineduc
    if not _tiene_respaldo(p):
        raise HTTPException(status_code=409, detail="No tiene el respaldo activo.")
    if not reglas.respaldo_habilitado(_eventos_mineduc(id_usuario, ahora), ahora):
        raise HTTPException(status_code=409, detail="Use primero el verificador Mineduc.")
    resultado, contador = totp.estado(totp.descifrar(p["totp_secreto_cifrado"]), codigo, ahora.timestamp(),
                                      p["totp_ultimo_contador"], reglas.TOTP_VENTANA_PASOS)
    if resultado == "ok":
        # Anti-reutilización atómica: solo avanza si el contador es mayor que el guardado.
        n = _escribir(
            "UPDATE matriculas.firma_docente_perfil SET totp_ultimo_contador = %s, intentos_fallidos = 0, "
            "bloqueado_hasta = NULL, actualizado_en = now() WHERE id_usuario = %s "
            "AND (totp_ultimo_contador IS NULL OR totp_ultimo_contador < %s)",
            (contador, id_usuario, contador),
        )
        if n == 1:
            _log(id_usuario, p["run"], "totp_rgm", "valido")
            return {"via": "totp_rgm", "run": p["run"]}
        resultado = "reutilizado"
    _log(id_usuario, p["run"], "totp_rgm", "reutilizado" if resultado == "reutilizado" else "invalido")
    _, bloqueo = _fallo(id_usuario, p["intentos_fallidos"], ahora)
    if bloqueo:
        raise HTTPException(status_code=429, detail=f"Demasiados intentos fallidos. Firma bloqueada {reglas.FIRMA_BLOQUEO_MINUTOS} minutos.")
    raise HTTPException(status_code=401, detail="El código no es válido. Revíselo y reintente.")


# ---------------------------------------------------------------- firma de la asistencia (misma transacción)
def firma_disponible(cur) -> bool:
    """True si la migración de firma está aplicada."""
    return all(existe_tabla(cur, t) for t in TABLAS)


def registrar_firma(cur, curso: dict, fecha, id_bloque: int, lista: list, usuario: dict, via: str, run: str) -> dict:
    """Escribe la firma dentro de la transacción de guardado. La vigente previa pasa a 'reemplazada'."""
    huella = reglas.huella_asistencia(curso["id_curso"], fecha, id_bloque, lista)
    cur.execute(
        "UPDATE matriculas.firma_asistencia SET estado = 'reemplazada', reemplazada_en = now() "
        "WHERE id_curso = %s AND fecha = %s AND id_bloque = %s AND estado = 'vigente' RETURNING id",
        (curso["id_curso"], fecha, id_bloque),
    )
    previas = [r[0] for r in cur.fetchall()]
    cur.execute(
        "INSERT INTO matriculas.firma_asistencia (id_curso, fecha, id_bloque, id_usuario, run_firmante, via, huella, n_alumnos) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (curso["id_curso"], fecha, id_bloque, usuario.get("id_usuario"), run, via, huella, len(lista)),
    )
    nueva = cur.fetchone()[0]
    if previas:
        cur.execute("UPDATE matriculas.firma_asistencia SET reemplazada_por = %s WHERE id = ANY(%s)", (nueva, previas))
    return {"id": nueva, "via": via, "huella": huella, "reemplazo": bool(previas)}


def _firma_a_dict(f) -> dict:
    return {"firmante": f[0], "via": f[1], "firmado_en": f[2].isoformat() if f[2] else None, "huella_corta": (f[3] or "")[:8]}


def firma_vigente(cur, id_curso: int, fecha, id_bloque: int = 0) -> Optional[dict]:
    """Firma vigente del día o None. Sin las tablas devuelve None."""
    if not firma_disponible(cur):
        return None
    cur.execute(
        "SELECT u.nombre, f.via, f.firmado_en, f.huella FROM matriculas.firma_asistencia f "
        "LEFT JOIN matriculas.usuario u ON u.id_usuario = f.id_usuario "
        "WHERE f.id_curso = %s AND f.fecha = %s AND f.id_bloque = %s AND f.estado = 'vigente'",
        (id_curso, fecha, id_bloque),
    )
    f = cur.fetchone()
    return _firma_a_dict(f) if f else None


def firmas_del_rango(cur, id_curso: int, desde, hasta) -> dict:
    """{fecha_iso: {firmante, via, firmado_en, huella_corta}} de las firmas vigentes (día completo)."""
    if not firma_disponible(cur):
        return {}
    cur.execute(
        "SELECT f.fecha, u.nombre, f.via, f.firmado_en, f.huella FROM matriculas.firma_asistencia f "
        "LEFT JOIN matriculas.usuario u ON u.id_usuario = f.id_usuario "
        "WHERE f.id_curso = %s AND f.id_bloque = 0 AND f.estado = 'vigente' AND f.fecha BETWEEN %s AND %s",
        (id_curso, desde, hasta),
    )
    return {r[0].isoformat(): _firma_a_dict(r[1:]) for r in cur.fetchall()}
