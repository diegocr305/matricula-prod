# services/sige_ws/codigos.py
"""Tablas de códigos de respuesta del web service SIGE (Especificaciones WS SIGE, Mineduc 2017)."""
from enum import IntEnum


class ExisteFichaAlumno(IntEnum):
    """getValidación: valor de ExisteFichaAlumno (pág. 9)."""
    OK = 1
    IDENTIFICACION_NO_CORRESPONDE = 2
    NO_OPERATIVO = 3
    SIN_FICHA = 4
    RUN_INVALIDO = 5
    SEMILLA_INVALIDA = 6
    ERROR_INTERNO = 7


class RespuestaOperacion(IntEnum):
    """addTipoEnsenanza, addCurso y addAsistencia comparten la misma tabla (págs. 13, 17 y 20)."""
    OK = 1
    ERROR_NEGOCIO = 2
    RBD_SIN_SERVICIO = 3
    CONVENIO_SIN_RBD = 4
    SERVICIO_NO_DISPONIBLE = 5
    SEMILLA_INVALIDA = 6
    ERROR_INTERNO = 7


class EstadoReporteAsistencia(IntEnum):
    """getReporteEnvioAsistencia: CodigoRespuestaReporteEnvioAsistencia (pág. 23)."""
    PROCESADA_OK = 1
    PROCESADA_CON_OBSERVACIONES = 2
    PROCESADA_CON_ERRORES = 3
    AUN_NO_PROCESADA = 4
    PARAMETROS_NO_CORRESPONDEN = 5
    RBD_SIN_SERVICIO = 6
    CONVENIO_SIN_RBD = 7
    SERVICIO_NO_DISPONIBLE = 8
    SEMILLA_INVALIDA = 9
    ERROR_INTERNO = 10


GLOSAS = {
    "valida_alumno": {
        1: "El RUN tiene ficha SIGE y la identificación proporcionada es correcta.",
        2: "El RUN tiene ficha SIGE, pero la identificación proporcionada no corresponde a la registrada.",
        3: "Este código de retorno no está operativo por el momento.",
        4: "El RUN no tiene ficha SIGE.",
        5: "El RUN de entrada no es válido.",
        6: "Semilla de operación no válida o caducada (renovar semilla).",
        7: "Error interno del servicio.",
    },
    "operacion": {
        1: "Operación ejecutada exitosamente.",
        2: "Error(es) de validación de negocio.",
        3: "El RBD no tiene servicio disponible.",
        4: "El convenio no tiene asociado el RBD.",
        5: "Servicio no disponible.",
        6: "Semilla de operación no válida o caducada (renovar semilla).",
        7: "Error interno del servicio.",
    },
    "reporte": {
        1: "Asistencia procesada exitosamente.",
        2: "Asistencia procesada con observaciones.",
        3: "Asistencia procesada con errores.",
        4: "La asistencia aún no ha sido procesada.",
        5: "Los parámetros no corresponden.",
        6: "El RBD no tiene servicio disponible.",
        7: "El convenio no tiene asociado el RBD.",
        8: "Servicio no disponible.",
        9: "Semilla de operación no válida o caducada (renovar semilla).",
        10: "Error interno del servicio.",
    },
}

# Código "semilla caducada" de cada tabla.
CODIGO_SEMILLA_CADUCADA = {"valida_alumno": 6, "operacion": 6, "reporte": 9}


def glosa(tabla: str, codigo) -> str:
    """Glosa del código; texto genérico si el código no está en la tabla (nunca lanza)."""
    try:
        return GLOSAS[tabla][int(codigo)]
    except (KeyError, TypeError, ValueError):
        return f"Código de respuesta desconocido ({codigo})."
