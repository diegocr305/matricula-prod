# routers/restricciones.py
"""Restricciones de personas sobre un estudiante (orden judicial, medida de protección). id_usuario siempre del JWT.
Errores de dato: 403/404/409/413/422/503, nunca 401 (el frontend cierra sesión ante un 401)."""
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from pydantic import BaseModel

from security import obtener_usuario_actual
from services import restriccion_service as servicio

router = APIRouter(prefix="/restricciones", tags=["Restricciones de personas"])


class MarcasIn(BaseModel):
    ruts: List[str] = []


class VigenciaIn(BaseModel):
    vigente_desde: Optional[str] = None
    vigente_hasta: Optional[str] = None


class RevocacionIn(BaseModel):
    motivo: str = ""


async def _leer(archivo: Optional[UploadFile]):
    if archivo is None:
        return b"", None
    return await archivo.read(), archivo.filename


@router.get("/estudiante")
def del_estudiante(rut: str = Query(..., min_length=3, max_length=30), historial: bool = False,
                   usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.listar_estudiante(rut, usuario, historial)


@router.post("/marcas")
def marcas(datos: MarcasIn, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.marcas(datos.ruts, usuario)


@router.post("")
async def crear(
    rut_estudiante: str = Form(...), run_persona: str = Form(...), nombre_persona: str = Form(...), tipo: str = Form(...),
    descripcion: str = Form(...), vigente_desde: Optional[str] = Form(None), vigente_hasta: Optional[str] = Form(None),
    archivo: Optional[UploadFile] = File(None), usuario: dict = Depends(obtener_usuario_actual),
):
    contenido, nombre = await _leer(archivo)
    return servicio.crear(rut_estudiante, run_persona, nombre_persona, tipo, descripcion, vigente_desde, vigente_hasta,
                          contenido, nombre, usuario)


@router.put("/{id_restriccion}/vigencia")
def vigencia(id_restriccion: int, datos: VigenciaIn, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.editar_vigencia(id_restriccion, datos.vigente_desde, datos.vigente_hasta, usuario)


@router.post("/{id_restriccion}/documento")
async def adjuntar(id_restriccion: int, archivo: UploadFile = File(...), usuario: dict = Depends(obtener_usuario_actual)):
    contenido, nombre = await _leer(archivo)
    return servicio.adjuntar_documento(id_restriccion, contenido, nombre, usuario)


@router.get("/{id_restriccion}/documento")
def documento(id_restriccion: int, usuario: dict = Depends(obtener_usuario_actual)):
    contenido, tipo, nombre = servicio.obtener_documento(id_restriccion, usuario)
    return Response(content=contenido, media_type=tipo,
                    headers={"Content-Disposition": f'inline; filename="{nombre}"', "Cache-Control": "no-store"})


@router.post("/{id_restriccion}/revocar")
def revocar(id_restriccion: int, datos: RevocacionIn, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.revocar(id_restriccion, datos.motivo, usuario)
