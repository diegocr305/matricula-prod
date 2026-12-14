"""Reglas PURAS de los filtros «Matriculados / Faltan por renovar / Pendientes de firma» de Admision Escolar y del
Excel de pendientes (steering 30). Reutilizan las definiciones del Panel (reglas_panel_proceso), asi grilla, Excel y Panel coinciden.
- FALTAN POR RENOVAR: pre-matricula 'Por renovar' vigente (reglas_panel_proceso.SQL_POR_CONFIRMAR).
- PENDIENTES DE FIRMA: estado_renovacion 'Pendiente firma' o estado 'Pendiente Firma' sin firma recibida (SQL_PENDIENTE).
- MATRICULADOS (firmados): matricula del anio que no es pre-matricula pendiente (SQL_MATRICULADO del Panel), vigente
  (sin fecha_retiro, no Anulada/Retirado, no 'No renueva' ni 'Egresado')."""
from typing import Optional
import reglas_panel_proceso as rpp

CLAVES = ("matriculados", "faltan_por_renovar", "pendientes_firma")
_REN = rpp._REN
SQL_VIGENTE = (
    "(m.fecha_retiro IS NULL AND m.estado NOT IN ('Anulada', 'Retirado') "
    f"AND {_REN} NOT IN ('no renueva', 'egresado'))"
)
SQL_FALTAN_POR_RENOVAR = f"({SQL_VIGENTE} AND {rpp.SQL_POR_CONFIRMAR})"
SQL_PENDIENTES_FIRMA = f"({SQL_VIGENTE} AND {rpp.SQL_PENDIENTE})"
SQL_MATRICULADOS = f"({SQL_VIGENTE} AND {rpp.SQL_MATRICULADO})"
SQL_POR_CLAVE = {
    "matriculados": SQL_MATRICULADOS,
    "faltan_por_renovar": SQL_FALTAN_POR_RENOVAR,
    "pendientes_firma": SQL_PENDIENTES_FIRMA,
}
ETIQUETAS = {
    "matriculados": "Matriculados",
    "faltan_por_renovar": "Faltan por renovar",
    "pendientes_firma": "Pendientes de firma",
}


def normalizar_clave(estado: Optional[str]) -> Optional[str]:
    """Clave del filtro de estado si es una de las tres nuevas; None si es otro filtro."""
    e = (estado or "").strip().lower().replace(" ", "_")
    return e if e in CLAVES else None


def clasificar(estado, estado_renovacion, estado_firma, fecha_retiro) -> Optional[str]:
    """Espejo en Python de las tres condiciones SQL (para pruebas). Devuelve la clave o None si no entra en ninguna."""
    ren = (estado_renovacion or "").strip().lower()
    firmada_pend = estado == "Pendiente Firma" and (estado_firma or "").strip().lower() == "firmada"
    if fecha_retiro is not None or estado in ("Anulada", "Retirado") or ren in ("no renueva", "egresado"):
        return None
    if firmada_pend:
        return "matriculados"
    if estado == "Pendiente Firma" or ren == "pendiente firma":
        return "pendientes_firma" if estado in ("Activa", "Pendiente Retiro", "Pendiente Firma") else None
    if ren == "por renovar":
        return "faltan_por_renovar" if estado in ("Activa", "Pendiente Retiro") else None
    return "matriculados" if estado in ("Activa", "Pendiente Retiro", "Promovido", "Repitente") else None
