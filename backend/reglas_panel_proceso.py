"""Reglas PURAS (sin BD) del Panel de Control y del monitoreo del proceso anual (steering 20 y 28).
Una sola definicion para el panel (dashboard_service) y el monitoreo (proyeccion_service):
- MATRICULADO: steering 23 (Activa o Pendiente Retiro sin marca de pre-matricula, mas la firmada que espera pasar a Activa).
  Excluye pre-matriculas 'Por renovar', pendientes de firma, 'No renueva' y anuladas. En años historicos (sin proceso de
  renovacion) cuenta ademas Promovido y Repitente, como el 'Total activos' de siempre.
- POR CONFIRMAR: pre-matricula 'Por renovar' (el apoderado aun no la confirma; puede no matricularse).
- PENDIENTE DE FIRMA: renovacion en 'Pendiente firma' y matriculas NUEVAS con estado 'Pendiente Firma'.
- FIRMADA: estado_renovacion 'Firmada' (o firma recibida que espera pasar a Activa); Clave Unica o papel (metodo_firma 'manual_papel').
- EGRESA / NO RENUEVA del año X: marcas 'No renueva' en la matricula del año X y marcas 'Egresado' o 'No renueva' en la
  matricula del año X-1 (el alumno sigue sin matricula vigente en ese colegio el año X).
- % de avance = firmadas / (por confirmar + pendientes + firmadas)."""
from datetime import date, datetime, timedelta
from typing import Optional
import reglas_oferta

ESTADOS_VIGENTE = ("Activa", "Pendiente Retiro", "Pendiente Firma")
_REN = "lower(COALESCE(m.estado_renovacion, ''))"
_BASE_VIGENTE = f"(m.fecha_retiro IS NULL AND m.estado IN ('Activa', 'Pendiente Retiro', 'Pendiente Firma'))"
SQL_MATRICULADO = (
    "((m.estado IN ('Activa', 'Pendiente Retiro', 'Promovido', 'Repitente') "
    f"AND {_REN} NOT IN ('por renovar', 'pendiente firma', 'no renueva')) OR {reglas_oferta._SQL_FIRMADA_PENDIENTE_ACTIVAR})"
)
SQL_FIRMADA = f"({_BASE_VIGENTE} AND ({_REN} = 'firmada' OR {reglas_oferta._SQL_FIRMADA_PENDIENTE_ACTIVAR}))"
SQL_FIRMADA_PAPEL = f"({SQL_FIRMADA} AND lower(COALESCE(m.metodo_firma, '')) = 'manual_papel')"
SQL_FIRMADA_CU = f"({SQL_FIRMADA} AND lower(COALESCE(m.metodo_firma, '')) <> 'manual_papel')"
_SQL_ES_PENDIENTE = f"(m.estado = 'Pendiente Firma' OR {_REN} = 'pendiente firma')"
SQL_PENDIENTE = f"({reglas_oferta.SQL_ES_EN_PROCESO} AND {_SQL_ES_PENDIENTE})"
# Matricula nueva en espera de firma: no viene de la pre-matricula (no esta 'Por renovar' ni en renovacion 'Pendiente firma').
SQL_PENDIENTE_NUEVA = f"({SQL_PENDIENTE} AND {_REN} NOT IN ('pendiente firma', 'por renovar'))"
SQL_PENDIENTE_RENOVACION = f"({SQL_PENDIENTE} AND {_REN} IN ('pendiente firma', 'por renovar'))"
SQL_POR_CONFIRMAR = f"({reglas_oferta.SQL_ES_EN_PROCESO} AND NOT {_SQL_ES_PENDIENTE})"
SQL_NO_RENUEVA = f"({_BASE_VIGENTE} AND {_REN} = 'no renueva')"


def clasificar(estado, estado_renovacion, estado_firma, metodo_firma, fecha_retiro) -> Optional[str]:
    """Espejo en Python de las condiciones SQL (para pruebas). Devuelve la categoria del proceso o None.
    Categorias: por_confirmar, pendiente_renovacion, pendiente_nueva, firmada_clave_unica, firmada_papel, no_renueva."""
    ren = (estado_renovacion or "").strip().lower()
    firmada_pend = estado == "Pendiente Firma" and (estado_firma or "").strip().lower() == "firmada"
    if fecha_retiro is not None or estado not in ESTADOS_VIGENTE:
        return None
    if ren == "firmada" or firmada_pend:
        return "firmada_papel" if (metodo_firma or "").strip().lower() == "manual_papel" else "firmada_clave_unica"
    if ren == "no renueva":
        return "no_renueva"
    if estado == "Pendiente Firma" or ren == "pendiente firma":
        return "pendiente_renovacion" if ren in ("pendiente firma", "por renovar") else "pendiente_nueva"
    if ren == "por renovar":
        return "por_confirmar"
    return None


