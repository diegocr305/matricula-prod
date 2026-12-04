"""Reglas puras de la anulacion de matricula por error de registro (steering 26)."""
from fastapi import HTTPException

ESTADOS_ANULABLES = ("Activa", "Pendiente Firma", "Pendiente Retiro")
MOTIVO_MIN = 10
MOTIVO_MAX = 500


def validar_motivo(texto) -> str:
    """Devuelve el motivo sin espacios sobrantes o responde 422."""
    motivo = (texto or "").strip()
    if len(motivo) < MOTIVO_MIN:
        raise HTTPException(status_code=422, detail=f"El motivo debe tener al menos {MOTIVO_MIN} caracteres.")
    if len(motivo) > MOTIVO_MAX:
        raise HTTPException(status_code=422, detail=f"El motivo no puede superar {MOTIVO_MAX} caracteres.")
    return motivo


def validar_estado_anulable(estado) -> None:
    """409 si la matricula no esta en un estado anulable."""
    if estado == "Anulada":
        raise HTTPException(status_code=409, detail="La matrícula ya está anulada.")
    if estado not in ESTADOS_ANULABLES:
        raise HTTPException(
            status_code=409,
            detail=f"No se puede anular una matrícula en estado '{estado}'. Solo se anulan: {', '.join(ESTADOS_ANULABLES)}.",
        )
