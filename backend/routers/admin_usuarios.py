# routers/admin_usuarios.py
"""Administración de usuarios y perfiles (módulo «Usuarios y perfiles»).

- Accesos de colegio, cursos, catálogo e historial: TI (admin_slep) y UATP (requiere_gestion_accesos).
- Usuarios de nivel central y diagnóstico de correo: solo TI (requiere_ti).
El actor sale siempre de la sesión (JWT); nunca del cuerpo de la petición.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from security import requiere_gestion_accesos, requiere_ti
from services import admin_usuarios_service as svc
from services import carga_accesos_service as carga_accesos
from services import email_service
from services.estado_correo import estado_correo_actual

router = APIRouter(prefix="/admin", tags=["Usuarios y perfiles"])


class CursoIn(BaseModel):
    anio: int
    curso: str = Field(min_length=1, max_length=80)


class AccesoCrear(BaseModel):
    correo: str
    id_establecimiento: int
    rol: str
    es_principal: bool = False
    cursos: List[CursoIn] = []


class AccesoActualizar(BaseModel):
    rol: Optional[str] = None
    es_principal: Optional[bool] = None
    cursos: Optional[List[CursoIn]] = None  # reemplaza los cursos de los años incluidos
    anios_vaciar: List[int] = []            # años cuyos cursos se quitan por completo


class EstadoIn(BaseModel):
    activo: bool


class UsuarioSlepCrear(BaseModel):
    correo: str
    nombre: str
    rol: str


class UsuarioSlepActualizar(BaseModel):
    nombre: Optional[str] = None
    rol: Optional[str] = None


class CorreoPruebaIn(BaseModel):
    destino: Optional[str] = None


def _dump(modelo: BaseModel) -> dict:
    return modelo.model_dump() if hasattr(modelo, "model_dump") else modelo.dict()


@router.get("/catalogo")
def catalogo(usuario_actual: dict = Depends(requiere_gestion_accesos)):
    return svc.obtener_catalogo(usuario_actual)


# ----------------------------- Accesos de colegio ---------------------------
@router.get("/accesos")
def listar_accesos(
    id_establecimiento: Optional[int] = None,
    rol: Optional[str] = None,
    activo: Optional[bool] = None,
    q: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    usuario_actual: dict = Depends(requiere_gestion_accesos),
):
    return svc.listar_accesos(id_establecimiento, rol, activo, q, page, page_size)


@router.post("/accesos")
def crear_acceso(payload: AccesoCrear, usuario_actual: dict = Depends(requiere_gestion_accesos)):
    return svc.crear_acceso(usuario_actual, _dump(payload))


@router.get("/accesos/plantilla")
def plantilla_accesos(usuario_actual: dict = Depends(requiere_gestion_accesos)):
    """Plantilla Excel para la carga masiva (incluye instrucciones, perfiles y RBD válidos)."""
    contenido = carga_accesos.generar_plantilla(usuario_actual)
    return Response(
        content=contenido,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="plantilla_accesos_colegio.xlsx"'},
    )


@router.post("/accesos/carga-masiva")
async def carga_masiva_accesos(
    archivo: UploadFile = File(...),
    aplicar: bool = Query(False, description="false = solo vista previa (no escribe)"),
    usuario_actual: dict = Depends(requiere_gestion_accesos),
):
    contenido = await archivo.read()
    if len(contenido) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="El archivo supera 2 MB.")
    return carga_accesos.procesar(usuario_actual, contenido, archivo.filename, aplicar)


@router.put("/accesos/{id_acceso}")
def actualizar_acceso(id_acceso: int, payload: AccesoActualizar, usuario_actual: dict = Depends(requiere_gestion_accesos)):
    return svc.actualizar_acceso(usuario_actual, id_acceso, _dump(payload))


@router.post("/accesos/{id_acceso}/estado")
def estado_acceso(id_acceso: int, payload: EstadoIn, usuario_actual: dict = Depends(requiere_gestion_accesos)):
    return svc.cambiar_estado_acceso(usuario_actual, id_acceso, payload.activo)


@router.get("/cursos")
def cursos(id_establecimiento: int, anio: int, usuario_actual: dict = Depends(requiere_gestion_accesos)):
    return svc.listar_cursos(id_establecimiento, anio)


@router.get("/historial")
def historial(correo: str, usuario_actual: dict = Depends(requiere_gestion_accesos)):
    return svc.obtener_historial(correo)


# ----------------------------- Usuarios SLEP (solo TI) ----------------------
@router.get("/usuarios-slep")
def listar_usuarios_slep(q: Optional[str] = None, usuario_actual: dict = Depends(requiere_ti)):
    return svc.listar_usuarios_slep(q)


@router.post("/usuarios-slep")
def crear_usuario_slep(payload: UsuarioSlepCrear, usuario_actual: dict = Depends(requiere_ti)):
    return svc.crear_usuario_slep(usuario_actual, _dump(payload))


@router.put("/usuarios-slep/{id_usuario}")
def actualizar_usuario_slep(id_usuario: int, payload: UsuarioSlepActualizar, usuario_actual: dict = Depends(requiere_ti)):
    return svc.actualizar_usuario_slep(usuario_actual, id_usuario, _dump(payload))


@router.post("/usuarios-slep/{id_usuario}/estado")
def estado_usuario_slep(id_usuario: int, payload: EstadoIn, usuario_actual: dict = Depends(requiere_ti)):
    return svc.cambiar_estado_usuario_slep(usuario_actual, id_usuario, payload.activo)


# ----------------------------- Correo (solo TI) -----------------------------
@router.get("/estado-correo")
def estado_correo(usuario_actual: dict = Depends(requiere_ti)):
    """Diagnóstico de la configuración de correo. Nunca incluye la contraseña."""
    return estado_correo_actual()


@router.post("/correo-prueba")
def correo_prueba(payload: CorreoPruebaIn, usuario_actual: dict = Depends(requiere_ti)):
    destino = svc.normalizar_correo(payload.destino or usuario_actual.get("sub"))
    ok, mensaje = email_service.enviar_correo_prueba(destino)
    return {"ok": ok, "mensaje": mensaje, "destino": destino}
