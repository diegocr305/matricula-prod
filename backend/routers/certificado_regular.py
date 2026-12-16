# routers/certificado_regular.py
"""Regla de emision del certificado de alumno regular y su envio automatico (steering 25).
Lectura: cualquier perfil con la pestana de matriculas (su colegio). Escritura: Director/a y TI."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import roles
from security import requiere_pestana, validar_acceso_colegio
from services import certificado_regular_service as servicio
from services import matricula_service

router = APIRouter(prefix="/certificado-regular", tags=["Certificado de alumno regular"])
_guardia = requiere_pestana(roles.TAB_MATRICULAS)


class ConfigIn(BaseModel):
    anio: int
    fecha_habilitacion: Optional[date] = None
    antes_de_inicio: str = "certificado_matricula"
    envio_automatico: bool = False


def _colegio(usuario: dict, establecimiento_id: Optional[int]) -> int:
    id_est = validar_acceso_colegio(establecimiento_id, usuario)
    if id_est is None:
        raise HTTPException(status_code=422, detail="Indique el establecimiento (establecimiento_id).")
    return int(id_est)


@router.get("/config")
def ver_config(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    """Configuracion y fecha desde la que se habilita el certificado de alumno regular."""
    return servicio.estado(_colegio(usuario, establecimiento_id), anio)


@router.put("/config")
def guardar_config(datos: ConfigIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    if not roles.puede_configurar_calendario(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo Director/a y TI configuran el certificado de alumno regular.")
    return servicio.guardar_config(_colegio(usuario, establecimiento_id), datos.anio, datos.fecha_habilitacion,
                                   datos.antes_de_inicio, datos.envio_automatico, usuario.get("id_usuario"))


@router.get("/estado-matricula/{id_matricula}")
def estado_matricula(id_matricula: int, usuario: dict = Depends(_guardia)):
    """Que certificado corresponde emitir hoy para esa matricula (el modal de emision lo muestra)."""
    matricula_service.verificar_acceso_matricula_db(id_matricula, usuario)
    from services.documento_service import obtener_datos_bd
    datos = obtener_datos_bd(id_matricula)
    if not datos:
        raise HTTPException(status_code=404, detail="Matrícula no encontrada")
    out = servicio.estado(datos["id_establecimiento"], int(datos["anio"]))
    out["correo_titular"] = _correo_o_none(datos)
    return out


def _correo_o_none(datos: dict) -> Optional[str]:
    correo = str(datos.get("correo_apoderado") or "").strip()
    return correo if "@" in correo else None


@router.get("/correo-titular/{id_matricula}")
def correo_titular(id_matricula: int, usuario: dict = Depends(_guardia)):
    """Correo vigente del apoderado titular (modal de emision de cualquier tipo de documento).
    Mismo alcance por colegio y curso que estado-matricula."""
    matricula_service.verificar_acceso_matricula_db(id_matricula, usuario)
    from services.documento_service import obtener_datos_bd
    datos = obtener_datos_bd(id_matricula)
    if not datos:
        raise HTTPException(status_code=404, detail="Matricula no encontrada")
    return {"correo_titular": _correo_o_none(datos)}
