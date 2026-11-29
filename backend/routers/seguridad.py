"""Aviso de protección de datos y PIN de segundo factor (ver services/seguridad_service.py)."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from security import obtener_usuario_actual, obtener_usuario_pre_pin
from services import seguridad_service as svc

router = APIRouter(prefix="/seguridad", tags=["Seguridad de acceso"])


class AceptarAviso(BaseModel):
    version: str


class CrearPin(BaseModel):
    pin: str
    confirmacion: str


class VerificarPin(BaseModel):
    pin: str


@router.get("/estado")
def estado(usuario: dict = Depends(obtener_usuario_pre_pin)):
    return svc.estado(usuario)


@router.post("/aviso/aceptar")
def aceptar_aviso(datos: AceptarAviso, request: Request, usuario: dict = Depends(obtener_usuario_pre_pin)):
    return svc.aceptar_aviso(usuario, datos.version, request.headers.get("user-agent", ""))


@router.post("/pin/crear")
def crear_pin(datos: CrearPin, usuario: dict = Depends(obtener_usuario_pre_pin)):
    return svc.crear_pin(usuario, datos.pin, datos.confirmacion)


@router.post("/pin/verificar")
def verificar_pin(datos: VerificarPin, usuario: dict = Depends(obtener_usuario_pre_pin)):
    return svc.verificar_pin(usuario, datos.pin)


@router.post("/pin/reiniciar/{correo}")
def reiniciar_pin(correo: str, usuario: dict = Depends(obtener_usuario_actual)):
    return svc.reiniciar_pin(usuario, correo)
