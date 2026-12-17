# routers/sae.py
"""Lista de resultados SAE (steering 27). El actor sale siempre del JWT.
Errores de dato: 403/404/409/422/503, nunca 401 (el frontend cierra sesion ante un 401)."""
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile

from pydantic import BaseModel
import roles
from security import obtener_usuario_actual, requiere_pestana, verificar_escritura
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

class ExcepcionIn(BaseModel):
    run: str
    anio: int
    motivo: str
    establecimiento_id: Optional[int] = None
    nombre_alumno: Optional[str] = None
    cod_tipo_ensenanza: Optional[int] = None
    cod_grado: Optional[int] = None


class MotivoIn(BaseModel):
    motivo: str


@router.get("/nuevos-por-matricular")
def nuevos_por_matricular(anio: int, establecimiento_id: Optional[int] = None, cod_tipo_ensenanza: Optional[int] = None,
                          cod_grado: Optional[int] = None, usuario: dict = Depends(requiere_pestana(roles.TAB_MATRICULAS))):
    """Nuevos SAE sin matricula del anio (Admision Escolar). Conteo para quien ve el resumen SAE; lista nominal (sin contactos)
    solo para quien ve los nuevos pendientes. Con tipo y grado filtra al grado del curso."""
    from services import proyeccion_service
    id_est = servicio._colegio_efectivo(usuario, establecimiento_id)
    return proyeccion_service.nuevos_sae_por_matricular(usuario, anio, id_est, cod_tipo_ensenanza, cod_grado)


@router.get("/declaraciones-admision")
def declaraciones_admision(anio: int, usuario: dict = Depends(obtener_usuario_actual)):
    "Monitoreo del nivel central: declaraciones de admision por colegio y opcion (sin datos personales)."
    return servicio.resumen_declaraciones_admision(usuario, anio)


@router.get("/evaluar")
def evaluar(rut: str, anio: int, establecimiento_id: Optional[int] = None, cod_grado: Optional[int] = None,
            cod_tipo_ensenanza: Optional[int] = None, validar_nivel: bool = False,
            usuario: dict = Depends(requiere_pestana(roles.TAB_MATRICULAS))):
    """Decision de las reglas SAE para un RUN (sin contactos). Sin lista cargada: accion permitir + lista_cargada false."""
    return servicio.evaluar_por_rut(usuario, rut, anio, establecimiento_id, cod_grado, cod_tipo_ensenanza, validar_nivel)


@router.get("/precarga")
def precarga(rut: str, anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(verificar_escritura)):
    return servicio.precarga(usuario, rut, anio, establecimiento_id)


@router.post("/excepciones")
def crear_excepcion(datos: ExcepcionIn, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.crear_excepcion(usuario, datos.run, datos.anio, datos.motivo, datos.establecimiento_id, datos.nombre_alumno,
                                    datos.cod_tipo_ensenanza, datos.cod_grado)


@router.get("/excepciones")
def listar_excepciones(anio: int, establecimiento_id: Optional[int] = None, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.listar_excepciones(usuario, anio, establecimiento_id)


@router.post("/excepciones/{id_excepcion}/aprobar")
def aprobar_excepcion(id_excepcion: int, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.aprobar_excepcion(id_excepcion, usuario)


@router.post("/excepciones/{id_excepcion}/rechazar")
def rechazar_excepcion(id_excepcion: int, datos: MotivoIn, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.rechazar_excepcion(id_excepcion, usuario, datos.motivo)


@router.post("/matricula/{id_matricula}/no-renueva")
def no_renueva(id_matricula: int, usuario: dict = Depends(obtener_usuario_actual)):
    return servicio.marcar_no_renueva(id_matricula, usuario)
