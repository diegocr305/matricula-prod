"""Recuperacion del PIN con un codigo de un solo uso enviado al correo institucional (steering 02).

Decisiones:
- Codigo numerico de 6 digitos (no enlace): el usuario ya inicio sesion con Google o contrasena y esta en la pantalla
  de PIN; un enlace abriria otra pestana sin esa sesion y se podria reenviar o reutilizar mas facilmente.
- Vigencia 10 minutos, un solo uso, maximo 5 intentos por codigo, maximo 3 envios por hora y 60 s entre envios.
- El codigo nunca se guarda: solo HMAC-SHA256(clave del servidor, correo + codigo).
- Solo se envia al correo de la sesion autenticada (nunca a un correo indicado por el cliente); la respuesta es la misma
  exista o no un PIN, asi no revela si una cuenta existe.
La logica (envios, vencimiento, intentos, un solo uso) esta aqui contra un `repo` para probarla sin base de datos.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from fastapi import HTTPException

CODIGO_DIGITOS = 6
VIGENCIA_MINUTOS = 10
MAX_INTENTOS_CODIGO = 5
MAX_ENVIOS_POR_HORA = 3
PAUSA_ENTRE_ENVIOS_SEGUNDOS = 60
MENSAJE_SOLICITUD = "Si su cuenta puede recuperar el PIN, enviamos un código a su correo institucional."


def generar_codigo() -> str:
    return f"{secrets.randbelow(10 ** CODIGO_DIGITOS):0{CODIGO_DIGITOS}d}"


def hash_codigo(correo: str, codigo: str, clave: str) -> str:
    return hmac.new(clave.encode(), f"{(correo or '').strip().lower()}:{codigo}".encode(), hashlib.sha256).hexdigest()


def enmascarar_correo(correo: str) -> str:
    usuario, _, dominio = (correo or "").partition("@")
    return f"{usuario[:2]}{'*' * max(len(usuario) - 2, 1)}@{dominio}"


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def solicitar_codigo(repo, correo: str, clave: str, enviar: Callable[[str, str, int], tuple], ahora: Optional[datetime] = None,
                     ip: str = "") -> dict:
    """Emite un codigo nuevo (invalida los anteriores) y lo envia. 429 si supera los limites; 503 si no se pudo enviar."""
    ahora = ahora or _ahora()
    envios = sorted(repo.envios_desde(correo, ahora - timedelta(hours=1)))
    if envios and (ahora - envios[-1]).total_seconds() < PAUSA_ENTRE_ENVIOS_SEGUNDOS:
        raise HTTPException(status_code=429, detail="Espere un minuto antes de pedir otro código.")
    if len(envios) >= MAX_ENVIOS_POR_HORA:
        raise HTTPException(status_code=429, detail="Pidió demasiados códigos. Intente de nuevo en una hora o pida a TI reiniciar su PIN.")
    codigo = generar_codigo()
    repo.invalidar_pendientes(correo, ahora)
    id_codigo = repo.crear(correo, hash_codigo(correo, codigo, clave), ahora + timedelta(minutes=VIGENCIA_MINUTOS), ip)
    ok, _detalle = enviar(correo, codigo, VIGENCIA_MINUTOS)
    if not ok:
        repo.invalidar(id_codigo, ahora)
        repo.confirmar()
        raise HTTPException(status_code=503, detail="No pudimos enviar el correo en este momento. Intente más tarde o pida a TI reiniciar su PIN.")
    repo.confirmar()
    return {"ok": True, "mensaje": MENSAJE_SOLICITUD, "correo": enmascarar_correo(correo),
            "vigencia_minutos": VIGENCIA_MINUTOS}


def confirmar_codigo(repo, correo: str, codigo: str, clave: str, aplicar_pin: Callable[[], None],
                     ahora: Optional[datetime] = None) -> None:
    """Verifica el codigo vigente y, si es correcto, lo consume (un solo uso) y aplica el PIN nuevo en la misma transaccion."""
    ahora = ahora or _ahora()
    reg = repo.vigente_para_actualizar(correo)
    if reg is None:
        raise HTTPException(status_code=400, detail="El código no es válido o ya se usó. Pida uno nuevo.")
    if reg["expira_en"] <= ahora:
        repo.invalidar(reg["id"], ahora)
        repo.confirmar()
        raise HTTPException(status_code=400, detail="El código venció. Pida uno nuevo.")
    if reg["intentos"] >= MAX_INTENTOS_CODIGO:
        repo.invalidar(reg["id"], ahora)
        repo.confirmar()
        raise HTTPException(status_code=429, detail="Superó los intentos permitidos. Pida un código nuevo.")
    if not hmac.compare_digest(reg["codigo_hash"], hash_codigo(correo, (codigo or "").strip(), clave)):
        intentos = repo.sumar_intento(reg["id"])
        if intentos >= MAX_INTENTOS_CODIGO:
            repo.invalidar(reg["id"], ahora)
        repo.confirmar()
        restantes = max(MAX_INTENTOS_CODIGO - intentos, 0)
        raise HTTPException(status_code=400, detail=(
            f"Código incorrecto. Le quedan {restantes} intentos." if restantes else "Código incorrecto. Pida un código nuevo."))
    repo.marcar_usado(reg["id"], ahora)
    aplicar_pin()
    repo.confirmar()


class RepoBD:
    """Acceso a matriculas.usuario_pin_recuperacion con un cursor abierto por el llamador."""

    def __init__(self, conn, cur):
        self.conn, self.cur = conn, cur

    def envios_desde(self, correo, desde):
        self.cur.execute("SELECT creado_en FROM matriculas.usuario_pin_recuperacion WHERE correo = %s AND creado_en >= %s",
                         (correo, desde))
        return [f[0] for f in self.cur.fetchall()]

    def invalidar_pendientes(self, correo, ahora):
        self.cur.execute("UPDATE matriculas.usuario_pin_recuperacion SET invalidado_en = %s "
                         "WHERE correo = %s AND usado_en IS NULL AND invalidado_en IS NULL", (ahora, correo))

    def crear(self, correo, codigo_hash, expira_en, ip):
        self.cur.execute("INSERT INTO matriculas.usuario_pin_recuperacion (correo, codigo_hash, expira_en, ip) "
                         "VALUES (%s, %s, %s, %s) RETURNING id", (correo, codigo_hash, expira_en, ip or None))
        return self.cur.fetchone()[0]

    def invalidar(self, id_codigo, ahora):
        self.cur.execute("UPDATE matriculas.usuario_pin_recuperacion SET invalidado_en = %s WHERE id = %s", (ahora, id_codigo))

    def vigente_para_actualizar(self, correo):
        self.cur.execute("SELECT id, codigo_hash, expira_en, intentos FROM matriculas.usuario_pin_recuperacion "
                         "WHERE correo = %s AND usado_en IS NULL AND invalidado_en IS NULL "
                         "ORDER BY creado_en DESC LIMIT 1 FOR UPDATE", (correo,))
        f = self.cur.fetchone()
        return {"id": f[0], "codigo_hash": f[1], "expira_en": f[2], "intentos": f[3]} if f else None

    def sumar_intento(self, id_codigo):
        self.cur.execute("UPDATE matriculas.usuario_pin_recuperacion SET intentos = intentos + 1 WHERE id = %s "
                         "RETURNING intentos", (id_codigo,))
        return self.cur.fetchone()[0]

    def marcar_usado(self, id_codigo, ahora):
        self.cur.execute("UPDATE matriculas.usuario_pin_recuperacion SET usado_en = %s WHERE id = %s", (ahora, id_codigo))

    def confirmar(self):
        self.conn.commit()
