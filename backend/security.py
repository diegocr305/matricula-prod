from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from passlib.context import CryptContext
from typing import Optional
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer
from config import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES
import roles as roles_catalogo
from alcance_cursos import cargar_alcance

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login", auto_error=False)

def verificar_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def obtener_password_hash(password):
    return pwd_context.hash(password)

def crear_token_acceso(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    # Segundo factor: el token del login (Google/contraseña) nace SIN PIN verificado ("mfa": False).
    # Solo /seguridad/* lo acepta; tras aceptar el aviso y verificar el PIN se emite uno con mfa=True.
    to_encode.setdefault("mfa", False)
    expire = datetime.now(timezone.utc) + (expires_delta if expires_delta else timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def obtener_usuario_actual(
    token_header: Optional[str] = Depends(oauth2_scheme),
    token_query: Optional[str] = Query(None, alias="token")
):
    token = token_header or token_query
    credenciales_excepcion = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o expirado.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = _decodificar_token(token, credenciales_excepcion)
    if payload.get("mfa") is not True:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="PIN_REQUERIDO: acepte el aviso de privacidad y verifique su PIN.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _aplicar_vigencia_y_alcance(payload)


def _aplicar_vigencia_y_alcance(payload: dict) -> dict:
    """Para roles de colegio lee de la BD (caché 30 s) si el acceso sigue vigente y su alcance por curso.

    - Acceso existente e inactivo -> 403 (desactivar surte efecto sin esperar a que expire el JWT).
    - Sin fila en acceso_establecimiento (usuarios legados) -> sin restricción.
    - El resultado queda en payload["alcance_cursos"]: None (todo el colegio) o frozenset((anio, clave)).
    Los roles SLEP no consultan nada. El alcance nunca viene del cliente ni del JWT."""
    payload.pop("alcance_cursos", None)  # nunca confiar en un valor que venga en el token
    rol = payload.get("rol")
    id_est = payload.get("id_establecimiento")
    if roles_catalogo.es_slep(rol) or not id_est:
        payload["alcance_cursos"] = None
        return payload
    estado = cargar_alcance(payload.get("sub"), id_est, rol_token=rol)
    if estado["existe"] and not estado["activo"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tu acceso fue desactivado. Solicítalo a UATP.",
        )
    if estado["existe"] and estado.get("rol"):
        payload["rol"] = estado["rol"]  # el rol vigente en la BD manda sobre el del JWT (las bajas de rol rigen al instante)
    payload["alcance_cursos"] = estado["alcance"]
    return payload


def rechazar_si_acotado(usuario_actual: dict) -> None:
    """403 para perfiles limitados por curso: no acceden a agregados globales, auditoría, carga SIGE ni administración."""
    if usuario_actual.get("alcance_cursos") is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Su perfil está limitado a sus cursos y no puede acceder a este módulo.",
        )


def requiere_gestion_accesos(usuario_actual: dict = Depends(obtener_usuario_actual)):
    """Solo TI (admin_slep) y UATP administran accesos de colegio."""
    rechazar_si_acotado(usuario_actual)
    if not roles_catalogo.puede_gestionar_accesos_colegio(usuario_actual.get("rol")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Su perfil no puede administrar accesos de usuarios.",
        )
    return usuario_actual


def requiere_ti(usuario_actual: dict = Depends(obtener_usuario_actual)):
    """Solo Informática (admin_slep)."""
    rechazar_si_acotado(usuario_actual)
    if not roles_catalogo.puede_gestionar_usuarios_slep(usuario_actual.get("rol")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta acción es exclusiva de Informática.",
        )
    return usuario_actual


def _decodificar_token(token, excepcion):
    if not token:
        raise excepcion
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise excepcion
    if payload.get("sub") is None:
        raise excepcion
    return payload


def obtener_usuario_pre_pin(
    token_header: Optional[str] = Depends(oauth2_scheme),
    token_query: Optional[str] = Query(None, alias="token")
):
    """Acepta el token del login aunque aún no tenga el PIN verificado (solo para /seguridad/*)."""
    return _decodificar_token(token_header or token_query, HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido o expirado.",
        headers={"WWW-Authenticate": "Bearer"}))


def verificar_escritura(usuario_actual: dict = Depends(obtener_usuario_actual)):
    """
    Guardián que bloquea peticiones POST, PUT y DELETE para perfiles visualizadores.
    Delega en el catálogo central de roles (roles.py).
    """
    if not roles_catalogo.puede_escribir(usuario_actual.get("rol")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Modo Visualizador: Su perfil no tiene permisos para realizar modificaciones en el sistema."
        )
    return usuario_actual


