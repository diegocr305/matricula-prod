"""TOTP RFC 6238 (HMAC-SHA1, 6 dígitos, paso 30 s) y cifrado Fernet del secreto (steering 24).

El código ingresado y el secreto en claro nunca se guardan ni se loguean. El secreto en claro solo se
devuelve una vez, al iniciar el enrolamiento.
"""
import base64
import hashlib
import hmac
import os
import secrets
import struct
from typing import Optional
from urllib.parse import quote

from fastapi import HTTPException

PASO_SEGUNDOS = 30
DIGITOS = 6
EMISOR = "RGM SLEP Valparaiso"


class FirmaNoConfigurada(HTTPException):
    def __init__(self):
        super().__init__(status_code=503, detail="Firma docente no configurada (falta FIRMA_CLAVE_CIFRADO).")


def generar_secreto() -> str:
    """Secreto base32 de 20 bytes (160 bits)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def _clave(secreto_b32: str) -> bytes:
    s = secreto_b32.strip().replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def codigo(secreto_b32: str, contador: int) -> str:
    mac = hmac.new(_clave(secreto_b32), struct.pack(">Q", contador), hashlib.sha1).digest()
    desplazamiento = mac[-1] & 0x0F
    numero = struct.unpack(">I", mac[desplazamiento:desplazamiento + 4])[0] & 0x7FFFFFFF
    return str(numero % (10 ** DIGITOS)).zfill(DIGITOS)


def contador_en(ahora_ts: float) -> int:
    return int(ahora_ts) // PASO_SEGUNDOS


def estado(secreto_b32: str, codigo_ingresado: str, ahora_ts: float,
           ultimo_contador: Optional[int] = None, ventana: int = 1) -> tuple:
    """('ok', contador) | ('reutilizado', contador) | ('invalido', None).
    Acepta los contadores actual-ventana..actual+ventana; solo es 'ok' si el contador es mayor que el
    último aceptado (anti-reutilización)."""
    codigo_ingresado = str(codigo_ingresado or "")
    actual = contador_en(ahora_ts)
    coincidencias = []
    for c in range(actual - ventana, actual + ventana + 1):
        if hmac.compare_digest(codigo(secreto_b32, c), codigo_ingresado):
            coincidencias.append(c)
    if not coincidencias:
        return "invalido", None
    ultimo = -1 if ultimo_contador is None else int(ultimo_contador)
    nuevos = [c for c in coincidencias if c > ultimo]
    if nuevos:
        return "ok", max(nuevos)
    return "reutilizado", max(coincidencias)


def verificar(secreto_b32: str, codigo_ingresado: str, ahora_ts: float,
              ultimo_contador: Optional[int] = None, ventana: int = 1) -> Optional[int]:
    """Contador aceptado o None."""
    resultado, contador = estado(secreto_b32, codigo_ingresado, ahora_ts, ultimo_contador, ventana)
    return contador if resultado == "ok" else None


def uri_otpauth(secreto_b32: str, correo: str, emisor: str = EMISOR) -> str:
    etiqueta = quote(f"{emisor}:{correo}")
    return (f"otpauth://totp/{etiqueta}?secret={secreto_b32}&issuer={quote(emisor)}"
            f"&algorithm=SHA1&digits={DIGITOS}&period={PASO_SEGUNDOS}")


def configurado() -> bool:
    try:
        _fernet()
        return True
    except FirmaNoConfigurada:
        return False


def _fernet():
    from cryptography.fernet import Fernet
    clave = os.getenv("FIRMA_CLAVE_CIFRADO", "").strip()
    if not clave:
        raise FirmaNoConfigurada()
    try:
        return Fernet(clave.encode())
    except (ValueError, TypeError):
        raise FirmaNoConfigurada()


def cifrar(secreto_b32: str) -> str:
    return _fernet().encrypt(secreto_b32.encode()).decode()


def descifrar(token: str) -> str:
    from cryptography.fernet import InvalidToken
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise HTTPException(status_code=503, detail="No se pudo descifrar el secreto de firma: la clave cambió. "
                                                    "Revoque y vuelva a enrolar el respaldo.")
