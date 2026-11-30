"""Escritura de los CSV que lee el contenedor oficial: separador ';', utf-8 sin BOM, encabezado = columnas de la
tabla homónima de la plantilla, sin índice, celda vacía = NULL. El nombre del archivo es el nombre de la tabla."""
import csv
import os

from .constantes import COLUMNAS, ORDEN_TABLAS


def _celda(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    return str(v)


def escribir(tablas: dict, directorio: str) -> dict:
    """Escribe un CSV por tabla con filas (las vacías se omiten). Borra antes los CSV propios de corridas anteriores
    en el directorio (nunca otros archivos). Devuelve {tabla: n_filas}."""
    os.makedirs(directorio, exist_ok=True)
    for t in ORDEN_TABLAS:
        ruta = os.path.join(directorio, f"{t}.csv")
        if os.path.exists(ruta):
            os.remove(ruta)
    escritas = {}
    for t in ORDEN_TABLAS:
        filas = tablas.get(t) or []
        if not filas:
            continue
        cols = COLUMNAS[t]
        desconocidas = {k for f in filas for k in f} - set(cols)
        if desconocidas:
            raise ValueError(f"Columnas fuera de contrato en {t}: {sorted(desconocidas)}")
        with open(os.path.join(directorio, f"{t}.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter=";", lineterminator="\n")
            w.writerow(cols)
            for fila in filas:
                w.writerow([_celda(fila.get(c)) for c in cols])
        escritas[t] = len(filas)
    return escritas
