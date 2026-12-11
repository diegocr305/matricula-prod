# routers/dashboard.py
from fastapi import APIRouter, Depends, HTTPException
from typing import Optional
from security import obtener_usuario_actual, validar_acceso_colegio, requiere_pestana, requiere_panel_reducido
import roles

# Importamos la capa de servicio
from services import dashboard_service, proyeccion_service
from catalogo_ensenanza import codigos_grupo_nivel

router = APIRouter(prefix="/dashboard", tags=["Dashboard y Reportes"])

@router.get("/estadisticas")
def obtener_estadisticas_dashboard(
    establecimiento_id: Optional[int] = None, 
    anio: Optional[int] = None, 
    nivel: Optional[str] = None,
    usuario_actual: dict = Depends(requiere_pestana(roles.TAB_PANEL))
):
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)

    return dashboard_service.obtener_estadisticas_dashboard_db(establecimiento_id, anio, nivel)


@router.get("/proyeccion")
def obtener_proyeccion(
    anio: int,
    establecimiento_id: Optional[int] = None,
    nivel: Optional[str] = None,
    usuario_actual: dict = Depends(requiere_pestana(roles.TAB_PANEL))
):
    """Cuadro «Proyeccion {anio}» del Panel de Control: proyectados, matriculados, por confirmar, nuevos SAE sin matricular,
    capacidad, vacantes y los porcentajes de avance y ocupacion, con desglose por nivel. Solo conteos (sin datos personales).
    Un colegio ve el suyo; el nivel central, sin colegio, ve la suma de todos. Un perfil acotado por curso recibe 403."""
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)
    codigos = codigos_grupo_nivel(nivel)
    if establecimiento_id is None:
        return proyeccion_service.cuadro_slep(usuario_actual, anio, codigos)
    return proyeccion_service.cuadro_colegio(usuario_actual, anio, establecimiento_id, codigos)


@router.get("/calidad-dato")
def obtener_calidad_dato(
    establecimiento_id: Optional[int] = None,
    anio: Optional[int] = None,
    usuario_actual: dict = Depends(requiere_pestana(roles.TAB_PANEL))
):
    """Semáforo de calidad del dato por establecimiento (% dirección geolocalizable
    y % apoderado cargado). SLEP ve todos; Colegio solo el suyo."""
    if not roles.es_slep(usuario_actual.get("rol")):
        establecimiento_id = usuario_actual.get("id_establecimiento")
    return dashboard_service.obtener_calidad_dato_por_establecimiento_db(establecimiento_id, anio)


@router.get("/muestra-geo")
def obtener_muestra_geo(
    establecimiento_id: Optional[int] = None,
    limite: int = 15,
    usuario_actual: dict = Depends(requiere_pestana(roles.TAB_PANEL))
):
    """Muestra de direcciones reales anonimizadas para el mapa de ejemplo (legado:
    geocodifica al vuelo en el cliente). Se mantiene por compatibilidad."""
    if not roles.es_slep(usuario_actual.get("rol")):
        establecimiento_id = usuario_actual.get("id_establecimiento")
    limite = max(1, min(limite, 30))
    return dashboard_service.obtener_muestra_geo_db(establecimiento_id, limite)


@router.get("/puntos-geo")
def obtener_puntos_geo(
    establecimiento_id: Optional[int] = None,
    anio: Optional[int] = None,
    usuario_actual: dict = Depends(requiere_pestana(roles.TAB_PANEL))
):
    """Puntos del mapa con coordenadas YA guardadas (las calcula el worker por detrás).
    El mapa solo las lee: instantáneo, sin geocodificar en el navegador ni límite OSM."""
    if not roles.es_slep(usuario_actual.get("rol")):
        establecimiento_id = usuario_actual.get("id_establecimiento")
    return dashboard_service.obtener_puntos_geo_db(establecimiento_id, anio)

@router.get("/panel-reducido")
def obtener_panel_reducido(
    establecimiento_id: Optional[int] = None,
    anio: Optional[int] = None,
    usuario_actual: dict = Depends(requiere_panel_reducido)
):
    """Panel reducido (Matriculador / Docente_Jefe): avance de renovación y semáforo de calidad
    del dato por curso. El establecimiento sale del usuario y los cursos de su alcance (releído de
    la BD en cada request); nunca del cliente."""
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)
    if establecimiento_id is None:
        raise HTTPException(status_code=400, detail="Indique el establecimiento a consultar.")
    return dashboard_service.obtener_panel_reducido_db(
        establecimiento_id, usuario_actual.get("alcance_cursos"), anio
    )