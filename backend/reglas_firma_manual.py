"""Reglas puras de la firma manual (papel) de la matricula (steering 06 y 05). No tocan BD ni red.

Se usa cuando el apoderado no pudo firmar con Clave Unica en SIMPLE (Clave Unica bloqueada, caida de SIMPLE o sin
Clave Unica). El funcionario, con el apoderado presente, imprime la ficha, el apoderado la firma a mano y el
funcionario transcribe las 4 respuestas y sube el escaneo."""
from fastapi import HTTPException

METODO_FIRMA_MANUAL = "manual_papel"
OPCIONES_RELIGION = ("catolica", "evangelica", "otra", "no_opta")
ETIQUETAS_RELIGION = {
    "catolica": "Católica",
    "evangelica": "Evangélica",
    "otra": "Otra",
    "no_opta": "No opta por clases de religión",
}
EXTENSIONES_ESCANEO = (".pdf", ".jpg", ".jpeg", ".png")
CONTENT_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}

# Estados de la matricula (columna estado) sobre los que no se firma nunca.
ESTADOS_CERRADOS = ("Anulada", "Retirado", "Retirada", "Inactiva", "Inactivo", "Promovido", "Repitente", "Pendiente Retiro")


def _bajo(v) -> str:
    return " ".join(str(v or "").split()).lower()


def firma_ya_hecha(estado_firma, estado_renovacion) -> bool:
    return _bajo(estado_firma) == "firmada" or _bajo(estado_renovacion) == "firmada"


def es_metodo_manual(metodo_firma) -> bool:
    """True si la matricula se registro con firma en papel (wizard: 'Manual'; firma manual registrada: 'manual_papel')."""
    return _bajo(metodo_firma).startswith("manual")
def esta_pendiente_de_firma(estado, estado_renovacion, metodo_firma=None) -> bool:
    """True si la matricula espera la firma del apoderado: 'Pendiente Firma' o pre-matricula 'Por renovar' / 'Pendiente firma'."""
    if es_metodo_manual(metodo_firma):
        return True  # Wizard Manual (Papel): queda Activa sin renovacion, falta la ficha firmada (steering 06). La firma hecha se descarta antes.
    return _bajo(estado) == "pendiente firma" or _bajo(estado_renovacion) in ("por renovar", "pendiente firma")


def validar_firmable(estado, estado_renovacion, estado_firma, metodo_firma=None) -> None:
    """409 si la matricula esta Anulada, cerrada, ya Firmada o no espera firma."""
    if _bajo(estado) == "anulada":
        raise HTTPException(status_code=409, detail="La matrícula está anulada: no se puede registrar una firma.")
    if _bajo(estado) in [_bajo(e) for e in ESTADOS_CERRADOS]:
        raise HTTPException(status_code=409, detail=f"La matrícula está en estado «{estado}»: no se puede registrar una firma.")
    if firma_ya_hecha(estado_firma, estado_renovacion):
        raise HTTPException(status_code=409, detail="La matrícula ya está firmada.")
    if not esta_pendiente_de_firma(estado, estado_renovacion, metodo_firma):
        raise HTTPException(status_code=409, detail="La matrícula no está pendiente de firma.")


def estado_resultante(estado) -> str:
    """Al quedar firmada, 'Pendiente Firma' pasa a 'Activa'; cualquier otro estado se conserva."""
    return "Activa" if _bajo(estado) == "pendiente firma" else (estado or "Activa")


def normalizar_si_no(valor, campo: str) -> bool:
    v = _bajo(valor)
    if v in ("si", "sí", "true", "1"):
        return True
    if v in ("no", "false", "0"):
        return False
    raise HTTPException(status_code=422, detail=f"Indique SI o NO en «{campo}».")


def validar_respuestas(opcion_religion, acepta_compromiso, autoriza_entrevista, autoriza_imagen, declaracion_presente) -> dict:
    """Valida las 4 respuestas transcritas del papel y la declaracion del funcionario (422)."""
    religion = _bajo(opcion_religion)
    if religion not in OPCIONES_RELIGION:
        raise HTTPException(status_code=422, detail="Indique la opción de religión marcada en el papel (católica, evangélica, otra o no opta).")
    if not normalizar_si_no(declaracion_presente, "declaración de presencia del apoderado"):
        raise HTTPException(status_code=422, detail="Debe declarar que el apoderado estuvo presente y firmó la ficha.")
    return {
        "opcion_religion": religion,
        "acepta_compromiso": normalizar_si_no(acepta_compromiso, "aceptación del acta de compromiso"),
        "autoriza_entrevista": normalizar_si_no(autoriza_entrevista, "autorización de entrevistas"),
        "autoriza_imagen": normalizar_si_no(autoriza_imagen, "autorización de uso de imagen"),
    }


def extension_escaneo(nombre_archivo) -> str:
    """Extension validada del escaneo (422 si no es PDF, JPG o PNG)."""
    import os
    ext = os.path.splitext(nombre_archivo or "")[1].lower()
    if ext not in EXTENSIONES_ESCANEO:
        raise HTTPException(status_code=422, detail="El escaneo debe ser un archivo PDF, JPG o PNG.")
    return ext


def validar_fuente_escaneo(contenido, id_documento) -> None:
    """El escaneo viene como archivo nuevo o como id_documento de un respaldo ya adjunto: uno y solo uno (422)."""
    if contenido and id_documento is not None:
        raise HTTPException(status_code=422, detail="Indique un archivo nuevo o un documento ya adjunto, no ambos.")
    if id_documento is not None:
        if isinstance(id_documento, bool) or not isinstance(id_documento, int) or id_documento <= 0:
            raise HTTPException(status_code=422, detail="El documento adjunto indicado no es válido.")
        return
    exigir_archivo(contenido)


def exigir_archivo(contenido) -> None:
    if not contenido:
        raise HTTPException(status_code=422, detail="Debe adjuntar el escaneo de la ficha firmada (PDF, JPG o PNG).")
