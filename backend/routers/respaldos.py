"""Documentos de respaldo de la matrícula y procedimiento de ausencia prolongada (Res. Ex. 0432/2023)."""
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from security import obtener_usuario_actual, verificar_escritura
from services import respaldo_service as svc
from services import storage_service
from services.storage_service import validar_tamano_archivo

router = APIRouter(prefix="/respaldos", tags=["Respaldos y ausencia prolongada"])


@router.get("/matriculas/{id_matricula}/documentos")
def listar(id_matricula: int, usuario: dict = Depends(obtener_usuario_actual)):
    return svc.listar_documentos(id_matricula, usuario)


@router.post("/matriculas/{id_matricula}/documentos")
async def subir(id_matricula: int, tipo: str = Form(...), fecha_documento: Optional[date] = Form(None),
                observacion: Optional[str] = Form(None), archivo: UploadFile = File(...),
                usuario: dict = Depends(verificar_escritura)):
    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")
    validar_tamano_archivo(contenido, archivo.filename)
    return svc.subir_documento(id_matricula, tipo, contenido, archivo.filename, usuario, fecha_documento, observacion)


@router.get("/documentos/{id_documento}/archivo")
def descargar(id_documento: int, usuario: dict = Depends(obtener_usuario_actual)):
    ruta, nombre = svc.obtener_documento(id_documento, usuario)
    contenido, content_type, _ = storage_service.obtener_archivo_bytes(ruta)
    return Response(content=contenido, media_type=content_type or "application/octet-stream",
                    headers={"Content-Disposition": f'inline; filename="{(nombre or "documento").replace(chr(34), "")}"'})


class Anular(BaseModel):
    motivo: str


@router.post("/documentos/{id_documento}/anular")
def anular(id_documento: int, datos: Anular, usuario: dict = Depends(verificar_escritura)):
    return svc.anular_documento(id_documento, datos.motivo, usuario)


# ---------------------------------------------------------------- ausencia prolongada
@router.get("/ausencia/alertas")
def alertas(establecimiento_id: Optional[int] = None, usuario: dict = Depends(obtener_usuario_actual)):
    return svc.alertas_ausencia(establecimiento_id, usuario)


@router.get("/matriculas/{id_matricula}/ausencia")
def ver(id_matricula: int, usuario: dict = Depends(obtener_usuario_actual)):
    return svc.obtener_seguimiento(id_matricula, usuario)


class Abrir(BaseModel):
    fecha_inicio_ausencia: date
    observacion: Optional[str] = None


@router.post("/matriculas/{id_matricula}/ausencia")
def abrir(id_matricula: int, datos: Abrir, usuario: dict = Depends(verificar_escritura)):
    return svc.abrir_seguimiento(id_matricula, datos.fecha_inicio_ausencia, datos.observacion, usuario)


@router.post("/matriculas/{id_matricula}/ausencia/gestiones")
async def gestion(id_matricula: int, tipo: str = Form(...), fecha_hora: datetime = Form(...),
                  medio: Optional[str] = Form(None), contacto_logrado: bool = Form(False),
                  detalle: Optional[str] = Form(None), archivo: Optional[UploadFile] = File(None),
                  usuario: dict = Depends(verificar_escritura)):
    adjunto = None
    if archivo is not None and archivo.filename:
        contenido = await archivo.read()
        validar_tamano_archivo(contenido, archivo.filename)
        adjunto = (contenido, archivo.filename)
    return svc.registrar_gestion(id_matricula, tipo, fecha_hora, medio, contacto_logrado, detalle, adjunto, usuario)


class Cerrar(BaseModel):
    resultado: str
    observacion: Optional[str] = None


@router.post("/matriculas/{id_matricula}/ausencia/cerrar")
def cerrar(id_matricula: int, datos: Cerrar, usuario: dict = Depends(verificar_escritura)):
    return svc.cerrar_seguimiento(id_matricula, datos.resultado, datos.observacion, usuario)


@router.post("/matriculas/{id_matricula}/ausencia/baja")
def baja(id_matricula: int, usuario: dict = Depends(verificar_escritura)):
    return svc.aplicar_baja(id_matricula, usuario)
