# routers/carga_sige.py
"""Módulo de carga SIGE (solo TI). Todos los endpoints exigen un correo autorizado (config.CARGA_SIGE_USUARIOS)."""
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from security import obtener_usuario_actual, rechazar_si_acotado
from services import carga_sige_service as svc

router = APIRouter(prefix="/carga-sige", tags=["Carga SIGE (TI)"])


def solo_ti(usuario_actual: dict = Depends(obtener_usuario_actual)):
    rechazar_si_acotado(usuario_actual)
    if not svc.permitido(usuario_actual):
        raise HTTPException(status_code=403, detail="Este módulo es exclusivo del equipo de TI autorizado.")
    return usuario_actual


class AplicarPayload(BaseModel):
    rbds: List[str]


@router.get("/permiso")
def permiso(usuario_actual: dict = Depends(obtener_usuario_actual)):
    """No lanza 403: la app lo usa para decidir si muestra el menú."""
    return svc.info_permiso(usuario_actual)


@router.post("/trabajos")
def crear_trabajo(usuario_actual: dict = Depends(solo_ti)):
    return svc.crear_trabajo(usuario_actual)


@router.post("/trabajos/{id_trabajo}/archivos")
async def subir_archivo(id_trabajo: str, archivo: UploadFile = File(...), usuario_actual: dict = Depends(solo_ti)):
    return svc.guardar_archivo(id_trabajo, archivo.filename, await archivo.read())


@router.post("/trabajos/{id_trabajo}/analizar")
def analizar(id_trabajo: str, usuario_actual: dict = Depends(solo_ti)):
    return svc.iniciar_analisis(id_trabajo, usuario_actual)


@router.get("/trabajos/{id_trabajo}")
def estado_trabajo(id_trabajo: str, usuario_actual: dict = Depends(solo_ti)):
    return svc.obtener_trabajo(id_trabajo)


@router.post("/trabajos/{id_trabajo}/aplicar")
def aplicar(id_trabajo: str, payload: AplicarPayload, usuario_actual: dict = Depends(solo_ti)):
    return svc.iniciar_aplicacion(id_trabajo, payload.rbds, usuario_actual)


@router.get("/trabajos/{id_trabajo}/colegios/{rbd}/lista-revisar")
def lista_revisar(id_trabajo: str, rbd: str, descargar: bool = False, usuario_actual: dict = Depends(solo_ti)):
    if descargar:
        return FileResponse(svc.lista_revisar(id_trabajo, rbd), media_type="text/csv", filename=f"lista_revisar_{rbd}.csv")
    return svc.lista_revisar_filas(id_trabajo, rbd)


@router.delete("/trabajos/{id_trabajo}")
def eliminar(id_trabajo: str, usuario_actual: dict = Depends(solo_ti)):
    return svc.eliminar_trabajo(id_trabajo)


@router.get("/cargas")
def cargas(usuario_actual: dict = Depends(solo_ti)):
    return svc.listar_cargas()


@router.post("/cargas/{id_carga}/revertir")
def revertir(id_carga: int, usuario_actual: dict = Depends(solo_ti)):
    return svc.revertir_carga(id_carga, usuario_actual)
