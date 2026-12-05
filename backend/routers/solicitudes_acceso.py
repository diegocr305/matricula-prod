# routers/solicitudes_acceso.py
"""Solicitudes de acceso del Director/a a UATP (steering 20). Colegio y usuario siempre del JWT.
Errores de dato: 403/404/409/422, nunca 401 (el frontend cierra sesion ante un 401)."""
from typing import List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field
from security import obtener_usuario_actual, requiere_gestion_accesos
from services import solicitud_acceso_service as servicio
router = APIRouter(prefix="/solicitudes-acceso", tags=["Solicitudes de acceso"])
class CursoIn(BaseModel):
    anio: int
    curso: str = Field(min_length=1, max_length=80)
class PersonaIn(BaseModel):
    nombre: str = Field(max_length=200)
    correo: str = Field(max_length=200)
    funcion: str = Field(max_length=40)
    rol: Optional[str] = Field(default=None, max_length=30)
    cursos: List[CursoIn] = []
    observacion: Optional[str] = Field(default=None, max_length=1000)
class SolicitudIn(BaseModel):
    personas: List[PersonaIn] = []
class RechazoIn(BaseModel):
    motivo: str = ""
class AprobacionIn(BaseModel):
    rol: Optional[str] = None
def _dump(m: BaseModel) -> dict:
    return m.model_dump() if hasattr(m, "model_dump") else m.dict()
# ----------------------------- Director/a ------------------------------------
@router.post("")
def crear(datos: SolicitudIn, tareas: BackgroundTasks, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.crear_solicitudes(usuario, [_dump(p) for p in datos.personas], tareas)
@router.get("/mias")
def mias(usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.listar_mias(usuario)
@router.get("/cursos")
def cursos(anio: int = Query(..., ge=2000, le=2100), usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.cursos_del_colegio(usuario, anio)
@router.post("/{id_solicitud}/cancelar")
def cancelar(id_solicitud: int, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.cancelar(usuario, id_solicitud)
# ----------------------------- UATP / TI -------------------------------------
@router.get("")
def bandeja(
    estado: Optional[str] = None,
    establecimiento_id: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    usuario: dict = Depends(requiere_gestion_accesos),
):
    return servicio.listar_bandeja(estado, establecimiento_id, page, page_size)
@router.post("/{id_solicitud}/aprobar")
def aprobar(id_solicitud: int, tareas: BackgroundTasks, datos: Optional[AprobacionIn] = None, usuario: dict = Depends(requiere_gestion_accesos)):
    return servicio.aprobar(usuario, id_solicitud, datos.rol if datos else None, tareas)
@router.post("/{id_solicitud}/rechazar")
def rechazar(id_solicitud: int, datos: RechazoIn, tareas: BackgroundTasks, usuario: dict = Depends(requiere_gestion_accesos)):
    return servicio.rechazar(usuario, id_solicitud, datos.motivo, tareas)
