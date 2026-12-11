# routers/oferta.py
"""Oferta educativa: reconocimiento oficial, capacidad y cupos por curso (steering 23).
Colegio: Director/a (Colegio) y TI escriben; Visualizador_Colegio lee. Monitoreo: nivel central, solo lectura.
Wizard: conteos y avisos del curso destino, sin datos personales y sin 503."""
from datetime import date, datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import roles
from security import es_usuario_slep, requiere_pestana, validar_acceso_colegio
from services import oferta_service
from services.auditoria_exportacion_service import registrar_exportacion

router = APIRouter(prefix="/oferta", tags=["Oferta educativa"])
_guardia = requiere_pestana(roles.TAB_OFERTA)
_guardia_wizard = requiere_pestana(roles.TAB_MATRICULAS)
_PATRON_SEMAFORO = "^(sin_datos|sin_reconocimiento|sobre_capacidad|en_capacidad|ok)$"


def _colegio(usuario: dict, establecimiento_id: Optional[int]) -> int:
    id_est = validar_acceso_colegio(establecimiento_id, usuario)
    if id_est is None:
        raise HTTPException(status_code=422, detail="Indique el establecimiento (establecimiento_id).")
    return int(id_est)


def _exigir_registrar(usuario: dict) -> None:
    if not roles.puede_registrar_oferta(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo Director/a y TI registran la oferta educativa.")


def _exigir_nivel_central(usuario: dict) -> None:
    if not es_usuario_slep(usuario):
        raise HTTPException(status_code=403, detail="El monitoreo de oferta es del nivel central.")


class FilaOfertaIn(BaseModel):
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


class OfertaIn(BaseModel):
    anio: int
    filas: List[FilaOfertaIn] = Field(max_length=300)


class CopiaIn(BaseModel):
    anio: int


# ------------------------------------------------------------------ monitoreo SLEP
@router.get("/monitoreo")
def ver_monitoreo(
    anio: int, establecimiento_id: Optional[int] = None,
    semaforo: Optional[str] = Query(default=None, pattern=_PATRON_SEMAFORO),
    cod_tipo_ensenanza: Optional[int] = None, usuario: dict = Depends(_guardia),
):
    _exigir_nivel_central(usuario)
    return oferta_service.monitoreo(anio, establecimiento_id, semaforo, cod_tipo_ensenanza)


@router.get("/monitoreo/exportar")
def exportar_monitoreo(
    anio: int, establecimiento_id: Optional[int] = None,
    semaforo: Optional[str] = Query(default=None, pattern=_PATRON_SEMAFORO),
    cod_tipo_ensenanza: Optional[int] = None, usuario: dict = Depends(_guardia),
):
    _exigir_nivel_central(usuario)
    datos = oferta_service.monitoreo(anio, establecimiento_id, semaforo, cod_tipo_ensenanza)
    buffer, cantidad = oferta_service.generar_excel_monitoreo(
        datos, {"usuario": usuario.get("sub", ""), "emitido": datetime.now().strftime("%d-%m-%Y %H:%M")},
    )
    registrar_exportacion(
        usuario, "monitoreo_oferta", "xlsx", establecimiento_id,
        {"anio": anio, "semaforo": semaforo, "cod_tipo_ensenanza": cod_tipo_ensenanza}, cantidad,
    )
    return StreamingResponse(
        buffer, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="Oferta_educativa_{anio}.xlsx"'},
    )


# ------------------------------------------------------------------ wizard
@router.get("/curso-destino")
def curso_destino(anio: int, curso: str = Query(min_length=1, max_length=120),
                  establecimiento_id: Optional[int] = None, cod_tipo_ensenanza: Optional[int] = None,
                  cod_grado: Optional[int] = None, letra: Optional[str] = Query(default=None, max_length=3),
                  usuario: dict = Depends(_guardia_wizard)):
    id_est = _colegio(usuario, establecimiento_id)
    codigo = (cod_tipo_ensenanza, cod_grado, letra) if cod_tipo_ensenanza is not None and cod_grado is not None else None
    return oferta_service.estado_curso_destino(id_est, anio, curso, codigo)


@router.get("/ocupacion")
def ocupacion_por_curso(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia_wizard)):
    """Tabla «Ocupacion por curso» (cupos, matriculados, por confirmar, vacantes). Solo conteos; respeta el alcance por curso."""
    id_est = _colegio(usuario, establecimiento_id)
    return oferta_service.ocupacion_cursos(id_est, anio, usuario)
# ------------------------------------------------------------------ colegio
@router.get("")
def ver_oferta(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    id_est = _colegio(usuario, establecimiento_id)
    return {
        "anio": anio, "id_establecimiento": id_est,
        "puede_escribir": roles.puede_registrar_oferta(usuario.get("rol")),
        "filas": oferta_service.listar_oferta(id_est, anio),
    }


@router.put("")
def guardar_oferta(datos: OfertaIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_registrar(usuario)
    id_est = _colegio(usuario, establecimiento_id)
    return oferta_service.guardar_oferta(id_est, datos.anio, [f.model_dump(mode="json") for f in datos.filas],
                                         usuario.get("id_usuario"))


@router.post("/copiar-anio-anterior")
def copiar_anio_anterior(datos: CopiaIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    _exigir_registrar(usuario)
    id_est = _colegio(usuario, establecimiento_id)
    return oferta_service.copiar_anio_anterior(id_est, datos.anio, usuario.get("id_usuario"))
