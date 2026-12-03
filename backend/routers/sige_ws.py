# routers/sige_ws.py
"""Integración con el web service SIGE (Mineduc). SOLO TI (admin_slep). Steering 22.
Sin credenciales, toda ruta que llama a SIGE responde 503; /sige/estado responde siempre y nunca devuelve secretos."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

import security
from services.sige_ws import servicio
from services.sige_ws.errores import (
    EnvioNoPermitido, FechaFueraDeMesEnCurso, SigeHttp, SigeNegocio, SigeNoConfigurado, SigeRed,
    SigeRespuestaInvalida, SigeSemillaCaducada,
)

router = APIRouter(prefix="/sige", tags=["Integración SIGE"], dependencies=[Depends(security.requiere_ti)])

MENSAJE_NO_CONFIGURADO = "Integración SIGE no configurada."


def _ejecutar(fn, *args, **kwargs):
    """Llama al caso de uso y traduce los errores tipados a HTTP."""
    try:
        return fn(*args, **kwargs)
    except SigeNoConfigurado:
        raise HTTPException(status_code=503, detail=MENSAJE_NO_CONFIGURADO)
    except (EnvioNoPermitido, FechaFueraDeMesEnCurso) as e:
        raise HTTPException(status_code=422, detail=str(e))
    except SigeNegocio as e:
        raise HTTPException(status_code=422, detail=f"{e.glosa} (código {e.codigo})")
    except SigeSemillaCaducada as e:
        raise HTTPException(status_code=502, detail=str(e))
    except (SigeRed, SigeHttp, SigeRespuestaInvalida) as e:
        raise HTTPException(status_code=502, detail=f"Error al comunicarse con SIGE: {e}")


class ValidarAlumnoIn(BaseModel):
    run: str = Field(min_length=3, max_length=15)
    nombres: Optional[str] = Field(default=None, max_length=120)
    apellido_paterno: Optional[str] = Field(default=None, max_length=80)
    apellido_materno: Optional[str] = Field(default=None, max_length=80)


class EnviarAsistenciaIn(BaseModel):
    fecha: date
    id_curso: Optional[int] = Field(default=None, ge=1)
    establecimiento_id: Optional[int] = Field(default=None, ge=1)


class TipoEnsenanzaIn(BaseModel):
    establecimiento_id: int = Field(ge=1)
    anio: int = Field(ge=2000, le=2100)
    cod_tipo_ensenanza: int = Field(ge=1)
    numero_autorizacion: int = Field(ge=1)
    fecha_autorizacion: date
    tiene_centro_padres: bool = False
    tiene_personalidad_juridica: bool = False
    numero_grupos_diferenciales: int = Field(default=0, ge=0)
    inicio_manana: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}:\d{2}$")
    termino_manana: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}:\d{2}$")
    inicio_tarde: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}:\d{2}$")
    termino_tarde: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}:\d{2}$")
    dry_run: bool = True


class CursosIn(BaseModel):
    establecimiento_id: int = Field(ge=1)
    anio: int = Field(ge=2000, le=2100)
    id_curso: Optional[int] = Field(default=None, ge=1)
    dry_run: bool = True


@router.get("/estado")
def estado(usuario: dict = Depends(security.requiere_ti)):
    return servicio.estado()


@router.post("/probar-semilla")
def probar_semilla(usuario: dict = Depends(security.requiere_ti)):
    return _ejecutar(servicio.probar_semilla)


@router.post("/validar-alumno")
def validar_alumno(datos: ValidarAlumnoIn, usuario: dict = Depends(security.requiere_ti)):
    return _ejecutar(servicio.validar_alumno, datos.run, datos.nombres, datos.apellido_paterno, datos.apellido_materno)


@router.post("/asistencia/enviar")
def enviar_asistencia(datos: EnviarAsistenciaIn, usuario: dict = Depends(security.requiere_ti)):
    # id_usuario sale siempre del JWT (usuario), nunca del cuerpo.
    return _ejecutar(servicio.enviar_asistencia, usuario, datos.fecha, datos.id_curso, datos.establecimiento_id)


@router.get("/asistencia/reporte/{id_envio}")
def reporte_asistencia(id_envio: int, usuario: dict = Depends(security.requiere_ti)):
    return _ejecutar(servicio.consultar_reporte, id_envio)


@router.get("/bitacora")
def bitacora(
    establecimiento_id: Optional[int] = Query(default=None, ge=1),
    desde: Optional[date] = None,
    hasta: Optional[date] = None,
    limit: int = Query(default=50, ge=1, le=200),
    usuario: dict = Depends(security.requiere_ti),
):
    return _ejecutar(servicio.listar_bitacora, establecimiento_id, desde, hasta, limit)


@router.post("/tipos-ensenanza/enviar")
def enviar_tipo_ensenanza(datos: TipoEnsenanzaIn, usuario: dict = Depends(security.requiere_ti)):
    cuerpo = datos.model_dump() if hasattr(datos, "model_dump") else datos.dict()
    dry_run = cuerpo.pop("dry_run")
    cuerpo["id_establecimiento"] = cuerpo.pop("establecimiento_id")
    return _ejecutar(servicio.enviar_tipo_ensenanza, usuario, cuerpo, dry_run)


@router.post("/cursos/enviar")
def enviar_cursos(datos: CursosIn, usuario: dict = Depends(security.requiere_ti)):
    return _ejecutar(servicio.enviar_cursos, usuario, datos.establecimiento_id, datos.anio, datos.id_curso, datos.dry_run)
