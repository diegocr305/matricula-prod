"""Declaracion de admision del establecimiento (steering 27). Reglas puras, sin BD ni red.

En un colegio con lista SAE vigente, el alumno nuevo que no figura en ella puede haber ingresado por el proceso propio
del colegio («Anótate en la lista»); el SLEP no lo ve ni lo valida. Mientras la etapa este activa, el colegio declara
expresamente que verifico su participacion (testigo de fe). La declaracion queda en las observaciones de la matricula."""
import re
from datetime import datetime

VERSION = "DADM-2026-12-v2"
OPCION_ANOTATE = "anotate_lista"
OPCION_FUERA = "fuera_proceso"
OPCION_PAPEL = "registro_papel_previo"
OPCIONES = (OPCION_ANOTATE, OPCION_FUERA, OPCION_PAPEL)
CON_MOTIVO = (OPCION_FUERA, OPCION_PAPEL)
# Quien puede usar la excepcion «registro en papel antes del cierre» (decision del dueño: Matriculador y Director/a; TI y Admision SLEP).
ROLES_PAPEL = ("colegio", "matriculador", "admin_slep", "admision_slep")
MOTIVO_MIN = 10
MOTIVO_MAX = 500
# Oferta regular: parvularia 10, basica 110, media HC 310 y TP 410/510/610/810 (no especial ni adultos).
TIPOS_REGULARES = (10, 110, 310, 410, 510, 610, 810)

TEXTO_ANOTATE = ("El/la estudiante {nombre} ({run}) no figura en la lista del SAE de este colegio. Como establecimiento "
                 "declaro que verifiqué que participó del proceso «Anótate en la lista» de este establecimiento y "
                 "figura como confirmado/a en la lista final. Reconozco que el SLEP Valparaíso no administra ni accede "
                 "a esa lista, y que esta declaración queda registrada con mi usuario, fecha y hora.")
TEXTO_FUERA = "Ingreso fuera del proceso de admisión (por ejemplo, traslado durante el año)"
TEXTO_PAPEL = "Matrícula acordada antes del cierre del SAE (registrada en papel en el establecimiento)"
MARCA_PAPEL = "[Declaración admisión: matrícula registrada en papel antes del cierre SAE v2]"
MSG_PAPEL_ROL = "Solo el/la Director/a o un/a Matriculador/a pueden declarar una matrícula registrada en papel antes del cierre del SAE."
MARCA_ANOTATE = "[Declaración admisión «Anótate en la lista» v2 · no figura en SAE]"
MARCA_FUERA = "[Declaración admisión: ingreso fuera del proceso v2 · no figura en SAE]"
MSG_FALTA = ("Debe declarar cómo ingresó el/la estudiante al establecimiento (proceso «Anótate en la lista» o ingreso "
             "fuera del proceso) y aceptar la declaración para matricular.")
MSG_MOTIVO = f"Para el ingreso fuera del proceso de admisión indique el motivo (entre {MOTIVO_MIN} y {MOTIVO_MAX} caracteres)."
MSG_VERSION = "La declaración de admisión está desactualizada. Recargue la página e inténtelo de nuevo."
MSG_AVISO_NO_FIGURA = ("El estudiante no figura en la lista del SAE de este colegio. Si ingresó por «Anótate en la lista», "
                       "podrá matricularlo declarando que lo verificó en la lista final del proceso.")


def tipo_regular(cod_tipo) -> bool:
    """Un tipo desconocido (None) no se excluye."""
    if cod_tipo is None:
        return True
    try:
        return int(cod_tipo) in TIPOS_REGULARES
    except (TypeError, ValueError):
        return False


def requiere_declaracion(lista_sae_vigente, es_del_colegio, cod_tipo, estado_sae=None, anotate_activo=True) -> bool:
    """Requerida SOLO en colegios CON lista SAE vigente del anio, cuando el alumno es nuevo en el colegio (sin matricula
    no anulada del anio anterior ni matricula o pre-matricula del anio), la oferta es regular, NO figura en la lista
    (estado_sae None, el caso 'no_postulo') y la etapa «Anótate en la lista» esta activa. Los colegios sin lista SAE no
    tienen ninguna exigencia. Con se_va o desconocido no se exige: sigue bloqueado y la declaracion no lo desbloquea;
    un alumno nuevo/continua del SAE tampoco la necesita."""
    if not lista_sae_vigente or es_del_colegio or not tipo_regular(cod_tipo):
        return False
    return estado_sae is None and bool(anotate_activo)


def info_declaracion() -> dict:
    """Texto y version vigentes (se devuelven al wizard para que el texto legal cambie sin tocar el frontend)."""
    return {"version": VERSION, "texto_anotate": TEXTO_ANOTATE, "texto_fuera_proceso": TEXTO_FUERA,
            "texto_registro_papel": TEXTO_PAPEL, "motivo_min": MOTIVO_MIN, "motivo_max": MOTIVO_MAX}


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
    if opcion in CON_MOTIVO:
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
    if opcion == OPCION_PAPEL:
        return f"{MARCA_PAPEL} {motivo} — aceptada por {quien} el {cuando}"
    return f"{MARCA_ANOTATE} aceptada por {quien} el {cuando}"
