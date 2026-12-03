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


class CambiarPin(BaseModel):
    pin_actual: str
    pin_nuevo: str
    confirmacion: str


class RecuperarPin(BaseModel):
    codigo: str
    pin: str
    confirmacion: str


@router.get("/estado")
def estado(usuario: dict = Depends(obtener_usuario_pre_pin)):
    return svc.estado(usuario)


@router.post("/aviso/aceptar")
def aceptar_aviso(datos: AceptarAviso, request: Request, usuario: dict = Depends(obtener_usuario_pre_pin)):
    return svc.aceptar_aviso(usuario, datos.version, request.headers.get("user-agent", ""))


@router.post("/continuar")
def continuar(usuario: dict = Depends(obtener_usuario_pre_pin)):
    """Ingreso sin PIN (PIN_INGRESO_OBLIGATORIO=false), con el aviso ya aceptado."""
    return svc.continuar_sin_pin(usuario)


@router.post("/pin/crear")
def crear_pin(datos: CrearPin, usuario: dict = Depends(obtener_usuario_pre_pin)):
    return svc.crear_pin(usuario, datos.pin, datos.confirmacion)


@router.post("/pin/verificar")
def verificar_pin(datos: VerificarPin, usuario: dict = Depends(obtener_usuario_pre_pin)):
    return svc.verificar_pin(usuario, datos.pin)


@router.post("/pin/cambiar")
def cambiar_pin(datos: CambiarPin, usuario: dict = Depends(obtener_usuario_actual)):
    """Mi cuenta / Seguridad: cambio voluntario del PIN con el PIN actual (sesión ya verificada)."""
    return svc.cambiar_pin(usuario, datos.pin_actual, datos.pin_nuevo, datos.confirmacion)


@router.post("/pin/recuperar/solicitar")
def solicitar_recuperacion(usuario: dict = Depends(obtener_usuario_pre_pin)):
    """Pantalla de PIN («¿Olvidó su PIN?»): envía un código de un solo uso al correo institucional de la sesión."""
    return svc.solicitar_recuperacion(usuario)


@router.post("/pin/recuperar/confirmar")
def confirmar_recuperacion(datos: RecuperarPin, usuario: dict = Depends(obtener_usuario_pre_pin)):
    return svc.confirmar_recuperacion(usuario, datos.codigo, datos.pin, datos.confirmacion)


@router.post("/pin/reiniciar/{correo}")
def reiniciar_pin(correo: str, usuario: dict = Depends(obtener_usuario_actual)):
    return svc.reiniciar_pin(usuario, correo)
