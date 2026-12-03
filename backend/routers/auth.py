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


@router.get("/auth/mi-perfil")
def mi_perfil(usuario_actual: dict = Depends(obtener_usuario_actual)):
    """Datos del propio usuario para «Mi cuenta»: perfil vigente, establecimiento, cursos y qué puede hacer.
    El rol y el alcance salen de la sesión ya validada contra la BD (security.obtener_usuario_actual)."""
    import roles
    from database import get_db_connection
    from services.seguridad_service import pin_ingreso_obligatorio

    rol = usuario_actual.get("rol")
    nombre, establecimiento = None, None
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT nombre FROM usuario WHERE lower(email_institucional) = lower(%s)", (usuario_actual.get("sub"),))
        fila = cur.fetchone()
        nombre = fila[0] if fila else None
        if usuario_actual.get("id_establecimiento"):
            cur.execute("SELECT rbd, nombre FROM establecimiento WHERE id_establecimiento = %s",
                        (usuario_actual.get("id_establecimiento"),))
            e = cur.fetchone()
            establecimiento = {"rbd": e[0], "nombre": e[1]} if e else None
    finally:
        cur.close()
        conn.close()
    cursos = admin_usuarios_service.obtener_cursos_alcance(usuario_actual).get("cursos")
    return {
        "nombre": nombre,
        "correo": usuario_actual.get("sub"),
        "rol": roles.canonico(rol) or rol,
        "perfil": roles.etiqueta_rol(rol),
        "descripcion": roles.descripcion_rol(rol),
        "alcance": "Todo el SLEP" if roles.es_slep(rol) else ("Sus cursos asignados" if cursos else "Todo su establecimiento"),
        "establecimiento": establecimiento,
        "cursos": cursos,
        "escribe": roles.puede_escribir(rol),
        "pestanas": roles.pestanas_de(rol),
        "pin_requerido": pin_ingreso_obligatorio(),
    }


@router.post("/login/google")
def login_google(credenciales: GoogleLoginRequest):
    return auth_service.login_google_service(credenciales)