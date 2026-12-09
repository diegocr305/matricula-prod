# routers/config_adultos.py
from fastapi import APIRouter, Depends
from security import obtener_usuario_actual
import adultos_sin_apoderado as adultos

router = APIRouter(prefix="/config", tags=["Configuracion"])


@router.get("/adultos-sin-apoderado")
def adultos_sin_apoderado(usuario_actual: dict = Depends(obtener_usuario_actual)):
    """Lista de RBD donde el apoderado es opcional y firma el propio estudiante (fuente unica, steering 20)."""
    rbds = list(adultos.rbd_adultos_sin_apoderado())
    return {"rbds": rbds, "ids_establecimiento": adultos.ids_establecimiento_sin_apoderado(),
            "parentesco": adultos.PARENTESCO_ESTUDIANTE}
