"""Cliente y parser (fail-closed) del verificador OTP de Mineduc (API EDE, steering 24).

GET FIRMA_MINEDUC_URL?rut=<run con guion>&otp=<6 dígitos>&DateWithTimeZone=<ISO-8601 con zona>
Sin credenciales. El OTP nunca se guarda ni se loguea: la respuesta cruda se redacta antes de salir de este módulo.

Contrato observado (no confirmado en producción): el body llega como STRING JSON con una lista de un elemento
{"RUT": ..., "OTPVERIFY": ...} y un statusCode. Solo una respuesta inequívoca cuenta como válida; todo valor
desconocido se rechaza ('desconocido') y NO habilita el respaldo.
"""
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import logging

import requests

from services.utils import normalizar_rut

# El OTP viaja en la query string del GET: estos loggers no deben emitir las URLs en DEBUG.
for _nombre in ("urllib3", "urllib3.connectionpool", "requests"):
    logging.getLogger(_nombre).setLevel(logging.WARNING)

URL_DEFECTO = "https://apiede.mineduc.cl/otp/verify-otp"
VALIDOS_DEFECTO = "OTP_VALIDO,VALIDO,VALID"
INVALIDOS_DEFECTO = "RUT_NO_EXISTE,OTP_INVALIDO,INVALIDO,OTP_EXPIRADO,EXPIRADO"
MAX_CRUDA = 2000
ZONA = "America/Santiago"


def url_verificador() -> str:
    return os.getenv("FIRMA_MINEDUC_URL", "").strip() or URL_DEFECTO


def validar_configuracion() -> None:
    """El OTP y el RUT viajan en la query string: la URL debe ser https. Se llama al arrancar."""
    if not url_verificador().lower().startswith("https://"):
        raise RuntimeError("FIRMA_MINEDUC_URL debe comenzar con https://")


@dataclass
class ResultadoMineduc:
    resultado: str  # 'valido' | 'invalido' | 'desconocido' | 'error_red'
    http_status: Optional[int]
    respuesta_cruda_sin_otp: str
    latencia_ms: int


def _conjunto(nombre: str, defecto: str) -> set:
    return {v.strip().upper() for v in os.getenv(nombre, defecto).split(",") if v.strip()}


def redactar(texto: str, otp: Optional[str]) -> str:
    texto = str(texto or "")
    if otp:
        texto = texto.replace(str(otp), "******")
    return texto[:MAX_CRUDA]


def _campo(d: dict, nombre: str):
    for k, v in d.items():
        if str(k).lower() == nombre.lower():
            return v
    return None


def parsear_respuesta(http_status: Optional[int], texto, rut_esperado: str) -> str:
    """'valido' | 'invalido' | 'desconocido' | 'error_red'. Función pura."""
    # 408 (timeout) y 429 (limite de tasa) son fallas del servicio, no un rechazo del codigo.
    if http_status is not None and (http_status >= 500 or http_status in (408, 429)):
        return "error_red"
    if http_status is None or http_status >= 400:
        return "desconocido"
    try:
        cuerpo = json.loads(texto) if isinstance(texto, (str, bytes)) else texto
    except ValueError:
        return "desconocido"
    codigo_interno = None
    if isinstance(cuerpo, dict):
        codigo_interno = _campo(cuerpo, "statusCode")
        cuerpo = _campo(cuerpo, "body")
    if isinstance(cuerpo, (str, bytes)):
        try:
            cuerpo = json.loads(cuerpo)
        except ValueError:
            return "desconocido"
    try:
        codigo_interno = int(codigo_interno) if codigo_interno is not None else None
    except (TypeError, ValueError):
        return "desconocido"
    if codigo_interno is not None and codigo_interno >= 500:
        return "error_red"
    if not isinstance(cuerpo, list) or len(cuerpo) != 1 or not isinstance(cuerpo[0], dict):
        return "desconocido"
    elemento = cuerpo[0]
    veredicto = _campo(elemento, "OTPVERIFY")
    rut = _campo(elemento, "RUT")
    # Respuesta real observada en producción (dic 2026): código correcto -> "OTPVERIFY": true (booleano JSON),
    # código incorrecto -> "OTPVERIFY": false; RUT sin inscripción -> "OTPVERIFY": "RUT_NO_EXISTE" (texto).
    if isinstance(veredicto, bool):
        if not veredicto:
            return "invalido"
        if (codigo_interno == 200 and isinstance(rut, str)
                and normalizar_rut(rut) == normalizar_rut(rut_esperado)):
            return "valido"
        return "desconocido"
    if not isinstance(veredicto, str) or not veredicto.strip():
        return "desconocido"
    veredicto = veredicto.strip().upper()
    if veredicto in _conjunto("FIRMA_MINEDUC_INVALIDOS", INVALIDOS_DEFECTO):
        return "invalido"
    if (veredicto in _conjunto("FIRMA_MINEDUC_VALIDOS", VALIDOS_DEFECTO)
            and codigo_interno == 200
            and isinstance(rut, str) and normalizar_rut(rut) == normalizar_rut(rut_esperado)):
        return "valido"
    return "desconocido"


def fecha_con_zona(ahora: datetime) -> str:
    """ISO-8601 con la zona de Chile, ej. 2026-12-03T12:10:00-03:00."""
    from zoneinfo import ZoneInfo
    return ahora.astimezone(ZoneInfo(ZONA)).isoformat(timespec="seconds")


def verificar(run_con_guion: str, otp: str, ahora: datetime) -> ResultadoMineduc:
    url = url_verificador()
    if not url.lower().startswith("https://"):
        return ResultadoMineduc("desconocido", None, "URL del verificador no https: no se envio la solicitud", 0)
    try:
        timeout = float(os.getenv("FIRMA_MINEDUC_TIMEOUT_S", "") or 8)
    except ValueError:
        timeout = 8.0
    params = {"rut": run_con_guion, "otp": otp, "DateWithTimeZone": fecha_con_zona(ahora)}
    inicio = time.monotonic()
    try:
        r = requests.get(url, params=params, timeout=timeout)
    except requests.RequestException:
        ms = int((time.monotonic() - inicio) * 1000)
        return ResultadoMineduc("error_red", None, "sin respuesta (error de red o timeout)", ms)
    ms = int((time.monotonic() - inicio) * 1000)
    texto = r.text
    resultado = parsear_respuesta(r.status_code, texto, run_con_guion)
    return ResultadoMineduc(resultado, r.status_code, redactar(texto, otp), ms)
