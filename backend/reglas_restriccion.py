"""Reglas puras de las restricciones de personas sobre un estudiante (orden judicial, medida de protección).
Sin BD ni red. Errores de dato: HTTPException 422 (nunca 401)."""
import os
import re
from datetime import date, datetime
from typing import Optional

from fastapi import HTTPException

from services.utils import normalizar_rut, validar_rut

TIPOS = ("no_retirar", "no_informar", "prohibicion_acercamiento", "otra")
ETIQUETAS_TIPO = {
    "no_retirar": "No puede retirar al estudiante",
    "no_informar": "No se le debe entregar información",
    "prohibicion_acercamiento": "Prohibición de acercamiento",
    "otra": "Otra restricción",
}
DESCRIPCION_MIN = 10
DESCRIPCION_MAX = 500
MOTIVO_MIN = 10
MOTIVO_MAX = 500
EXTENSIONES_RESPALDO = (".pdf", ".jpg", ".jpeg", ".png")
CONTENT_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
# Estados de la matrícula con los que el Director/a puede registrar una restricción (matrícula vigente del año).
ESTADOS_MATRICULA_VIGENTE = ("Activa", "Pendiente Firma", "Pendiente Retiro")
ACCIONES_ACCESO = ("ver_detalle", "ver_documento")
MAX_RUTS_MARCAS = 500


def sin_puntuacion(valor) -> str:
    """RUN o documento sin puntos, guiones ni espacios, en mayúsculas (para comparar)."""
    return re.sub(r"[.\-\s]", "", str(valor or "")).upper()


def validar_tipo(tipo) -> str:
    t = str(tipo or "").strip().lower()
    if t not in TIPOS:
        raise HTTPException(status_code=422, detail="Tipo de restricción no válido.")
    return t


def validar_descripcion(texto, etiqueta: str = "La descripción", minimo: int = DESCRIPCION_MIN, maximo: int = DESCRIPCION_MAX) -> str:
    t = str(texto or "").strip()
    if len(t) < minimo or len(t) > maximo:
        raise HTTPException(status_code=422, detail=f"{etiqueta} debe tener entre {minimo} y {maximo} caracteres.")
    return t


def validar_motivo(texto) -> str:
    return validar_descripcion(texto, "El motivo", MOTIVO_MIN, MOTIVO_MAX)


def validar_nombre_persona(nombre) -> str:
    n = re.sub(r"\s+", " ", str(nombre or "")).strip()
    if len(n) < 3 or len(n) > 200:
        raise HTTPException(status_code=422, detail="Indique el nombre de la persona (3 a 200 caracteres).")
    return n


def validar_run_persona(valor) -> str:
    """RUN/IPE válido o documento de extranjero (alfanumérico de 5 a 20 caracteres con al menos una letra).
    Devuelve el valor normalizado como lo guarda el sistema ('12345678-9')."""
    if validar_rut(valor):
        return normalizar_rut(valor)
    limpio = sin_puntuacion(valor)
    # Documento de extranjero: alfanumérico con al menos una letra y que no tenga forma de RUN (cuerpo numérico + DV) mal digitado.
    if re.fullmatch(r"[A-Z0-9]{5,20}", limpio) and re.search(r"[A-Z]", limpio) and not re.fullmatch(r"\d{7,8}[0-9K]", limpio):
        return normalizar_rut(limpio)
    raise HTTPException(status_code=422, detail="El RUN o documento de la persona no es válido.")


def a_fecha(valor) -> Optional[date]:
    """date, datetime o 'AAAA-MM-DD' (o vacío = None). 422 si no se puede leer."""
    if valor in (None, ""):
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor).strip()[:10])
    except ValueError:
        raise HTTPException(status_code=422, detail="La fecha debe tener el formato AAAA-MM-DD.")


def validar_vigencia(desde, hasta, hoy: date):
    """(desde, hasta): desde por defecto hoy; hasta vacío = indefinida; hasta no puede ser anterior a desde ni a hoy."""
    d = a_fecha(desde) or hoy
    h = a_fecha(hasta)
    if not (2000 <= d.year <= 2100) or (h is not None and not (2000 <= h.year <= 2100)):
        raise HTTPException(status_code=422, detail="Las fechas de vigencia están fuera de rango.")
    if h is not None and h < d:
        raise HTTPException(status_code=422, detail="La fecha de término no puede ser anterior a la de inicio.")
    if h is not None and h < hoy:
        raise HTTPException(status_code=422, detail="La fecha de término no puede ser anterior a hoy.")
    return d, h


def estado_efectivo(estado, desde, hasta, hoy: date) -> str:
    """'vigente' (rige hoy), 'futura', 'vencida' o 'revocada'."""
    if str(estado or "").lower() == "revocada":
        return "revocada"
    d, h = a_fecha(desde), a_fecha(hasta)
    if d and d > hoy:
        return "futura"
    if h and h < hoy:
        return "vencida"
    return "vigente"


def coincide_persona(run_a, run_b) -> bool:
    a, b = sin_puntuacion(run_a), sin_puntuacion(run_b)
    return bool(a) and a == b


def extension_respaldo(nombre_archivo) -> str:
    ext = os.path.splitext(nombre_archivo or "")[1].lower()
    if ext not in EXTENSIONES_RESPALDO:
        raise HTTPException(status_code=422, detail="El respaldo debe ser un archivo PDF, JPG o PNG.")
    return ext


def matricula_visible(estado, anio, anio_actual: int) -> bool:
    """El personal del colegio ve la restricción si el alumno tiene matrícula no anulada del año anterior o posterior."""
    return str(estado or "") != "Anulada" and int(anio or 0) >= anio_actual - 1


def matricula_vigente(estado, anio, anio_actual: int) -> bool:
    """El Director/a registra o modifica si el alumno tiene matrícula vigente (activa, pendiente de firma o de retiro) del año o posterior."""
    return str(estado or "") in ESTADOS_MATRICULA_VIGENTE and int(anio or 0) >= anio_actual


def lista_ruts(valores) -> list:
    """RUN sin puntuación, sin repetidos ni vacíos, tope MAX_RUTS_MARCAS (422 si se excede)."""
    out = []
    for v in valores or []:
        s = sin_puntuacion(v)
        if s and s not in out:
            out.append(s)
    if len(out) > MAX_RUTS_MARCAS:
        raise HTTPException(status_code=422, detail=f"Se pueden consultar hasta {MAX_RUTS_MARCAS} estudiantes por vez.")
    return out
