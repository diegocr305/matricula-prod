# routers/alertas_matricula.py
"""Alertas de matrícula en otro establecimiento y doble matrícula vigente (steering 26).
Lectura central: pestaña 'seguimiento' (TI, UATP, Visualizador_SLEP, Planificacion_SLEP). Errores de dato 403/404/409/422, nunca 401."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
import roles
from security import obtener_usuario_actual, requiere_pestana, verificar_escritura
from services import alerta_otro_colegio_service as servicio

router = APIRouter(prefix="/alertas-matricula", tags=["Alertas de matrícula"])
_guardia_seguimiento = requiere_pestana(roles.TAB_SEGUIMIENTO)


class ResolverIn(BaseModel):
    nota: str = ""


@router.get("/otro-colegio")
def alertas_otro_colegio(estado: Optional[str] = None, anio: Optional[int] = None,
                         establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia_seguimiento)):
    return servicio.listar_alertas(estado, anio, establecimiento_id)


@router.get("/duplicados-vigentes")
def duplicados_vigentes(anio: Optional[int] = None, establecimiento_id: Optional[int] = None,
                        usuario: dict = Depends(_guardia_seguimiento)):
    return servicio.listar_duplicados_vigentes(anio, establecimiento_id)


@router.get("/mias")
def mias(estado: Optional[str] = None, anio: Optional[int] = None, usuario: dict = Depends(obtener_usuario_actual)):
    """Alertas con origen en el colegio del usuario (Director/a y matriculadores). El nivel central usa /otro-colegio."""
    if roles.es_slep(usuario.get("rol")) or not usuario.get("id_establecimiento"):
        raise HTTPException(status_code=403, detail="Esta lista es solo para perfiles de establecimiento.")
    return servicio.listar_alertas(estado, anio, int(usuario["id_establecimiento"]))


@router.post("/{id_alerta}/resolver")
def resolver(id_alerta: int, datos: ResolverIn, usuario: dict = Depends(verificar_escritura)):
    return servicio.resolver(id_alerta, datos.nota, usuario)
