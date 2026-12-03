"""Reglas PURAS (sin BD) del calendario escolar: ¿un día es lectivo para un colegio / curso?

Fuente de los datos: Resolución Exenta (REX) regional del calendario escolar (2027: REX 2427,
región de Valparaíso), cargada en las tablas calendario_periodo y calendario_dia_especial, más el
régimen del colegio (colegio_regimen) y sus modificaciones autorizadas por REX (calendario_modificacion).

Entradas (todas listas de dicts, con `date` reales en las claves de fecha; así se prueba sin base):
  periodos:        {hito, fecha_inicio, fecha_fin, regimen, con_jec}
                   hitos que usa esta función: 'inicio_clases', 'fin_clases' (con_jec True/False),
                   'fin_clases_epja'. El resto de hitos es informativo.
  dias_especiales: {fecha, tipo, regimen, con_jec, cod_grado_desde, cod_grado_hasta, descripcion}
                   tipo: feriado | sin_clases | planificacion | vacaciones | receso |
                         cambio_actividad_con_asistencia
  modificaciones:  {fecha, cod_tipo_ensenanza, cod_grado, letra, trabajado, rex_numero}

Reglas (en este orden; la primera que aplica decide):
  1. Una modificación del colegio (con REX) que alcanza al curso pisa todo lo demás:
     trabajado=True -> lectivo, trabajado=False -> no lectivo. Sin rex_numero se ignora.
  2. Sábado y domingo: no lectivo.
  3. Fuera de [inicio de clases, fin de clases]: no lectivo. Fin de clases: EPJA 'fin_clases_epja';
     con JEC y sin JEC usan su propio 'fin_clases'. Sin periodos cargados no se aplica este límite.
  4. Cambio de actividad con asistencia: lectivo (hay asistencia aunque cambie la actividad).
  5. Feriado, sin clases, planificación: no lectivo.
  6. Vacaciones de invierno: no lectivo, salvo en un colegio trimestral que optó por recesos
     trimestrales (receso_trimestral=True), que no tiene vacaciones de invierno.
  7. Receso trimestral: no lectivo solo en un colegio trimestral con receso_trimestral=True.
  Una fila con `regimen` solo aplica a colegios de ese régimen; con `con_jec` solo a esa condición
  (NULL = aplica a todos); con rango de grados solo a esos cod_grado.
"""
import calendar
from datetime import date
from typing import Iterable, Optional

REGIMENES = ("semestral", "trimestral")
TIPOS_DIA_ESPECIAL = (
    "feriado", "sin_clases", "planificacion", "vacaciones", "receso",
    "cambio_actividad_con_asistencia",
)
ETIQUETAS_TIPO = {
    "feriado": "Feriado",
    "sin_clases": "Sin clases",
    "planificacion": "Planificación / evaluación (sin clases)",
    "vacaciones": "Vacaciones de invierno",
    "receso": "Receso trimestral",
    "cambio_actividad_con_asistencia": "Cambio de actividad con asistencia",
    "fin_de_semana": "Fin de semana",
    "fuera_de_periodo": "Fuera del período de clases",
    "suspension_en_tramite": "Suspension de clases en tramite (sin REX aun)",
    "suspension_autorizada": "Suspension de clases autorizada (REX)",
    "modificacion": "Modificación del colegio (REX)",
}


# Plazos informativos de las suspensiones de clases (no bloquean nada).
PLAZO_SOLICITUD_DIAS_HABILES = 5   # del dia suspendido al oficio de solicitud de la REX regional
PLAZO_REX_DIAS = 15                # dias corridos desde el oficio: sin REX pasado ese plazo = atrasada


def dias_habiles_entre(desde: date, hasta: date) -> int:
    """Dias habiles (lun-vie, sin feriados: plazo informativo) en (desde, hasta]. 0 si hasta <= desde."""
    if hasta <= desde:
        return 0
    n, f = 0, desde
    while f < hasta:
        f = date.fromordinal(f.toordinal() + 1)
        if f.weekday() < 5:
            n += 1
    return n


def clasificar_suspension(estado: str, oficio_fecha: date, hoy: date, fecha_suspension: date) -> dict:
    """Plazos de una suspension. atrasada: en tramite y mas de PLAZO_REX_DIAS dias desde el oficio.
    fuera_de_plazo_solicitud: el oficio se emitio pasados PLAZO_SOLICITUD_DIAS_HABILES dias habiles del dia suspendido."""
    transcurridos = max((hoy - oficio_fecha).days, 0)
    return {
        "dias_transcurridos": transcurridos,
        "atrasada": estado == "en_tramite" and transcurridos > PLAZO_REX_DIAS,
        "fuera_de_plazo_solicitud": dias_habiles_entre(fecha_suspension, oficio_fecha) > PLAZO_SOLICITUD_DIAS_HABILES,
    }


