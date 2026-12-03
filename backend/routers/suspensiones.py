# routers/suspensiones.py
"""Suspension de clases en tramite y su seguimiento (steering 23).
Colegio: pestana 'academico'; escribe solo quien configura el calendario (Director/a de su colegio y TI).
Seguimiento SLEP: pestana 'seguimiento' (TI, UATP, Visualizador_SLEP, Planificacion_SLEP), solo lectura."""
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import roles
from security import requiere_pestana, validar_acceso_colegio
from services import suspension_service
from services.auditoria_exportacion_service import registrar_exportacion

router = APIRouter(prefix="/suspensiones", tags=["Suspension de clases"])

_guardia = requiere_pestana(roles.TAB_ACADEMICO)
_guardia_seguimiento = requiere_pestana(roles.TAB_SEGUIMIENTO)


def _colegio(usuario: dict, establecimiento_id: Optional[int]) -> int:
    id_est = validar_acceso_colegio(establecimiento_id, usuario)
    if id_est is None:
        raise HTTPException(status_code=422, detail="Indique el establecimiento (establecimiento_id).")
    return int(id_est)


def _exigir_configurar(usuario: dict) -> None:
    if not roles.puede_configurar_calendario(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo Director/a y TI registran suspensiones de clases.")


def _autorizar_escritura(usuario: dict, id_establecimiento: int) -> None:
    """Escribe solo quien configura el calendario, y un perfil de colegio solo en su colegio."""
    _exigir_configurar(usuario)
    validar_acceso_colegio(id_establecimiento, usuario)


class SuspensionIn(BaseModel):
    anio: int
    fecha: date
    cod_tipo_ensenanza: Optional[int] = None
    cod_grado: Optional[int] = None
    letra: Optional[str] = Field(default=None, max_length=10)
    motivo: str = Field(min_length=1, max_length=500)
    oficio_numero: str = Field(min_length=1, max_length=40)
    oficio_fecha: date


class RexIn(BaseModel):
    rex_numero: str = Field(min_length=1, max_length=40)
    rex_fecha: Optional[date] = None


class RechazoIn(BaseModel):
    motivo_rechazo: str = Field(min_length=1, max_length=500)


class RecuperacionIn(BaseModel):
    fecha_recuperacion: date
    observacion: Optional[str] = Field(default=None, max_length=500)


class RealizadaIn(BaseModel):
    realizada: bool


# ------------------------------------------------------------------ seguimiento SLEP (antes de /{id})
@router.get("/seguimiento")
def seguimiento(
    anio: int, establecimiento_id: Optional[int] = None,
    estado: Optional[str] = Query(default=None, pattern="^(en_tramite|autorizada|rechazada)$"),
    usuario: dict = Depends(_guardia_seguimiento),
):
    return suspension_service.seguimiento(anio, establecimiento_id, estado)


@router.get("/seguimiento/exportar")
def exportar_seguimiento(
    anio: int, establecimiento_id: Optional[int] = None,
    estado: Optional[str] = Query(default=None, pattern="^(en_tramite|autorizada|rechazada)$"),
    usuario: dict = Depends(_guardia_seguimiento),
):
    datos = suspension_service.seguimiento(anio, establecimiento_id, estado)
    buffer, cantidad = suspension_service.generar_excel_seguimiento(
        datos, {"usuario": usuario.get("sub", ""), "emitido": datetime.now().strftime("%d-%m-%Y %H:%M")},
    )
    registrar_exportacion(
        usuario, "seguimiento_suspensiones", "xlsx", establecimiento_id,
        {"anio": anio, "estado": estado}, cantidad,
    )
    return StreamingResponse(
        buffer, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="Seguimiento_suspensiones_{anio}.xlsx"'},
    )


# ------------------------------------------------------------------ colegio
@router.get("")
def listar(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    id_est = _colegio(usuario, establecimiento_id)
    return {"anio": anio, "id_establecimiento": id_est, "suspensiones": suspension_service.listar_suspensiones(id_est, anio)}


@router.post("")
def registrar(datos: SuspensionIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_configurar(usuario)
    id_est = _colegio(usuario, establecimiento_id)
    return suspension_service.registrar_suspension(id_est, datos.model_dump(), usuario.get("id_usuario"))


@router.post("/{id_suspension}/rex")
def completar_rex(id_suspension: int, datos: RexIn, usuario: dict = Depends(_guardia)):
    _autorizar_escritura(usuario, suspension_service.establecimiento_de_suspension(id_suspension))
    return suspension_service.completar_con_rex(id_suspension, datos.rex_numero, datos.rex_fecha, usuario.get("id_usuario"))


@router.post("/{id_suspension}/rechazo")
def registrar_rechazo(id_suspension: int, datos: RechazoIn, usuario: dict = Depends(_guardia)):
    _autorizar_escritura(usuario, suspension_service.establecimiento_de_suspension(id_suspension))
    return suspension_service.rechazar(id_suspension, datos.motivo_rechazo, usuario.get("id_usuario"))


@router.delete("/{id_suspension}")
def eliminar(id_suspension: int, usuario: dict = Depends(_guardia)):
    _autorizar_escritura(usuario, suspension_service.establecimiento_de_suspension(id_suspension))
    suspension_service.eliminar_suspension(id_suspension)
    return {"ok": True}


@router.post("/{id_suspension}/recuperaciones")
def agregar_recuperacion(id_suspension: int, datos: RecuperacionIn, usuario: dict = Depends(_guardia)):
    _autorizar_escritura(usuario, suspension_service.establecimiento_de_suspension(id_suspension))
    return suspension_service.agregar_recuperacion(
        id_suspension, datos.fecha_recuperacion, datos.observacion, usuario.get("id_usuario"),
    )


@router.put("/{id_suspension}/recuperaciones/{id_recuperacion}")
def marcar_realizada(id_suspension: int, id_recuperacion: int, datos: RealizadaIn, usuario: dict = Depends(_guardia)):
    _autorizar_escritura(usuario, suspension_service.establecimiento_de_recuperacion(id_recuperacion))
    return suspension_service.marcar_recuperacion_realizada(id_recuperacion, datos.realizada)


@router.delete("/{id_suspension}/recuperaciones/{id_recuperacion}")
def eliminar_recuperacion(id_suspension: int, id_recuperacion: int, usuario: dict = Depends(_guardia)):
    _autorizar_escritura(usuario, suspension_service.establecimiento_de_recuperacion(id_recuperacion))
    suspension_service.eliminar_recuperacion(id_recuperacion)
    return {"ok": True}
