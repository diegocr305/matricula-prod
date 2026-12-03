"""Reglas PURAS (sin BD) de la asistencia diaria por curso (steering 21).

Estados de una celda de la grilla mensual (formato SIGE):
  P   presente            A   ausente
  NL  día no lectivo / no trabajado (fin de semana, feriado, vacaciones, modificación del colegio)
  NM  alumno no matriculado ese día (antes de su ingreso al curso/colegio o después de su retiro)
  SA  día lectivo sin asistencia registrada
  ''  día lectivo que aún no ocurre (posterior a "hoy"): no cuenta en el porcentaje
Porcentaje del alumno = presentes / días trabajados en que estuvo matriculado (NL, NM y días futuros
quedan fuera del denominador; los SA cuentan como días trabajados sin asistencia).

Ventana de edición: Profesor jefe y Matriculador editan hoy y los VENTANA_EDICION_DIAS_LECTIVOS días
lectivos anteriores. Director/a (Colegio) edita cualquier día lectivo pasado del año en curso.
Nadie edita fechas futuras ni días no lectivos.
"""
import calendar
from datetime import date
from typing import Iterable, Optional

import roles

VENTANA_EDICION_DIAS_LECTIVOS = 3
ESTADOS_GUARDABLES = ("P", "A")


def ventana_inicio(hoy: date, dias_lectivos_previos: Iterable[date]) -> Optional[date]:
    """Primer día editable por la ventana: el N-ésimo día lectivo anterior a hoy (o None si no hay)."""
    previos = sorted({d for d in dias_lectivos_previos if d < hoy}, reverse=True)
    if not previos:
        return None
    return previos[min(VENTANA_EDICION_DIAS_LECTIVOS, len(previos)) - 1]


def razon_no_editable(rol, fecha: date, hoy: date, dias_lectivos_previos: Iterable[date] = (),
                      motivo_no_lectivo: Optional[str] = None) -> Optional[str]:
    """Mensaje de por qué la fecha no se puede editar, o None si se puede."""
    if not roles.puede_tomar_asistencia(rol):
        return "Su perfil no puede tomar asistencia."
    if fecha > hoy:
        return "No se puede registrar asistencia de una fecha futura."
    if motivo_no_lectivo:
        return "El día no es lectivo para este curso: no se registra asistencia."
    if roles.canonico(rol) == roles.COLEGIO:
        if fecha.year != hoy.year:
            return "Solo se edita la asistencia del año escolar en curso."
        return None
    if fecha == hoy:
        return None
    inicio = ventana_inicio(hoy, dias_lectivos_previos)
    if inicio is None or fecha < inicio:
        return (f"Fuera de la ventana de edición: su perfil edita hoy y los "
                f"{VENTANA_EDICION_DIAS_LECTIVOS} días lectivos anteriores. Pida a Dirección que lo corrija.")
    return None


def puede_editar_fecha(rol, fecha: date, hoy: date, dias_lectivos_previos: Iterable[date] = (),
                       motivo_no_lectivo: Optional[str] = None) -> bool:
    return razon_no_editable(rol, fecha, hoy, dias_lectivos_previos, motivo_no_lectivo) is None


def estado_celda(fecha: date, lectivo: bool, hoy: date, ingreso: Optional[date], retiro: Optional[date],
                 registro: Optional[str]) -> str:
    """Estado de una celda de la grilla (ver docstring del módulo)."""
    if not lectivo:
        return "NL"
    if (ingreso and fecha < ingreso) or (retiro and fecha > retiro):
        return "NM"
    if fecha > hoy:
        return ""
    if registro in ESTADOS_GUARDABLES:
        return registro
    return "SA"


def porcentaje_alumno(presentes: int, dias_trabajados_matriculado: int) -> Optional[float]:
    """% de asistencia con un decimal; None si no hubo días trabajados (evita dividir por 0)."""
    if not dias_trabajados_matriculado or dias_trabajados_matriculado <= 0:
        return None
    return round(presentes * 100.0 / dias_trabajados_matriculado, 1)


def resumir_celdas(celdas: Iterable[str]) -> dict:
    """presentes, ausentes, sin asistencia y días trabajados del alumno (P+A+SA) con su porcentaje."""
    c = list(celdas)
    presentes, ausentes, sin_asistencia = c.count("P"), c.count("A"), c.count("SA")
    trabajados = presentes + ausentes + sin_asistencia
    return {
        "presentes": presentes, "ausentes": ausentes, "sin_asistencia": sin_asistencia,
        "dias_trabajados": trabajados, "porcentaje": porcentaje_alumno(presentes, trabajados),
    }


def dias_de_mes(anio: int, mes: int) -> list:
    return [date(anio, mes, d) for d in range(1, calendar.monthrange(anio, mes)[1] + 1)]


def construir_grilla(alumnos: list, dias: list, lectivos: set, registros: dict, hoy: date) -> list:
    """Filas de la grilla. alumnos: dicts con id_estudiante, ingreso, retiro (y datos de identidad que se copian);
    registros: {(id_estudiante, fecha): 'P'|'A'}; lectivos: set de fechas lectivas del curso."""
    filas = []
    for a in alumnos:
        celdas = [
            estado_celda(d, d in lectivos, hoy, a.get("ingreso"), a.get("retiro"),
                         registros.get((a["id_estudiante"], d)))
            for d in dias
        ]
        filas.append({**{k: v for k, v in a.items() if k not in ("ingreso", "retiro")},
                      "celdas": celdas, **resumir_celdas(celdas)})
    return filas