def _aplica_fila(fila: dict, regimen, con_jec, cod_grado) -> bool:
    """¿La fila (periodo o día especial) alcanza a este colegio / grado?"""
    if fila.get("regimen") not in (None, regimen):
        return False
    if fila.get("con_jec") is not None and bool(fila["con_jec"]) != bool(con_jec):
        return False
    desde, hasta = fila.get("cod_grado_desde"), fila.get("cod_grado_hasta")
    if cod_grado is not None:
        if desde is not None and int(cod_grado) < int(desde):
            return False
        if hasta is not None and int(cod_grado) > int(hasta):
            return False
    return True


def _modificacion_aplicable(fecha: date, modificaciones, cod_tipo_ensenanza, cod_grado, letra) -> Optional[dict]:
    """La modificación más específica (más campos fijados) que alcanza al curso ese día."""
    mejor, mejor_puntaje = None, -1
    for m in modificaciones or []:
        if m.get("fecha") != fecha or not str(m.get("rex_numero") or "").strip():
            continue
        puntaje = 0
        for clave, valor in (("cod_tipo_ensenanza", cod_tipo_ensenanza), ("cod_grado", cod_grado), ("letra", letra)):
            esperado = m.get(clave)
            if esperado is None or str(esperado).strip() == "":
                continue
            if valor is None or str(esperado).strip().upper() != str(valor).strip().upper():
                puntaje = -1
                break
            puntaje += 1
        if puntaje >= mejor_puntaje and puntaje >= 0:
            mejor, mejor_puntaje = m, puntaje
    return mejor


def _limites_de_clases(periodos, regimen, con_jec, epja):
    """(inicio, fin) de clases según los hitos cargados; None si el hito no está."""
    inicio = fin = None
    hito_fin = "fin_clases_epja" if epja else "fin_clases"
    for p in periodos or []:
        if not _aplica_fila(p, regimen, con_jec, None):
            continue
        if p.get("hito") == "inicio_clases":
            inicio = p.get("fecha_inicio")
        elif p.get("hito") == hito_fin:
            fin = p.get("fecha_inicio") or p.get("fecha_fin")
    return inicio, fin


def motivo_no_lectivo(
    fecha: date, regimen: str, con_jec: bool, periodos=(), dias_especiales=(), modificaciones=(),
    cod_grado=None, *, epja: bool = False, receso_trimestral: bool = False,
    cod_tipo_ensenanza=None, letra=None,
) -> Optional[str]:
    """Código del motivo por el que el día NO es lectivo, o None si es lectivo.
    Los motivos son las claves de ETIQUETAS_TIPO."""
    if regimen not in REGIMENES:
        raise ValueError(f"Régimen desconocido: {regimen!r}")
    mod = _modificacion_aplicable(fecha, modificaciones, cod_tipo_ensenanza, cod_grado, letra)
    if mod is not None:
        if mod.get("trabajado"):
            return None
        return mod.get("motivo_codigo") or "modificacion"
    if fecha.weekday() >= 5:
        return "fin_de_semana"
    inicio, fin = _limites_de_clases(periodos, regimen, con_jec, epja)
    if (inicio and fecha < inicio) or (fin and fecha > fin):
        return "fuera_de_periodo"
    del_dia = [
        d for d in (dias_especiales or [])
        if d.get("fecha") == fecha and _aplica_fila(d, regimen, con_jec, cod_grado)
    ]
    if any(d.get("tipo") == "cambio_actividad_con_asistencia" for d in del_dia):
        return None
    trimestral_con_receso = regimen == "trimestral" and bool(receso_trimestral)
    for d in del_dia:
        tipo = d.get("tipo")
        if tipo in ("feriado", "sin_clases", "planificacion"):
            return tipo
        if tipo == "vacaciones" and not trimestral_con_receso:
            return tipo
        if tipo == "receso" and trimestral_con_receso:
            return tipo
    return None


def es_dia_lectivo(
    fecha: date, regimen: str, con_jec: bool, periodos=(), dias_especiales=(), modificaciones=(),
    cod_grado=None, **kwargs,
) -> bool:
    """True si hay clases (y por lo tanto se toma asistencia) ese día para el colegio/curso."""
    return motivo_no_lectivo(
        fecha, regimen, con_jec, periodos, dias_especiales, modificaciones, cod_grado, **kwargs
    ) is None


def dias_del_mes(anio: int, mes: int) -> Iterable[date]:
    for dia in range(1, calendar.monthrange(anio, mes)[1] + 1):
        yield date(anio, mes, dia)


def dias_trabajados_mes(
    anio: int, mes: int, regimen: str, con_jec: bool, periodos=(), dias_especiales=(),
    modificaciones=(), cod_grado=None, **kwargs,
) -> int:
    """Cantidad de días lectivos del mes ("días trabajados en el mes" de SIGE)."""
    return sum(
        1 for f in dias_del_mes(anio, mes)
        if es_dia_lectivo(f, regimen, con_jec, periodos, dias_especiales, modificaciones, cod_grado, **kwargs)
    )
