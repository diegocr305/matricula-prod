"""Reglas puras de la firma docente de la asistencia (steering 24). Sin BD ni red."""
import hashlib
import os
from datetime import datetime, timedelta
from typing import Optional

import roles

FIRMA_MAX_INTENTOS = 5
FIRMA_BLOQUEO_MINUTOS = 15
TOTP_VENTANA_PASOS = 1
RESPALDO_VENTANA_MINUTOS = 10
# Tope de verificaciones por usuario (incluye errores de red de Mineduc) en una ventana corta.
FIRMA_TOPE_VERIFICACIONES = 10
FIRMA_TOPE_VENTANA_MINUTOS = 5
VIAS = ("mineduc", "totp_rgm")


def huella_asistencia(id_curso: int, fecha, id_bloque: int, lista: list) -> str:
    """SHA-256 hex de 'curso|fecha|bloque' y una línea 'id_estudiante:estado' por alumno, ordenadas por id.
    Es independiente del orden en que llegue la lista."""
    lineas = [f"{id_curso}|{fecha}|{id_bloque}"]
    for item in sorted(lista, key=lambda i: int(i["id_estudiante"])):
        lineas.append(f"{int(item['id_estudiante'])}:{item['estado']}")
    return hashlib.sha256("\n".join(lineas).encode("utf-8")).hexdigest()


def bloqueado(bloqueado_hasta: Optional[datetime], ahora: datetime) -> bool:
    return bloqueado_hasta is not None and bloqueado_hasta > ahora


def minutos_restantes(bloqueado_hasta: Optional[datetime], ahora: datetime) -> int:
    if not bloqueado(bloqueado_hasta, ahora):
        return 0
    return max(1, int((bloqueado_hasta - ahora).total_seconds() // 60) + 1)


def siguiente_estado_intentos(intentos: int, fallo: bool, ahora: datetime) -> tuple:
    """(intentos, bloqueado_hasta) tras un intento. Un acierto reinicia. Al llegar al máximo se bloquea
    FIRMA_BLOQUEO_MINUTOS y el contador vuelve a 0."""
    if not fallo:
        return 0, None
    intentos = (intentos or 0) + 1
    if intentos >= FIRMA_MAX_INTENTOS:
        return 0, ahora + timedelta(minutes=FIRMA_BLOQUEO_MINUTOS)
    return intentos, None


def respaldo_habilitado(eventos_mineduc: list, ahora: datetime) -> bool:
    """El respaldo TOTP solo se acepta si hubo un 'error_red' de Mineduc en los últimos
    RESPALDO_VENTANA_MINUTOS y después de él no hubo un 'invalido' ni 'desconocido' de Mineduc.
    eventos_mineduc: [(resultado, creado_en)] de la vía mineduc, en cualquier orden."""
    desde = ahora - timedelta(minutes=RESPALDO_VENTANA_MINUTOS)
    recientes = sorted((e for e in eventos_mineduc if e[1] >= desde), key=lambda e: e[1])
    ultimo_error = None
    for resultado, cuando in recientes:
        if resultado == "error_red":
            ultimo_error = cuando
    if ultimo_error is None:
        return False
    return not any(r in ("invalido", "desconocido") and c >= ultimo_error for r, c in recientes)


def firma_obligatoria() -> bool:
    return os.getenv("FIRMA_OBLIGATORIA", "false").strip().lower() in ("1", "true", "yes", "si", "sí")


def puede_firmar(rol) -> bool:
    return roles.puede_tomar_asistencia(rol)
