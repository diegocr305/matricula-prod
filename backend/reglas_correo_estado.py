"""Reglas puras del correo automatico por estado de la matricula (sin BD ni red)."""
import re

TIPO_FIRMADA = "matricula_firmada"
TIPO_INVITACION = "invitacion_firma"
TOPE_INTENTOS = 3
ESTADO_FIRMADA = "Firmada"
ESTADO_ANULADA = "Anulada"
# Alumno que ya no esta en el colegio (retirado o trasladado) o matricula anulada: no se le avisa la firma.
ESTADOS_NO_NOTIFICABLES = ("Anulada", "Retirado", "Trasladado")
MOTIVO_NO_NOTIFICABLE = "No notificable: matricula anulada, retirada o trasladada."
def es_notificable(estado, fecha_retiro=None) -> bool:
    """False si la matricula esta Anulada/Retirada/Trasladada o tiene fecha de retiro."""
    return (estado or "") not in ESTADOS_NO_NOTIFICABLES and fecha_retiro is None
_RE_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def correo_valido(correo) -> bool:
    return bool(correo) and bool(_RE_CORREO.match(str(correo).strip()))


def debe_enviar(estado_renovacion, estado, correo_estado_enviado_en, correo, intentos=0, fecha_retiro=None) -> bool:
    """Solo matriculas Firmadas y notificables (no anuladas, retiradas ni trasladadas), sin envio previo, con correo
    valido y bajo el tope de intentos."""
    if estado_renovacion != ESTADO_FIRMADA:
        return False
    if not es_notificable(estado, fecha_retiro):
        return False
    if correo_estado_enviado_en is not None:
        return False
    if (intentos or 0) >= TOPE_INTENTOS:
        return False
    return correo_valido(correo)


def asunto_firmada(nombre_alumno: str, anio) -> str:
    return f"Matrícula {anio} firmada - {nombre_alumno}"


def asunto_invitacion(nombre_alumno: str, anio) -> str:
    return f"Firme la matrícula {anio} de {nombre_alumno}"


def puede_invitar(estado_renovacion, estado, metodo_firma=None) -> bool:
    """La invitacion a firmar corresponde a una matricula/renovacion enviada a firma digital."""
    if (estado or "") == ESTADO_ANULADA:
        return False
    if estado_renovacion == "Pendiente firma":
        return True
    return (estado or "") == "Pendiente Firma" and (metodo_firma or "Digital") == "Digital"


def destinos_validos(*correos) -> list:
    """Correos validos sin repetir (sin distinguir mayusculas), en el orden recibido."""
    vistos, salida = set(), []
    for c in correos:
        c = (c or "").strip()
        if correo_valido(c) and c.lower() not in vistos:
            vistos.add(c.lower())
            salida.append(c)
    return salida
