# routers/anulacion_matricula.py
"""Anulación de matrícula por error de registro (steering 26). id_usuario siempre del JWT.
Errores de dato: 403/404/409/422, nunca 401 (el frontend cierra sesión ante un 401)."""
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from security import obtener_usuario_actual, verificar_escritura
from services import anulacion_matricula_service as servicio

router = APIRouter(prefix="/anulaciones", tags=["Anulación de matrícula"])


class MotivoIn(BaseModel):
    motivo: str = ""


@router.post("/matricula/{id_matricula}")
def anular(id_matricula: int, datos: MotivoIn, tareas: BackgroundTasks, usuario: dict = Depends(verificar_escritura)):
    return servicio.anular_directo(id_matricula, datos.motivo, usuario, tareas)


@router.post("/matricula/{id_matricula}/solicitar")
def solicitar(id_matricula: int, datos: MotivoIn, tareas: BackgroundTasks, usuario: dict = Depends(verificar_escritura)):
    return servicio.solicitar(id_matricula, datos.motivo, usuario, tareas)


@router.get("")
def pendientes(establecimiento_id: Optional[int] = None, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.listar_pendientes(usuario, establecimiento_id)


@router.post("/{id_solicitud}/aprobar")
def aprobar(id_solicitud: int, tareas: BackgroundTasks, usuario: dict = Depends(verificar_escritura)):
    return servicio.aprobar(id_solicitud, usuario, tareas)


@router.post("/{id_solicitud}/rechazar")
def rechazar(id_solicitud: int, datos: MotivoIn, tareas: BackgroundTasks, usuario: dict = Depends(verificar_escritura)):
    return servicio.rechazar(id_solicitud, datos.motivo, usuario, tareas)