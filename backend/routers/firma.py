"""Firma docente de la asistencia con OTP (ver services/firma_service.py y steering 24).

El código de firma nunca se registra: los modelos lo ocultan del repr y no se loguea el cuerpo.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import roles
from security import obtener_usuario_actual, requiere_ti
from services import firma_service as svc

router = APIRouter(prefix="/firma", tags=["Firma docente"])


class RunIn(BaseModel):
    run: str


class CodigoIn(BaseModel):
    codigo: str = Field(repr=False)


def _firmante(usuario: dict = Depends(obtener_usuario_actual)) -> dict:
    if not roles.puede_tomar_asistencia(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no firma la asistencia.")
    return usuario


@router.get("/estado")
def estado(usuario: dict = Depends(_firmante)):
    return svc.estado_firma(usuario)


@router.post("/run")
def registrar_run(datos: RunIn, usuario: dict = Depends(_firmante)):
    return svc.registrar_run(usuario, datos.run)


@router.put("/run/{id_usuario}")
def cambiar_run(id_usuario: int, datos: RunIn, usuario: dict = Depends(requiere_ti)):
    return svc.cambiar_run_ti(usuario, id_usuario, datos.run)


@router.post("/totp/iniciar")
def totp_iniciar(usuario: dict = Depends(_firmante)):
    return svc.enrolar_totp_iniciar(usuario)


@router.post("/totp/confirmar")
def totp_confirmar(datos: CodigoIn, usuario: dict = Depends(_firmante)):
    return svc.enrolar_totp_confirmar(usuario, datos.codigo)


@router.delete("/totp")
def totp_revocar(usuario: dict = Depends(_firmante)):
    return svc.revocar_totp(usuario)


@router.delete("/totp/{id_usuario}")
def totp_revocar_ti(id_usuario: int, usuario: dict = Depends(requiere_ti)):
    return svc.revocar_totp(usuario, id_usuario)


@router.get("/provisorias")
def provisorias(usuario: dict = Depends(_firmante)):
    return svc.firmas_provisorias(usuario)


@router.post("/{id_firma}/ratificar")
def ratificar(id_firma: int, datos: CodigoIn, usuario: dict = Depends(_firmante)):
    return svc.ratificar_firma(usuario, id_firma, datos.codigo)
