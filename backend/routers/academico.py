# routers/academico.py
"""Libro de clases: calendario, régimen, cursos y asignaturas (steering 21).
Guard: pestaña 'academico' (no está en PESTANAS_SIN_ALCANCE: los perfiles acotados por curso la usan y el
servidor filtra por su alcance). El colegio sale del usuario; SLEP indica `establecimiento_id`."""
from datetime import date
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import roles
from security import requiere_pestana, validar_acceso_colegio
from services import asistencia_diaria_service, calendario_service, calificaciones_service, estructura_service
from services.auditoria_exportacion_service import registrar_exportacion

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
    letra: Optional[str] = Field(default=None, max_length=10)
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

# ------------------------------------------------------------------ asistencia diaria (FEAT-002)
class AlumnoAsistenciaIn(BaseModel):
    id_estudiante: int
    estado: str


class AsistenciaDiaIn(BaseModel):
    curso_id: int
    fecha: date
    alumnos: List[AlumnoAsistenciaIn]
    # Firma docente (steering 24). El formato del código se valida en el servicio para no devolverlo en el error.
    firma_via: Optional[Literal["mineduc", "totp_rgm"]] = None
    codigo_firma: Optional[str] = Field(default=None, repr=False)


def _curso_autorizado(id_curso: int, usuario: dict) -> dict:
    """Curso existente (404), de su colegio (403) y dentro de su alcance por curso (403). 503 sin migración."""
    curso = asistencia_diaria_service.obtener_curso(id_curso)
    asistencia_diaria_service.autorizar(usuario, curso)
    return curso


@router.get("/asistencia/dia")
def asistencia_dia(curso_id: int, fecha: date, usuario: dict = Depends(_guardia)):
    """Lista del curso para la fecha, con lo ya guardado y si el perfil puede editarla."""
    curso = _curso_autorizado(curso_id, usuario)
    return asistencia_diaria_service.obtener_dia(curso, fecha, usuario)


@router.put("/asistencia/dia")
def guardar_asistencia_dia(datos: AsistenciaDiaIn, usuario: dict = Depends(_guardia)):
    """Guarda la asistencia del día. El usuario que registra sale siempre del JWT."""
    if not roles.puede_tomar_asistencia(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil solo puede consultar la asistencia, no registrarla.")
    curso = _curso_autorizado(datos.curso_id, usuario)
    firma = None
    if datos.codigo_firma:
        if not datos.firma_via:
            raise HTTPException(status_code=422, detail="Indique la vía de firma.")
        firma = {"via": datos.firma_via, "codigo": datos.codigo_firma}
    lista = [a.model_dump() for a in datos.alumnos]
    if firma:
        return asistencia_diaria_service.guardar_asistencia(curso, datos.fecha, lista, usuario, firma=firma)
    return asistencia_diaria_service.guardar_asistencia(curso, datos.fecha, lista, usuario)


@router.get("/asistencia/grilla")
def asistencia_grilla(curso_id: int, anio: int, mes: int, usuario: dict = Depends(_guardia)):
    curso = _curso_autorizado(curso_id, usuario)
    return asistencia_diaria_service.grilla_mensual(curso, anio, mes)


@router.get("/asistencia/grilla/exportar")
def exportar_asistencia_grilla(
    curso_id: int, anio: int, mes: int, formato: str = Query(default="xlsx", pattern="^(xlsx|csv)$"),
    usuario: dict = Depends(_guardia),
):
    curso = _curso_autorizado(curso_id, usuario)
    grilla = asistencia_diaria_service.grilla_mensual(curso, anio, mes)
    if formato == "csv":
        buffer = asistencia_diaria_service.exportar_grilla_csv(grilla)
        media_type = "text/csv; charset=utf-8"
    else:
        buffer = asistencia_diaria_service.exportar_grilla_excel(grilla)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    registrar_exportacion(
        usuario, "asistencia_grilla", formato, curso["id_establecimiento"],
        {"curso_id": curso_id, "curso": curso["curso_etiqueta"], "anio": anio, "mes": mes}, len(grilla["alumnos"]),
    )
    nombre = f"Asistencia_{curso['curso_clave'].replace(' ', '_')}_{anio}_{mes:02d}.{formato}"
    return StreamingResponse(buffer, media_type=media_type,
                             headers={"Content-Disposition": f'attachment; filename="{nombre}"'})

# ------------------------------------------------------------------ calificaciones históricas (FEAT-003)
@router.get("/estudiantes/{rut}/calificaciones")
def calificaciones_estudiante(
    rut: str, anio: Optional[int] = None, usuario: dict = Depends(requiere_pestana(roles.TAB_ESTUDIANTES)),
):
    """Notas finales por año del alumno. Un acceso acotado por curso solo ve alumnos de sus cursos; un colegio, los suyos."""
    return calificaciones_service.obtener_calificaciones(rut, usuario, anio)
