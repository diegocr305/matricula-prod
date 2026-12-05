# services/modulo_academico.py
"""Tolerancia a migración no aplicada del módulo académico (steering 21).

Los endpoints /academico/* consultan tablas nuevas. Si el dueño aún no corrió la migración, el módulo
responde 503 con un mensaje que nombra el script pendiente y el resto del sistema sigue funcionando.
Solo se cachea el resultado POSITIVO (tabla existe): una tabla creada después se detecta sin reiniciar.
"""
from fastapi import HTTPException

SCHEMA = "matriculas"

# tabla -> migración que la crea
MIGRACION_DE = {
    "calendario_periodo": "apply_calendario_escolar_migration.py",
    "calendario_dia_especial": "apply_calendario_escolar_migration.py",
    "colegio_regimen": "apply_calendario_escolar_migration.py",
    "calendario_modificacion": "apply_calendario_escolar_migration.py",
    "curso": "apply_estructura_academica_migration.py",
    "asignatura": "apply_estructura_academica_migration.py",
    "plan_estudios": "apply_estructura_academica_migration.py",
    "plan_asignatura": "apply_estructura_academica_migration.py",
    "curso_asignatura": "apply_estructura_academica_migration.py",
    "asistencia_diaria": "apply_asistencia_diaria_migration.py",
    "asistencia_diaria_curso": "apply_asistencia_diaria_migration.py",
    "calificacion_final": "apply_calificaciones_migration.py",
    "sige_envio": "apply_sige_envio_migration.py",
    "calendario_suspension": "apply_suspension_clases_migration.py",
    "calendario_suspension_recuperacion": "apply_suspension_clases_migration.py",
    "oferta_educativa": "apply_oferta_educativa_migration.py",
    "proceso_anual": "apply_proceso_anual_migration.py",
    "proceso_anual_evento": "apply_proceso_anual_migration.py",
    "firma_docente_perfil": "apply_firma_docente_migration.py",
    "firma_asistencia": "apply_firma_docente_migration.py",
    "firma_verificacion_log": "apply_firma_docente_migration.py",
}

_TABLAS_EXISTENTES: set = set()


def _existe(cur, tabla: str) -> bool:
    cur.execute("SELECT to_regclass(%s) IS NOT NULL", (f"{SCHEMA}.{tabla}",))
    fila = cur.fetchone()
    return bool(fila and fila[0])


def existe_tabla(cur, tabla: str) -> bool:
    """True si la tabla existe (no lanza). Reusa el cache positivo de exigir_tablas."""
    if tabla in _TABLAS_EXISTENTES:
        return True
    if _existe(cur, tabla):
        _TABLAS_EXISTENTES.add(tabla)
        return True
    return False


def exigir_tablas(cur, *tablas: str) -> None:
    """503 si falta alguna tabla del módulo; nombra la migración pendiente."""
    pendientes = []
    for tabla in tablas:
        if tabla in _TABLAS_EXISTENTES:
            continue
        if _existe(cur, tabla):
            _TABLAS_EXISTENTES.add(tabla)
        else:
            pendientes.append(tabla)
    if pendientes:
        migraciones = sorted({MIGRACION_DE.get(t, "la migración del módulo académico") for t in pendientes})
        raise HTTPException(
            status_code=503,
            detail="Módulo académico no disponible: falta aplicar la migración "
                   + " y ".join(migraciones) + ".",
        )
