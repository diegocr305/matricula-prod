"""Reglas PURAS (sin BD) para emitir el certificado de ALUMNO REGULAR (steering 25).

Un alumno es "regular" cuando el año escolar ya comenzó y está matriculado. Antes del inicio de clases solo se
puede acreditar la MATRÍCULA. Decisión (documentada en steering 25):
  - Por defecto, antes del inicio de clases se emite el "Certificado de matrícula" SIN la frase "Alumno Regular"
    ("matriculado para el año escolar AAAA"). Así la familia no queda sin respaldo (traslados, beneficios) y no
    se afirma una condición que aún no existe.
  - Cada colegio puede elegir BLOQUEAR la emisión antes de esa fecha (409 con mensaje claro).
  - Fecha de habilitación: la que fije el colegio para ese año; si no hay, el hito `inicio_clases` del
    calendario del año; si no hay calendario cargado: un año futuro se trata como "antes de inicio" (con aviso) y
    el año en curso o anterior se emite como regular (con aviso), porque no hay base para bloquear.
  - Años anteriores al actual: siempre alumno regular (el año escolar ya comenzó).
Solo aplica al tipo MATRICULA; retiro, cambio de curso y comprobante no se afectan.
"""
from datetime import date
from typing import Optional

VARIANTE_REGULAR = "alumno_regular"
VARIANTE_ANTICIPADA = "matricula_anticipada"
VARIANTE_BLOQUEADA = "bloqueado"

ANTES_CERTIFICADO_MATRICULA = "certificado_matricula"
ANTES_BLOQUEAR = "bloquear"
POLITICAS_ANTES = (ANTES_CERTIFICADO_MATRICULA, ANTES_BLOQUEAR)

FUENTE_CONFIG = "configuracion_colegio"
FUENTE_CALENDARIO = "calendario"
FUENTE_NINGUNA = "sin_calendario"

TIPO_AFECTADO = "MATRICULA"
# Tope de destinatarios por envio manual de un certificado: el titular mas hasta 2 correos adicionales.
# Espejo: MAX_DESTINATARIOS_CERTIFICADO en useModalEmisionDocumento.ts.
MAX_DESTINATARIOS_CERTIFICADO = 3
def excede_tope_destinatarios(destinos) -> bool:
    return len(list(destinos or [])) > MAX_DESTINATARIOS_CERTIFICADO
def mensaje_tope_destinatarios() -> str:
    return (f"Un envio admite como maximo {MAX_DESTINATARIOS_CERTIFICADO} destinatarios "
            "(el titular y hasta 2 correos adicionales).")


def _fmt(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def fecha_habilitacion(inicio_clases: Optional[date], fecha_config: Optional[date]):
    """(fecha, fuente). La fecha del colegio manda sobre la del calendario."""
    if fecha_config:
        return fecha_config, FUENTE_CONFIG
    if inicio_clases:
        return inicio_clases, FUENTE_CALENDARIO
    return None, FUENTE_NINGUNA


def evaluar(anio_matricula: int, hoy: date, inicio_clases: Optional[date] = None, fecha_config: Optional[date] = None,
            antes_de_inicio: str = ANTES_CERTIFICADO_MATRICULA) -> dict:
    """Decide qué certificado de matrícula corresponde emitir hoy.
    Devuelve: variante, habilitado_desde (date|None), fuente, aviso (str|None), mensaje (str)."""
    politica = antes_de_inicio if antes_de_inicio in POLITICAS_ANTES else ANTES_CERTIFICADO_MATRICULA
    desde, fuente = fecha_habilitacion(inicio_clases, fecha_config)
    aviso = None

    def antes(msg_extra: str = "") -> dict:
        if politica == ANTES_BLOQUEAR:
            texto = (f"El certificado de alumno regular del año {anio_matricula} se puede emitir desde el inicio de "
                     f"clases{(' (' + _fmt(desde) + ')') if desde else ''}. {msg_extra}").strip()
            return {"variante": VARIANTE_BLOQUEADA, "habilitado_desde": desde, "fuente": fuente, "aviso": aviso,
                    "mensaje": texto}
        texto = (f"Antes del inicio de clases se emite el certificado de matrícula para el año escolar {anio_matricula} "
                 f"(sin la condición de alumno regular){(', que podrá emitirse desde el ' + _fmt(desde)) if desde else ''}.")
        return {"variante": VARIANTE_ANTICIPADA, "habilitado_desde": desde, "fuente": fuente, "aviso": aviso,
                "mensaje": texto}

    if anio_matricula < hoy.year:
        return {"variante": VARIANTE_REGULAR, "habilitado_desde": desde, "fuente": fuente, "aviso": None,
                "mensaje": "Se emite como alumno regular."}
    if desde is None:
        if anio_matricula > hoy.year:
            aviso = (f"No hay calendario cargado para {anio_matricula} ni fecha fijada por el colegio: "
                     "se considera que el año escolar aún no comienza.")
            return antes()
        aviso = (f"No hay calendario cargado para {anio_matricula} ni fecha fijada por el colegio: "
                 "se emite como alumno regular sin comprobar el inicio de clases.")
        return {"variante": VARIANTE_REGULAR, "habilitado_desde": None, "fuente": fuente, "aviso": aviso,
                "mensaje": "Se emite como alumno regular."}
    if hoy >= desde:
        return {"variante": VARIANTE_REGULAR, "habilitado_desde": desde, "fuente": fuente, "aviso": None,
                "mensaje": f"Habilitado desde el {_fmt(desde)}."}
    return antes()


def validar_politica(valor: Optional[str]) -> str:
    v = (valor or ANTES_CERTIFICADO_MATRICULA).strip()
    if v not in POLITICAS_ANTES:
        raise ValueError("La política debe ser 'certificado_matricula' o 'bloquear'.")
    return v