def es_matriculado(estado, estado_renovacion, estado_firma) -> bool:
    ren = (estado_renovacion or "").strip().lower()
    if estado == "Pendiente Firma":
        return (estado_firma or "").strip().lower() == "firmada"
    return estado in ("Activa", "Pendiente Retiro", "Promovido", "Repitente") and ren not in ("por renovar", "pendiente firma", "no renueva")


def armar_renovacion(c: dict) -> dict:
    """Bloque 'Proceso de matricula' a partir de conteos ya calculados. Claves de entrada (todas opcionales, 0 por defecto):
    por_confirmar, pendiente_renovacion, pendiente_nuevas, firmada_clave_unica, firmada_papel, no_renueva, egresado, egresa_no_renueva."""
    g = lambda k: int(c.get(k) or 0)
    por_confirmar = g("por_confirmar")
    pend_ren, pend_nuevas = g("pendiente_renovacion"), g("pendiente_nuevas")
    cu, papel = g("firmada_clave_unica"), g("firmada_papel")
    pendiente, firmada = pend_ren + pend_nuevas, cu + papel
    total = por_confirmar + pendiente + firmada
    egresa = c.get("egresa_no_renueva")
    egresa = g("egresado") + g("no_renueva") if egresa is None else int(egresa)
    return {
        "activa": total > 0 or egresa > 0,
        "por_confirmar": por_confirmar, "por_renovar": por_confirmar,
        "pendiente_renovacion": pend_ren, "pendiente_nuevas": pend_nuevas, "pendiente_firma": pendiente,
        "firmada_clave_unica": cu, "firmada_papel": papel, "firmada": firmada,
        "no_renueva": g("no_renueva"), "egresado": g("egresado"), "egresa_no_renueva": egresa,
        "total_a_renovar": total, "avance_pct": avance_pct(firmada, total),
    }


def avance_pct(firmadas: int, total: int) -> float:
    return round(firmadas / total * 100, 1) if total > 0 else 0.0


# ------------------------------------------------------------------ monitoreo por establecimiento
SEM_ROJO, SEM_AMARILLO, SEM_VERDE = "rojo", "amarillo", "verde"
UMBRAL_AVANCE_PCT = 30.0
DIAS_SIN_MOVIMIENTO = 3
NO_REQUIERE = "No requiere"


def accion_sugerida(anio: int, estado: str, requiere: bool, estructura_confirmada: bool, cursos_sin_capacidad: int,
                    alumnos: int, firmadas: int, pendientes: int = 0, por_confirmar: int = 0) -> str:
    """Una sola accion corta por colegio, la mas urgente primero."""
    if estado == "cerrado":
        return "Proceso cerrado"
    if estado == "no_iniciado":
        if requiere and alumnos > 0:
            return "Configurar cursos y capacidad"
        return NO_REQUIERE
    if estado == "en_configuracion":
        if estructura_confirmada:
            return f"Activar proceso {anio}"
        if cursos_sin_capacidad > 0:
            return f"{cursos_sin_capacidad} curso(s) sin capacidad"
        return "Confirmar cursos y capacidad"
    # activo
    if cursos_sin_capacidad > 0:
        return f"{cursos_sin_capacidad} curso(s) sin capacidad"
    if firmadas == 0:
        return "Activo sin firmas"
    return "Seguir firmas pendientes" if (pendientes + por_confirmar) > 0 else "Sin pendientes"


def _como_fecha(v) -> Optional[date]:
    if v is None:
        return None
    return v.date() if isinstance(v, datetime) else v


def semaforo(estado: str, requiere: bool, alumnos: int, avance: float, ultimo_movimiento, hoy: Optional[date] = None,
             total_proceso: int = 0) -> str:
    """Rojo: no iniciado con alumnos, o activo sin movimiento en 3 dias. Amarillo: avance menor a 30%. Verde: el resto.
    Un colegio que no requiere el proceso queda verde."""
    hoy = hoy or date.today()
    if not requiere or estado == "cerrado":
        return SEM_VERDE
    if estado == "no_iniciado":
        return SEM_ROJO if alumnos > 0 else SEM_VERDE
    if estado == "activo":
        ult = _como_fecha(ultimo_movimiento)
        if ult is None or (hoy - ult) > timedelta(days=DIAS_SIN_MOVIMIENTO):
            return SEM_ROJO
    if total_proceso > 0 and avance < UMBRAL_AVANCE_PCT:
        return SEM_AMARILLO
    return SEM_VERDE


ORDEN_SEMAFORO = {SEM_ROJO: 0, SEM_AMARILLO: 1, SEM_VERDE: 2}
