# routers/academico.py
"""Libro de clases: calendario, régimen, cursos y asignaturas (steering 21).
Guard: pestaña 'academico' (no está en PESTANAS_SIN_ALCANCE: los perfiles acotados por curso la usan y el
servidor filtra por su alcance). El colegio sale del usuario; SLEP indica `establecimiento_id`."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

import roles
from security import requiere_pestana, validar_acceso_colegio
from services import calendario_service, estructura_service

router = APIRouter(prefix="/academico", tags=["Libro de clases"])

_guardia = requiere_pestana(roles.TAB_ACADEMICO)


def _colegio(usuario: dict, establecimiento_id: Optional[int]) -> int:
    """Establecimiento sobre el que se opera: el del usuario de colegio (403 si pide otro) o el indicado por SLEP."""
    id_est = validar_acceso_colegio(establecimiento_id, usuario)
    if id_est is None:
        raise HTTPException(status_code=422, detail="Indique el establecimiento (establecimiento_id).")
    return int(id_est)


def _exigir_configurar(usuario: dict) -> None:
    if not roles.puede_configurar_calendario(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo Director/a y TI configuran el calendario del colegio.")


class RegimenIn(BaseModel):
    regimen: str
    con_jec: bool = True
    epja: bool = False
    receso_invierno_trimestral: bool = False
    rex_numero: Optional[str] = Field(default=None, max_length=40)


class ModificacionIn(BaseModel):
    anio: int
    fecha: date
    cod_tipo_ensenanza: Optional[int] = None
    cod_grado: Optional[int] = None
    letra: Optional[str] = Field(default=None, max_length=3)
    trabajado: bool
    motivo: Optional[str] = Field(default=None, max_length=500)
    rex_numero: str = Field(min_length=1, max_length=40)
    rex_fecha: Optional[date] = None


class CursoIn(BaseModel):
    jornada: Optional[int] = None
    run_profesor_jefe: Optional[str] = Field(default=None, max_length=20)
    nombre_profesor_jefe: Optional[str] = Field(default=None, max_length=150)


@router.get("/calendario")
def calendario(
    anio: int,
    establecimiento_id: Optional[int] = None,
    cod_tipo_ensenanza: Optional[int] = None,
    cod_grado: Optional[int] = None,
    letra: Optional[str] = None,
    usuario: dict = Depends(_guardia),
):
    """Días no lectivos y especiales del año para el colegio, con sus días trabajados por mes."""
    id_est = _colegio(usuario, establecimiento_id)
    return calendario_service.obtener_calendario(id_est, anio, cod_tipo_ensenanza, cod_grado, letra)


@router.get("/regimen")
def regimen(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    id_est = _colegio(usuario, establecimiento_id)
    return calendario_service.obtener_regimen(id_est, anio)


@router.put("/regimen")
def guardar_regimen(
    anio: int, datos: RegimenIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia),
):
    _exigir_configurar(usuario)
    id_est = _colegio(usuario, establecimiento_id)
    return calendario_service.guardar_regimen(
        id_est, anio, datos.regimen, datos.con_jec, datos.epja, datos.receso_invierno_trimestral,
        datos.rex_numero, usuario.get("id_usuario"),
    )


@router.post("/calendario/modificaciones", status_code=201)
def agregar_modificacion(
    datos: ModificacionIn, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia),
):
    _exigir_configurar(usuario)
    id_est = _colegio(usuario, establecimiento_id)
    return calendario_service.agregar_modificacion(id_est, datos.model_dump(), usuario.get("id_usuario"))


@router.delete("/calendario/modificaciones/{id_modificacion}", status_code=204)
def eliminar_modificacion(id_modificacion: int, usuario: dict = Depends(_guardia)):
    _exigir_configurar(usuario)
    id_est = calendario_service.establecimiento_de_modificacion(id_modificacion)
    validar_acceso_colegio(id_est, usuario)  # 403 si es de otro colegio
    calendario_service.eliminar_modificacion(id_modificacion)


@router.get("/cursos")
def cursos(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(_guardia)):
    """Cursos del colegio. Un acceso acotado por curso (Profesor jefe / Matriculador con cursos) solo ve los suyos."""
    id_est = _colegio(usuario, establecimiento_id)
    return estructura_service.listar_cursos(id_est, anio, usuario.get("alcance_cursos"))


@router.put("/cursos/{id_curso}")
def actualizar_curso(id_curso: int, datos: CursoIn, usuario: dict = Depends(_guardia)):
    """Jornada y profesor jefe del curso. Solo Director/a (su colegio) y TI."""
    _exigir_configurar(usuario)
    id_est = estructura_service.establecimiento_de_curso(id_curso)
    validar_acceso_colegio(id_est, usuario)
    return estructura_service.actualizar_curso(id_curso, datos.model_dump(exclude_unset=True))


@router.get("/asignaturas")
def asignaturas(q: Optional[str] = None, limite: int = Query(default=100, ge=1, le=500), usuario: dict = Depends(_guardia)):
    return estructura_service.listar_asignaturas(q, limite)
