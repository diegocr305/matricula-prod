"""Envío SMTP centralizado con límites, para no saturar el servidor de correo ni quedar marcado como spam.

Todos los correos del sistema (email_service.py) pasan por `enviar(msg, urgente)`:
  - Pausa aleatoria entre un envío y el siguiente: entre CORREO_PAUSA_MIN_S y CORREO_PAUSA_MAX_S segundos
    (defecto 3 y 8). Los envíos son secuenciales (un candado por proceso), así nunca salen en ráfaga.
    Los urgentes (código de recuperación de PIN, correo de prueba de TI) no esperan la pausa aleatoria, solo
    el mínimo CORREO_PAUSA_URGENTE_S (defecto 1), porque el usuario los está esperando en pantalla.
  - Tope por hora y por día: CORREO_MAX_POR_HORA (defecto 200) y CORREO_MAX_POR_DIA (defecto 1500).
    Google Workspace permite ~2000 destinatarios/día por cuenta; se deja margen. Al superarlo el envío se
    rechaza con un mensaje claro (el flujo que lo pidió ya maneja el fallo: no impide matricular).
  - Sin duplicados: el mismo destinatario y el mismo asunto dentro de CORREO_DEDUPE_MINUTOS (defecto 10)
    no se reenvían (evita reenvíos por doble clic o reintentos). No aplica a los urgentes.
Estado en memoria del proceso (el backend corre con un solo proceso uvicorn). Los contadores se reinician al
reiniciar el servicio, lo que es aceptable para estos topes de protección.
Lo que más evita el spam no es la pausa sino SPF, DKIM y DMARC del dominio remitente (configurar en el DNS).
"""
import os
import random
import smtplib
import threading
import time
from collections import deque

from config import EMAIL_REMITENTE, PASSWORD_APP, SMTP_SERVER, SMTP_PORT


def _num(nombre: str, defecto: float) -> float:
    try:
        return float(os.getenv(nombre, defecto))
    except (TypeError, ValueError):
        return float(defecto)


class LimiteCorreoExcedido(Exception):
    pass


class CorreoDuplicado(Exception):
    pass


_candado = threading.Lock()
_ultimo_envio = 0.0
_envios = deque()       # marcas de tiempo de los últimos envíos (24 h)
_recientes = {}         # (destinatario, asunto) -> marca de tiempo


def _limpiar(ahora: float) -> None:
    while _envios and ahora - _envios[0] > 86400:
        _envios.popleft()
    ventana = _num("CORREO_DEDUPE_MINUTOS", 10) * 60
    for clave, t in list(_recientes.items()):
        if ahora - t > ventana:
            _recientes.pop(clave, None)


def comprobar_limites(destinatario: str, asunto: str, urgente: bool, ahora: float) -> None:
    """Lanza LimiteCorreoExcedido o CorreoDuplicado. Función sin efectos (salvo limpieza)."""
    _limpiar(ahora)
    por_hora = sum(1 for t in _envios if ahora - t <= 3600)
    if por_hora >= _num("CORREO_MAX_POR_HORA", 200):
        raise LimiteCorreoExcedido("Se alcanzó el máximo de correos por hora. Intente más tarde.")
    if len(_envios) >= _num("CORREO_MAX_POR_DIA", 1500):
        raise LimiteCorreoExcedido("Se alcanzó el máximo de correos del día. Intente mañana.")
    if not urgente and (destinatario, asunto) in _recientes:
        raise CorreoDuplicado("Ese correo ya se envió a ese destinatario hace pocos minutos.")


def pausa_necesaria(urgente: bool, ahora: float) -> float:
    if urgente:
        espera = _num("CORREO_PAUSA_URGENTE_S", 1)
    else:
        minimo, maximo = _num("CORREO_PAUSA_MIN_S", 3), _num("CORREO_PAUSA_MAX_S", 8)
        espera = random.uniform(minimo, max(minimo, maximo))
    return max(0.0, _ultimo_envio + espera - ahora)


def enviar(msg, urgente: bool = False) -> None:
    """Envía `msg` respetando pausa, topes y duplicados. Lanza excepción si no se envía."""
    global _ultimo_envio
    destinatario = str(msg.get("To", "")).strip().lower()
    asunto = str(msg.get("Subject", "")).strip()
    with _candado:
        comprobar_limites(destinatario, asunto, urgente, time.monotonic())
        espera = pausa_necesaria(urgente, time.monotonic())
        if espera > 0:
            time.sleep(espera)
        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT) as smtp:
            smtp.login(EMAIL_REMITENTE, PASSWORD_APP)
            smtp.send_message(msg)
        ahora = time.monotonic()
        _ultimo_envio = ahora
        _envios.append(ahora)
        _recientes[(destinatario, asunto)] = ahora
