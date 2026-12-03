# -*- coding: utf-8 -*-
"""
HERRAMIENTA 12 — CARGA del catálogo de asignaturas (subsectores SIGE). DRY-RUN por defecto.

Lee SubSectores.xls (hoja "Grid Results", columnas CODIGO y NOMBRE; xls real, requiere xlrd>=2.0.1) y hace UPSERT en
matriculas.asignatura (cod_subsector, nombre). Limpia saltos de línea y espacios sobrantes del nombre. Idempotente.
Requiere haber aplicado apply_estructura_academica_migration.py. El DRY-RUN no toca la base.

Uso (desde backend/)
====================
    python produccion/12_cargar_subsectores.py                  # DRY-RUN
    python produccion/12_cargar_subsectores.py --apply          # carga en la base
    python produccion/12_cargar_subsectores.py --archivo "ruta\\SubSectores.xls"
"""
import argparse
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ARCHIVO_DEFECTO = Path(r"c:\github\matricula\csv pruebas\libro-digital\sige-web-service\subsectores\SubSectores.xls")
LOTE = 1000

SQL = """
INSERT INTO matriculas.asignatura (cod_subsector, nombre) VALUES %s
ON CONFLICT (cod_subsector) DO UPDATE SET nombre = EXCLUDED.nombre
"""


def limpiar_nombre(valor) -> str:
    """Quita saltos de línea (los hay al inicio) y colapsa espacios."""
    return re.sub(r"\s+", " ", str(valor or "")).strip()


def leer_subsectores(archivo: Path):
    """(filas_validas [(codigo, nombre)], informe) donde informe cuenta lo descartado."""
    df = pd.read_excel(archivo, sheet_name="Grid Results", dtype=object)
    informe = {"filas_leidas": len(df), "sin_codigo": 0, "sin_nombre": 0, "codigo_repetido": 0, "nombres_limpiados": 0}
    vistos, filas = {}, []
    for codigo, nombre in zip(df["CODIGO"], df["NOMBRE"]):
        try:
            cod = int(codigo)
        except (TypeError, ValueError):
            informe["sin_codigo"] += 1
            continue
        limpio = limpiar_nombre(nombre)
        if limpio != str(nombre):
            informe["nombres_limpiados"] += 1
        if not limpio:
            informe["sin_nombre"] += 1
            continue
        if cod in vistos:
            informe["codigo_repetido"] += 1
            continue
        vistos[cod] = limpio
        filas.append((cod, limpio))
    return filas, informe


def main():
    ap = argparse.ArgumentParser(description="Carga el catálogo de asignaturas SIGE. DRY-RUN por defecto.")
    ap.add_argument("--apply", action="store_true", help="Escribe en la base (si no, DRY-RUN)")
    ap.add_argument("--archivo", default=str(ARCHIVO_DEFECTO))
    args = ap.parse_args()

    filas, informe = leer_subsectores(Path(args.archivo))
    print(f"Archivo: {args.archivo}")
    print(f"  Filas leídas: {informe['filas_leidas']} | válidas a cargar: {len(filas)}")
    print(f"  Descartadas: sin código={informe['sin_codigo']}, sin nombre={informe['sin_nombre']}, "
          f"código repetido={informe['codigo_repetido']} | nombres con saltos de línea/espacios limpiados: {informe['nombres_limpiados']}")
    for cod, nombre in filas[:5]:
        print(f"  ej: {cod} -> {nombre}")
    if not args.apply:
        print("DRY-RUN: no se escribió nada. Use --apply para cargar.")
        return

    from psycopg2.extras import execute_values
    from database import get_db_connection, close_db_pool

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT to_regclass('matriculas.asignatura')")
        if not cur.fetchone()[0]:
            print("ABORTADO: falta la tabla. Aplique antes apply_estructura_academica_migration.py --apply.")
            sys.exit(1)
        for i in range(0, len(filas), LOTE):
            execute_values(cur, SQL, filas[i:i + LOTE])
            conn.commit()
            print(f"  {min(i + LOTE, len(filas))}/{len(filas)}", flush=True)
        print("APLICADO.")
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
        close_db_pool()


if __name__ == "__main__":
    main()
