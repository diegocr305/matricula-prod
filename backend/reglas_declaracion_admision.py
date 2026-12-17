"""Declaracion de admision del establecimiento (steering 27). Reglas puras, sin BD ni red.

En los colegios que no participan del SAE (sin lista SAE vigente del anio) el proceso de admision es propio del
colegio («Anótate en la lista»); el SLEP no lo ve ni lo valida. Al matricular a un alumno NUEVO el colegio declara
expresamente que verifico su participacion. La declaracion queda en las observaciones de la matricula."""
import re
from datetime import datetime

VERSION = "DADM-2026-12-v1"
OPCION_ANOTATE = "anotate_lista"
OPCION_FUERA = "fuera_proceso"
OPCIONES = (OPCION_ANOTATE, OPCION_FUERA)
MOTIVO_MIN = 10
MOTIVO_MAX = 500
# Oferta regular: parvularia 10, basica 110, media HC 310 y TP 410/510/610/810 (no especial ni adultos).
TIPOS_REGULARES = (10, 110, 310, 410, 510, 610, 810)

TEXTO_ANOTATE = ("Como establecimiento declaro que verifiqué que el/la estudiante {nombre} ({run}) participó del proceso "
                 "de admisión de este establecimiento («Anótate en la lista») y figura como confirmado/a en la lista "
                 "final. Reconozco que el SLEP Valparaíso no administra ni accede a esa lista, y que esta declaración "
                 "queda registrada con mi usuario, fecha y hora.")
TEXTO_FUERA = "Ingreso fuera del proceso de admisión (por ejemplo, traslado durante el año)"
MARCA_ANOTATE = "[Declaración admisión «Anótate en la lista» v1]"
MARCA_FUERA = "[Declaración admisión: ingreso fuera del proceso v1]"
MSG_FALTA = ("Debe declarar cómo ingresó el/la estudiante al establecimiento (proceso «Anótate en la lista» o ingreso "
             "fuera del proceso) y aceptar la declaración para matricular.")
MSG_MOTIVO = f"Para el ingreso fuera del proceso de admisión indique el motivo (entre {MOTIVO_MIN} y {MOTIVO_MAX} caracteres)."
MSG_VERSION = "La declaración de admisión está desactualizada. Recargue la página e inténtelo de nuevo."


def requiere_declaracion(lista_sae_vigente, es_del_colegio, cod_tipo) -> bool:
    """Requerida solo si: (a) el colegio no tiene lista SAE vigente del anio, (b) el alumno es nuevo en el colegio
    (sin matricula no anulada del anio anterior ni matricula o pre-matricula del anio) y (c) la oferta es regular.
    Un tipo desconocido (None) no se excluye."""
    if lista_sae_vigente or es_del_colegio:
        return False
    if cod_tipo is None:
        return True
    try:
        return int(cod_tipo) in TIPOS_REGULARES
    except (TypeError, ValueError):
        return False


def info_declaracion() -> dict:
    """Texto y version vigentes (se devuelven al wizard para que el texto legal cambie sin tocar el frontend)."""
    return {"version": VERSION, "texto_anotate": TEXTO_ANOTATE, "texto_fuera_proceso": TEXTO_FUERA,
            "motivo_min": MOTIVO_MIN, "motivo_max": MOTIVO_MAX}


def validar_declaracion(decl):
    """Devuelve (opcion, motivo) o lanza ValueError con un mensaje en espanol. `decl` es dict u objeto con atributos."""
    if decl is None:
        raise ValueError(MSG_FALTA)
    get = (lambda k: decl.get(k)) if isinstance(decl, dict) else (lambda k: getattr(decl, k, None))
    opcion, motivo, version = get("opcion"), get("motivo"), get("version")
    if opcion not in OPCIONES:
        raise ValueError(MSG_FALTA)
    if version != VERSION:
        raise ValueError(MSG_VERSION)
    if opcion == OPCION_FUERA:
        motivo = re.sub(r"\s+", " ", str(motivo or "")).strip()
        if not (MOTIVO_MIN <= len(motivo) <= MOTIVO_MAX):
            raise ValueError(MSG_MOTIVO)
        return opcion, motivo
    return opcion, None


def linea_observacion(opcion, motivo, correo, rol, ahora=None) -> str:
    """Linea estandar para matricula.observaciones. Identidad solo del JWT (correo y rol)."""
    cuando = (ahora or datetime.now()).strftime("%Y-%m-%d %H:%M")
    quien = f"{correo or 'sin correo'} ({rol or 'sin rol'})"
    if opcion == OPCION_FUERA:
        return f"{MARCA_FUERA} {motivo} — aceptada por {quien} el {cuando}"
    return f"{MARCA_ANOTATE} aceptada por {quien} el {cuando}"
