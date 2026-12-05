"""Reglas puras de las solicitudes de acceso del Director/a a UATP (steering 20). Sin BD.
Espejo de la tabla de funciones: frontend-matriculas/src/config/solicitudAcceso.ts.
Errores de dato: HTTPException 422 (nunca 401)."""
from typing import Iterable, Optional
from fastapi import HTTPException
import roles
from reglas_proceso_anual import MOTIVO_MAX, MOTIVO_MIN
from services import admin_usuarios_service as usuarios

MAX_PERSONAS = 20
NOMBRE_MIN, NOMBRE_MAX = 3, 160
OBSERVACION_MAX = 500
ROLES_SOLICITABLES = [roles.MATRICULADOR, roles.DOCENTE_JEFE, roles.VISUALIZADOR_COLEGIO]

# clave -> etiqueta, perfil por defecto, si exige cursos y si los acepta
FUNCIONES = {
    "encargado_sae": {"etiqueta": "Encargado/a SAE del establecimiento", "rol": roles.MATRICULADOR, "exige_cursos": False, "acepta_cursos": False},
    "encargado_matricula": {"etiqueta": "Encargado/a de matrícula", "rol": roles.MATRICULADOR, "exige_cursos": False, "acepta_cursos": True},
    "profesor_jefe": {"etiqueta": "Profesor/a jefe", "rol": roles.DOCENTE_JEFE, "exige_cursos": True, "acepta_cursos": True},
    "inspectoria": {"etiqueta": "Inspectoría", "rol": roles.VISUALIZADOR_COLEGIO, "exige_cursos": False, "acepta_cursos": False},
    "solo_consulta": {"etiqueta": "Solo consulta", "rol": roles.VISUALIZADOR_COLEGIO, "exige_cursos": False, "acepta_cursos": False},
    "otra": {"etiqueta": "Otra función", "rol": roles.VISUALIZADOR_COLEGIO, "exige_cursos": False, "acepta_cursos": False},
}


def rol_por_defecto(funcion: str) -> str:
    return FUNCIONES[funcion]["rol"]


def _error(detalle: str) -> HTTPException:
    return HTTPException(status_code=422, detail=detalle)


def _normalizar_cursos(cursos) -> list:
    salida, vistos = [], set()
    for c in cursos or []:
        try:
            anio, texto = int(c["anio"]), str(c["curso"]).strip()
        except (KeyError, TypeError, ValueError):
            raise _error("Cada curso debe indicar año y nombre.")
        if not texto:
            raise _error("Hay un curso vacío en la solicitud.")
        if (anio, texto) not in vistos:
            vistos.add((anio, texto))
            salida.append({"anio": anio, "curso": texto})
    return salida


def validar_persona(dato: dict) -> dict:
    """Devuelve la persona normalizada {nombre, correo, funcion, rol, cursos, observacion}; 422 si no cumple."""
    dato = dato or {}
    nombre = " ".join(str(dato.get("nombre") or "").split())
    if not (NOMBRE_MIN <= len(nombre) <= NOMBRE_MAX):
        raise _error(f"El nombre debe tener entre {NOMBRE_MIN} y {NOMBRE_MAX} caracteres.")
    correo = usuarios.normalizar_correo(dato.get("correo"))
    funcion = str(dato.get("funcion") or "").strip()
    if funcion not in FUNCIONES:
        raise _error("La función indicada no es válida.")
    pedido = dato.get("rol")
    if pedido in (None, ""):
        rol = rol_por_defecto(funcion)
    else:
        rol = roles.canonico(pedido)
        if rol == roles.COLEGIO:
            raise _error("Un Director/a nuevo no se solicita por este formulario: pídalo a UATP por correo.")
        if rol not in ROLES_SOLICITABLES:
            raise _error("El perfil debe ser Matriculador, Profesor jefe o Visualizador del colegio.")
    cursos = _normalizar_cursos(dato.get("cursos"))
    usuarios.validar_cursos_para_rol(rol, cursos)
    observacion = " ".join(str(dato.get("observacion") or "").split())
    if len(observacion) > OBSERVACION_MAX:
        raise _error(f"La observación admite hasta {OBSERVACION_MAX} caracteres.")
    return {"nombre": nombre, "correo": correo, "funcion": funcion, "rol": rol, "cursos": cursos,
            "observacion": observacion or None}


def validar_personas(personas: Optional[Iterable]) -> list:
    """Valida el envío completo: 1 a 20 personas, sin correos repetidos."""
    personas = list(personas or [])
    if not personas:
        raise _error("Agregue al menos una persona a la solicitud.")
    if len(personas) > MAX_PERSONAS:
        raise _error(f"Una solicitud admite hasta {MAX_PERSONAS} personas.")
    salida, vistos = [], set()
    for p in personas:
        persona = validar_persona(p)
        if persona["correo"] in vistos:
            raise _error(f"El correo {persona['correo']} está repetido en la solicitud.")
        vistos.add(persona["correo"])
        salida.append(persona)
    return salida


def validar_motivo(motivo) -> str:
    texto = " ".join(str(motivo or "").split())
    if not (MOTIVO_MIN <= len(texto) <= MOTIVO_MAX):
        raise _error(f"El motivo debe tener entre {MOTIVO_MIN} y {MOTIVO_MAX} caracteres.")
    return texto


def validar_rol_aprobacion(rol) -> Optional[str]:
    """Perfil que UATP o TI pueden fijar al aprobar (opcional); 422 si no es uno de los tres permitidos."""
    if rol in (None, ""):
        return None
    canonico = roles.canonico(rol)
    if canonico not in ROLES_SOLICITABLES:
        raise _error("El perfil debe ser Matriculador, Profesor jefe o Visualizador del colegio.")
    return canonico
