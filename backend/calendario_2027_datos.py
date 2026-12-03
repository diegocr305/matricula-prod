"""Calendario escolar 2027, Región de Valparaíso: REX N° 2427 (SEREMI de Educación).

Transcrito del PDF "REX N° 2427 - CALENDARIO ESCOLAR Y PARVULARIO 2027" (Título II organización del año,
Título IV feriados, Título VI jornadas con cambio de actividades). Lo consume
produccion/11_cargar_calendario_2027.py. Son DATOS: para otro año o región se agrega otro módulo igual.

Convenciones (ver calendario_escolar.py):
  - regimen None = aplica a semestral y trimestral; con_jec None = aplica con y sin JEC.
  - 'vacaciones' (5-16 jul) aplica a semestral y a trimestral que NO optó por recesos trimestrales.
  - 'receso' aplica solo a trimestral que optó por recesos trimestrales (art. 6 de la REX).
  - Los rangos se expanden a días hábiles (lunes a viernes): los fines de semana ya son no lectivos.
  - Solo se cargan los feriados con incidencia en clases (los que caen sábado o domingo no).
"""
from datetime import date, timedelta

ANIO = 2027
REGION = "valparaiso"
REX_NUMERO = "2427"
REX_DESCRIPCION = "REX N° 2427 SEREMI Educación Valparaíso, calendario escolar y parvulario 2027"


def _habiles(inicio: date, fin: date):
    d = inicio
    while d <= fin:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


# Hitos del año: (hito, fecha_inicio, fecha_fin, regimen, con_jec, descripcion)
PERIODOS = [
    ("inicio_anio", date(2027, 3, 1), None, None, None, "Inicio del año escolar e ingreso de docentes"),
    ("inicio_clases", date(2027, 3, 3), None, None, None, "Ingreso de párvulos y estudiantes (Sala Cuna a IV medio) y EPJA"),
    ("fin_periodo_1", date(2027, 7, 2), None, "semestral", None, "Último día de clases del primer semestre"),
    ("inicio_periodo_2", date(2027, 7, 21), None, "semestral", None, "Inicio de clases del segundo semestre"),
    ("vacaciones_invierno", date(2027, 7, 5), date(2027, 7, 16), None, None, "Vacaciones de invierno (sala cuna a 4° medio y EPJA)"),
    ("fin_periodo_1", date(2027, 6, 4), None, "trimestral", None, "Último día de clases del primer trimestre"),
    ("inicio_periodo_2", date(2027, 6, 15), None, "trimestral", None, "Inicio del segundo trimestre con receso trimestral (con vacaciones de invierno: 7 de junio)"),
    ("fin_periodo_2", date(2027, 9, 10), None, "trimestral", None, "Último día de clases del segundo trimestre"),
    ("inicio_periodo_3", date(2027, 9, 21), None, "trimestral", None, "Inicio del tercer trimestre con receso trimestral (con vacaciones de invierno: 13 de septiembre)"),
    ("cierre_actas_iv_medio", date(2027, 11, 12), None, None, None, "Cierre de actas de IV medio"),
    ("fin_clases_epja", date(2027, 11, 19), None, None, None, "Último día de clases EPJA (36 semanas)"),
    ("fin_clases", date(2027, 12, 3), None, None, True, "Último día de clases con JEC (38 semanas)"),
    ("fin_clases", date(2027, 12, 17), None, None, False, "Último día de clases sin JEC (40 semanas)"),
    ("fin_anio", date(2027, 12, 31), None, None, None, "Finalización del año lectivo (escolar y parvulario)"),
]

# Días especiales: (fecha, tipo, regimen, con_jec, cod_grado_desde, cod_grado_hasta, descripcion)
DIAS_ESPECIALES = []
for _f in _habiles(date(2027, 3, 1), date(2027, 3, 2)):
    DIAS_ESPECIALES.append((_f, "planificacion", None, None, None, None, "Planificación institucional, sin clases"))
for _f in _habiles(date(2027, 7, 5), date(2027, 7, 16)):
    DIAS_ESPECIALES.append((_f, "vacaciones", None, None, None, None, "Vacaciones de invierno"))
for _f in _habiles(date(2027, 7, 19), date(2027, 7, 20)):
    DIAS_ESPECIALES.append((_f, "planificacion", "semestral", None, None, None,
                            "Evaluación, planificación y análisis curricular, sin clases y sin recuperación"))
# Trimestral con recesos trimestrales
for _f in _habiles(date(2027, 6, 7), date(2027, 6, 11)):
    DIAS_ESPECIALES.append((_f, "receso", "trimestral", None, None, None, "Primer receso trimestral"))
DIAS_ESPECIALES.append((date(2027, 6, 14), "receso", "trimestral", None, None, None,
                        "Evaluación del primer trimestre y planificación del segundo, sin clases y sin recuperación"))
for _f in _habiles(date(2027, 9, 13), date(2027, 9, 17)):
    DIAS_ESPECIALES.append((_f, "receso", "trimestral", None, None, None, "Segundo receso trimestral"))
DIAS_ESPECIALES.append((date(2027, 9, 20), "receso", "trimestral", None, None, None,
                        "Evaluación del segundo trimestre y planificación del tercero, sin clases y sin recuperación"))

# Feriados con incidencia en clases (Título IV). El 16 de julio cae dentro de las vacaciones de invierno
# y solo incide en un colegio trimestral con recesos (que ese día tendría clases): por eso es feriado general.
for _f, _desc in [
    (date(2027, 3, 26), "Viernes Santo"),
    (date(2027, 5, 21), "Glorias Navales"),
    (date(2027, 6, 21), "Día Nacional de los Pueblos Indígenas"),
    (date(2027, 6, 28), "San Pedro y San Pablo"),
    (date(2027, 7, 16), "Virgen del Carmen (sin incidencia con vacaciones de invierno; sí con receso trimestral)"),
    (date(2027, 9, 17), "Feriado adicional previo a Fiestas Patrias"),
    (date(2027, 10, 11), "Encuentro de Dos Mundos (cívico, trasladado)"),
    (date(2027, 11, 1), "Todos los Santos"),
    (date(2027, 12, 8), "Inmaculada Concepción"),
]:
    DIAS_ESPECIALES.append((_f, "feriado", None, None, None, None, _desc))

# Cambios de actividades CON asistencia (Título VI): el día sigue siendo lectivo y se registra asistencia.
DIAS_ESPECIALES += [
    (date(2027, 4, 15), "cambio_actividad_con_asistencia", None, None, None, None, "Reflexión sobre el PEI y cultura educativa"),
    (date(2027, 7, 27), "cambio_actividad_con_asistencia", None, None, None, None,
     "Jornada vocacional y de proyecto de vida, 7° básico a III medio"),
    (date(2027, 8, 11), "cambio_actividad_con_asistencia", None, None, None, None,
     "Reflexión docente desde Educación Parvularia, incluyendo sala cuna"),
]
DIAS_ESPECIALES.sort(key=lambda r: (r[0], r[1]))
