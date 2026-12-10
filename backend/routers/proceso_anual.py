# routers/proceso_anual.py
"""Activacion del proceso anual de matricula por colegio, proyeccion y alertas (steering 28).
Lectura: quien tiene la pestana de Admision Escolar (un perfil acotado por curso solo ve el estado). Escritura y activacion:
Director/a del colegio y TI (roles.puede_confirmar_proceso_anual). Monitoreo y exportacion: nivel central, solo lectura.
Errores de dato: 403, 404, 409, 422, 503. Nunca 401."""
from datetime import date, datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import roles
from security import es_usuario_slep, requiere_pestana, validar_acceso_colegio
from services import proceso_anual_service as svc
from services import proyeccion_service
from services.auditoria_exportacion_service import registrar_exportacion
router = APIRouter(prefix="/proceso-anual", tags=["Proceso anual"])
_guardia = requiere_pestana(roles.TAB_MATRICULAS)
_guardia_central = requiere_pestana(roles.TAB_OFERTA)
def _colegio(usuario: dict, establecimiento_id: Optional[int]) -> int:
    id_est = validar_acceso_colegio(establecimiento_id, usuario)
    if id_est is None:
        raise HTTPException(status_code=422, detail="Indique el establecimiento (establecimiento_id).")
    return int(id_est)
def _exigir_confirmar(usuario: dict) -> None:
    if not roles.puede_confirmar_proceso_anual(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a del colegio o TI pueden modificar y activar el proceso anual.")
def _exigir_sin_alcance(usuario: dict) -> None:
    if usuario.get("alcance_cursos") is not None:
        raise HTTPException(status_code=403, detail="Su perfil esta limitado a sus cursos y no puede acceder a esta informacion.")
def _exigir_nivel_central(usuario: dict) -> None:
    if not (es_usuario_slep(usuario) and roles.puede_ver_oferta_global(usuario.get("rol"))):
        raise HTTPException(status_code=403, detail="El monitoreo del proceso anual es del nivel central.")
class FilaEstructuraIn(BaseModel):
    cod_tipo_ensenanza: int
    cod_grado: int
    letra: str = Field(default="", max_length=5)
    curso_etiqueta: str = Field(min_length=1, max_length=80)
    reconocimiento_oficial: Optional[bool] = None
    rex_reconocimiento_numero: Optional[str] = Field(default=None, max_length=40)
    rex_reconocimiento_fecha: Optional[date] = None
    capacidad_autorizada: Optional[int] = Field(default=None, ge=0, le=100000)
    cupos_ofrecidos: Optional[int] = Field(default=None, ge=0, le=100000)
    observaciones: Optional[str] = Field(default=None, max_length=1000)
class ReasignacionQuitarIn(BaseModel):
    cod_tipo_ensenanza: int
    cod_grado: int
    letra_origen: str = Field(default="", max_length=5)
    letra_destino: str = Field(default="", max_length=5)
    sin_curso: bool = False
    mover_confirmadas: bool = False
class EstructuraIn(BaseModel):
    anio: int
    filas: List[FilaEstructuraIn] = Field(max_length=300)
    confirmar: bool = False
    motivo: Optional[str] = Field(default=None, max_length=600)
    reasignaciones: List[ReasignacionQuitarIn] = Field(default_factory=list, max_length=100)
class AnioIn(BaseModel):
    anio: int
class SaeNoAplicaIn(BaseModel):
    anio: int
    motivo: str = Field(max_length=600)
class ReasignarIn(BaseModel):
    anio: int
    cod_tipo_ensenanza: int
    cod_grado: int
    letra_origen: str = Field(default="", max_length=5)
    letra_destino: str = Field(min_length=1, max_length=5)
    confirmar: bool = False
# ------------------------------------------------------------------ monitoreo SLEP (antes de las rutas con parametros)
@router.get("/monitoreo")
def monitoreo(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia_central)):
    _exigir_nivel_central(usuario)
    return proyeccion_service.monitoreo_slep(anio, establecimiento_id)
@router.get("/monitoreo/exportar")
def exportar_monitoreo(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia_central)):
    _exigir_nivel_central(usuario)
    datos = proyeccion_service.monitoreo_slep(anio, establecimiento_id)
    buffer, cantidad = proyeccion_service.generar_excel_monitoreo(
        datos, {"usuario": usuario.get("sub", ""), "emitido": datetime.now().strftime("%d-%m-%Y %H:%M")})
    registrar_exportacion(usuario, "monitoreo_proceso_anual", "xlsx", establecimiento_id, {"anio": anio}, cantidad)
    return StreamingResponse(
        buffer, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="Proceso_anual_{anio}.xlsx"'})
# ------------------------------------------------------------------ colegio: lectura
@router.get("/estado")
def estado(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    return svc.leer_estado(usuario, anio, _colegio(usuario, establecimiento_id))
@router.get("/propuesta")
def propuesta(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_sin_alcance(usuario)
    return svc.propuesta_estructura(usuario, anio, _colegio(usuario, establecimiento_id))
@router.get("/proyeccion")
def proyeccion(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_sin_alcance(usuario)
    return proyeccion_service.proyeccion_colegio(usuario, anio, _colegio(usuario, establecimiento_id))
@router.get("/alertas")
def alertas(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_sin_alcance(usuario)
    return proyeccion_service.alertas_colegio(usuario, anio, _colegio(usuario, establecimiento_id))
# ------------------------------------------------------------------ colegio: escritura (id_usuario siempre del JWT)
@router.put("/estructura")
def guardar_estructura(datos: EstructuraIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_confirmar(usuario)
    id_est = _colegio(usuario, establecimiento_id)
    return svc.guardar_estructura(usuario, datos.anio, id_est, [f.model_dump(mode="json") for f in datos.filas],
                                  datos.confirmar, datos.motivo, [r.model_dump() for r in datos.reasignaciones])
@router.post("/sae-no-aplica")
def sae_no_aplica(datos: SaeNoAplicaIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_confirmar(usuario)
    return svc.declarar_sae_no_aplica(usuario, datos.anio, _colegio(usuario, establecimiento_id), datos.motivo)
@router.post("/iniciar")
def iniciar(datos: AnioIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_confirmar(usuario)
    return svc.iniciar(usuario, datos.anio, _colegio(usuario, establecimiento_id))
@router.post("/activar")
def activar(datos: AnioIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_confirmar(usuario)
    return svc.activar(usuario, datos.anio, _colegio(usuario, establecimiento_id))
@router.post("/cerrar")
def cerrar(datos: AnioIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    if roles.canonico(usuario.get("rol")) != roles.ADMIN_SLEP:
        raise HTTPException(status_code=403, detail="Solo TI cierra el proceso anual de un colegio.")
    return svc.cerrar(usuario, datos.anio, _colegio(usuario, establecimiento_id))
@router.post("/reasignar")
def reasignar(datos: ReasignarIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_confirmar(usuario)
    _exigir_sin_alcance(usuario)
    return svc.reasignar(usuario, datos.anio, _colegio(usuario, establecimiento_id), datos.cod_tipo_ensenanza, datos.cod_grado,
                         datos.letra_origen, datos.letra_destino, datos.confirmar)
@router.post("/matricula/{id_matricula}/repitente")
def repitente(id_matricula: int, usuario: dict = Depends(_guardia)):
    _exigir_confirmar(usuario)
    _exigir_sin_alcance(usuario)
    return svc.marcar_repitente(usuario, id_matricula)