def es_usuario_slep(usuario_actual: dict) -> bool:
    """Retorna True si el usuario tiene rol institucional de nivel central (SLEP / admin)."""
    if not usuario_actual:
        return False
    return roles_catalogo.es_slep(usuario_actual.get("rol"))


def es_usuario_colegio(usuario_actual: dict) -> bool:
    """Retorna True si el usuario pertenece a un establecimiento educacional."""
    return not es_usuario_slep(usuario_actual)


def validar_acceso_colegio(id_establecimiento: Optional[int], usuario_actual: dict) -> Optional[int]:
    """
    Valida y restringe el establecimiento según el rol del usuario:
    - Para cualquier perfil de Colegio (Colegio, COLEGIO, Director, Visualizador_Colegio):
      fuerza y garantiza que solo opere en su propio colegio asignado. Si intenta solicitar otro, bloquea.
    - Para perfil SLEP / Admin: permite consultar cualquier establecimiento o None (vista global).
    """
    if not usuario_actual:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sesión no válida.")

    if not es_usuario_slep(usuario_actual):
        id_est_user = usuario_actual.get("id_establecimiento")
        if not id_est_user:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Su usuario de colegio no tiene un establecimiento asignado."
            )
        # Si solicitó un ID específico y no coincide con el asignado, bloquear
        if id_establecimiento is not None and int(id_establecimiento) != int(id_est_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Acceso denegado: No tiene permisos para consultar o modificar datos de otro establecimiento."
            )
        return int(id_est_user)

    return id_establecimiento


def verificar_acceso_estudiante_db(rut: str, usuario_actual: dict, cur) -> bool:
    """
    Verifica si un usuario de colegio tiene derecho a acceder a la ficha o documentos de un estudiante.
    - Administradores SLEP tienen acceso irrestricto.
    - Usuarios de colegio con establecimiento asignado tienen acceso para consultar estudiantes de su establecimiento,
      postulantes nuevos sin matrícula y tramitar matrículas/traslados inter-escolares dentro del SLEP.
    """
    if es_usuario_slep(usuario_actual):
        return True

    id_est_user = usuario_actual.get("id_establecimiento")
    if not id_est_user:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuario sin establecimiento asignado.")

    return True


PESTANAS_SIN_ALCANCE = frozenset({
    roles_catalogo.TAB_PANEL, roles_catalogo.TAB_ASISTENCIA,
    roles_catalogo.TAB_AUDITORIA, roles_catalogo.TAB_USUARIOS,
    roles_catalogo.TAB_OFERTA, roles_catalogo.TAB_SEGUIMIENTO,
})


def requiere_panel_reducido(usuario_actual: dict = Depends(obtener_usuario_actual)):
    """Datos del Panel REDUCIDO (renovación y semáforo por curso). Los ven los perfiles con Panel
    completo y los que solo tienen el panel reducido (Matriculador / Docente_Jefe). A diferencia de
    requiere_pestana(TAB_PANEL), NO rechaza a los acotados por curso: los endpoints que lo usan
    deben filtrar SIEMPRE por usuario_actual["alcance_cursos"]."""
    rol = usuario_actual.get("rol")
    if not (roles_catalogo.puede_ver_pestana(rol, roles_catalogo.TAB_PANEL)
            or roles_catalogo.puede_ver_pestana(rol, roles_catalogo.TAB_PANEL_REDUCIDO)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Su perfil no tiene acceso a este módulo del sistema."
        )
    return usuario_actual
def requiere_pestana(pestana: str):
    """
    Fábrica de dependencias FastAPI que bloquea el acceso a un endpoint si el rol
    del usuario no tiene habilitada la pestaña/panel indicada en el catálogo (roles.py).

    Uso:
        @router.get("/estadisticas")
        def ...(usuario_actual: dict = Depends(requiere_pestana(roles.TAB_PANEL))):
    """
    def _dep(usuario_actual: dict = Depends(obtener_usuario_actual)):
        if pestana in PESTANAS_SIN_ALCANCE:
            rechazar_si_acotado(usuario_actual)
        if not roles_catalogo.puede_ver_pestana(usuario_actual.get("rol"), pestana):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Su perfil no tiene acceso a este módulo del sistema."
            )
        return usuario_actual
    return _dep
