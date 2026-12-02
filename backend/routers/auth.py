# routers/auth.py
from fastapi import APIRouter, Depends
from security import obtener_usuario_actual
from services import admin_usuarios_service
from pydantic import BaseModel
from typing import Optional
from schemas import LoginRequest

# Importamos la capa de servicio
from services import auth_service

router = APIRouter(tags=["Autenticación"])

# Conservamos el esquema aquí ya que es específico de la ruta
class GoogleLoginRequest(BaseModel):
    token: str
    # El rol ya NO se usa: el login con Google determina el rol por el correo.
    # Se mantiene opcional por retrocompatibilidad con clientes antiguos.
    rol: Optional[str] = None

@router.post("/login")
def login(credenciales: LoginRequest):
    return auth_service.login_tradicional_service(credenciales)

@router.get("/auth/alcance")
def alcance(usuario_actual: dict = Depends(obtener_usuario_actual)):
    """Cursos permitidos del propio usuario ({'cursos': null} = todo su establecimiento).
    Solo sirve para que el selector del wizard filtre; la protección real está en el servidor."""
    return admin_usuarios_service.obtener_cursos_alcance(usuario_actual)


@router.post("/login/google")
def login_google(credenciales: GoogleLoginRequest):
    return auth_service.login_google_service(credenciales)