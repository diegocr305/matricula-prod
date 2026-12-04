# routers/sae.py
"""Lista de resultados SAE (steering 27). El actor sale siempre del JWT.
Errores de dato: 403/404/409/422/503, nunca 401 (el frontend cierra sesion ante un 401)."""
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile

from security import obtener_usuario_actual
from services import sae_service as servicio

router = APIRouter(prefix="/sae", tags=["Admision SAE"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.post("/carga")
async def cargar(
    archivo: UploadFile = File(...),
    establecimiento_id: Optional[int] = Query(None),
    anio: Optional[int] = Query(None),
    aplicar: bool = Query(False, description="false = solo vista previa (no escribe)"),
    usuario: dict = Depends(obtener_usuario_actual),
):
    contenido = await archivo.read()
    return servicio.cargar_lista(usuario, establecimiento_id, contenido, archivo.filename, aplicar, anio)


@router.get("/cargas")
def cargas(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.listar_cargas(usuario, anio, establecimiento_id)


@router.get("/resumen")
def resumen(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(obtener_usuario_actual)):
    import roles
    if roles.es_slep(usuario.get("rol")) and not establecimiento_id:
        return servicio.resumen_slep(usuario, anio)
    return servicio.resumen_colegio(usuario, anio, establecimiento_id)


@router.get("/resumen/exportar")
def exportar(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(obtener_usuario_actual)):
    contenido = servicio.exportar_resumen_xlsx(usuario, anio, establecimiento_id)
    return Response(content=contenido, media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="resumen_sae_{anio}.xlsx"'})
