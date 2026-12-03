"""Calendario escolar 2026, Región de Valparaíso: REX SEREMI de Educación Valparaíso (solicitud N° 2990,
Viña del Mar, 15 de diciembre de 2025).

Transcrito del PDF "Calendario-Escolar-VALPARAISO-2026" (artículo 3: tablas de régimen semestral y trimestral;
artículo 9: jornadas con cambio de actividades). Mismo formato que calendario_2027_datos.py; lo consume
produccion/11_cargar_calendario_2027.py --anio 2026.

La REX 2026 NO lista feriados. Se cargan los feriados legales nacionales de 2026 que caen de lunes a viernes
dentro del año lectivo (verificar si hubiera alguno adicional por ley, p. ej. elecciones):
  3 abr Viernes Santo · 1 may Día del Trabajo · 21 may Glorias Navales · 29 jun San Pedro y San Pablo
  (dentro del receso semestral) · 16 jul Virgen del Carmen · 18 sep Independencia · 12 oct Encuentro de Dos
  Mundos · 8 dic Inmaculada Concepción. Los que caen sábado o domingo (21 jun, 15 ago, 19 sep, 31 oct,
  1 nov) no inciden en clases.
"""
from datetime import date, timedelta

ANIO = 2026
REGION = "valparaiso"
REX_NUMERO = "2990"
REX_DESCRIPCION = "REX SEREMI Educación Valparaíso (solicitud N° 2990, 15-12-2025), calendario escolar 2026"


def _habiles(inicio: date, fin: date):
    d = inicio
    while d <= fin:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


# Hitos del año: (hito, fecha_inicio, fecha_fin, regimen, con_jec, descripcion)
PERIODOS = [
    ("inicio_anio", date(2026, 3, 2), None, None, None, "Inicio del año escolar e ingreso de docentes"),
    ("inicio_clases", date(2026, 3, 4), None, None, None, "Ingreso de estudiantes NT1 a 4° medio y EPJA"),
    ("fin_periodo_1", date(2026, 6, 18), None, "semestral", None, "Último día de clases del primer semestre"),
    ("inicio_periodo_2", date(2026, 7, 6), None, "semestral", None, "Inicio de clases del segundo semestre"),
    ("vacaciones_invierno", date(2026, 6, 22), date(2026, 7, 3), None, None, "Receso de invierno (semestral y trimestral que optó por vacaciones semestrales)"),
    ("fin_periodo_1", date(2026, 6, 4), None, "trimestral", None, "Último día de clases del primer trimestre"),
    ("inicio_periodo_2", date(2026, 6, 15), None, "trimestral", None, "Inicio del segundo trimestre con receso trimestral (con receso semestral: 8 de junio)"),
    ("fin_periodo_2", date(2026, 9, 10), None, "trimestral", None, "Último día de clases del segundo trimestre"),
    ("inicio_periodo_3", date(2026, 9, 21), None, "trimestral", None, "Inicio del tercer trimestre con receso trimestral (con receso semestral: 14 de septiembre)"),
    ("cierre_actas_iv_medio", date(2026, 11, 20), None, None, None, "Cierre de actas de 4° medio"),
    ("fin_clases_epja", date(2026, 11, 20), None, None, None, "Último día de clases EPJA (36 semanas)"),
    ("fin_clases", date(2026, 12, 4), None, None, True, "Último día de clases con JEC (38 semanas)"),
    ("fin_clases", date(2026, 12, 18), None, None, False, "Último día de clases sin JEC (40 semanas)"),
    ("fin_anio", date(2026, 12, 31), None, None, None, "Finalización del año escolar"),
]

# Días especiales: (fecha, tipo, regimen, con_jec, cod_grado_desde, cod_grado_hasta, descripcion)
DIAS_ESPECIALES = []
for _f in _habiles(date(2026, 3, 2), date(2026, 3, 3)):
    DIAS_ESPECIALES.append((_f, "planificacion", None, None, None, None, "Jornada de planificación, sin clases"))
for _f in _habiles(date(2026, 6, 22), date(2026, 7, 3)):
    DIAS_ESPECIALES.append((_f, "vacaciones", None, None, None, None, "Receso de invierno"))
DIAS_ESPECIALES.append((date(2026, 6, 19), "planificacion", "semestral", None, None, None,
                        "Jornada de evaluación, planificación y análisis curricular"))
# Trimestral: jornadas de evaluación (todos los trimestrales) y recesos (solo los que optaron por receso trimestral)
DIAS_ESPECIALES.append((date(2026, 6, 5), "planificacion", "trimestral", None, None, None,
                        "Jornada de evaluación del primer trimestre y planificación del segundo"))
DIAS_ESPECIALES.append((date(2026, 9, 11), "planificacion", "trimestral", None, None, None,
                        "Jornada de evaluación del segundo trimestre y planificación del tercero"))
for _f in _habiles(date(2026, 6, 8), date(2026, 6, 12)):
    DIAS_ESPECIALES.append((_f, "receso", "trimestral", None, None, None, "Primer receso de invierno trimestral"))
for _f in _habiles(date(2026, 9, 14), date(2026, 9, 18)):
    DIAS_ESPECIALES.append((_f, "receso", "trimestral", None, None, None, "Segundo receso trimestral"))
# Día del profesor: sin clases (artículo 3)
DIAS_ESPECIALES.append((date(2026, 10, 16), "sin_clases", None, None, None, None, "Día del profesor (sin clases)"))

# Feriados legales con incidencia en clases (la REX 2026 no los lista; ver docstring)
for _f, _desc in [
    (date(2026, 4, 3), "Viernes Santo"),
    (date(2026, 5, 1), "Día Nacional del Trabajo"),
    (date(2026, 5, 21), "Glorias Navales"),
    (date(2026, 6, 29), "San Pedro y San Pablo"),
    (date(2026, 7, 16), "Virgen del Carmen"),
    (date(2026, 9, 18), "Independencia Nacional"),
    (date(2026, 10, 12), "Encuentro de Dos Mundos"),
    (date(2026, 12, 8), "Inmaculada Concepción"),
]:
    DIAS_ESPECIALES.append((_f, "feriado", None, None, None, None, _desc))

# Cambios de actividades CON asistencia (artículo 9): el día sigue siendo lectivo.
DIAS_ESPECIALES += [
    (date(2026, 4, 16), "cambio_actividad_con_asistencia", None, None, None, None, "Jornada de revisión de reglamento interno"),
    (date(2026, 8, 14), "cambio_actividad_con_asistencia", None, None, None, None,
     "Jornada de reflexión pedagógica sobre el desarrollo profesional docente"),
]
DIAS_ESPECIALES.sort(key=lambda r: (r[0], r[1]))
