# -*- coding: utf-8 -*-
"""
HERRAMIENTA 11 — CARGA del calendario escolar 2027 (REX N° 2427, región de Valparaíso). DRY-RUN por defecto.

Carga calendario_periodo y calendario_dia_especial desde backend/calendario_2027_datos.py (datos transcritos del
PDF de la REX). UPSERT idempotente: re-ejecutar no duplica; actualiza las descripciones.
Requiere haber aplicado apply_calendario_escolar_migration.py.

El DRY-RUN NO toca la base: valida los datos y muestra los días trabajados que resultan para cada
combinación de régimen (semestral / trimestral con receso / trimestral con vacaciones de invierno) y JEC.

Uso (desde backend/)
====================
    python produccion/11_cargar_calendario_2027.py            # DRY-RUN
    python produccion/11_cargar_calendario_2027.py --apply    # carga en la base
    python produccion/11_cargar_calendario_2027.py --anio 2026 [--apply]   # otro año (calendario_2026_datos.py)
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import importlib  # noqa: E402

import calendario_escolar as cal  # noqa: E402

# Módulo de datos del año (calendario_<anio>_datos.py). Se elige con --anio (por defecto 2027).
datos = None


def _cargar_datos(anio: int):
    global datos
    try:
        datos = importlib.import_module(f"calendario_{anio}_datos")
    except ModuleNotFoundError:
        print(f"ABORTADO: no existe backend/calendario_{anio}_datos.py con los datos del calendario {anio}.")
        sys.exit(1)

SQL_PERIODO = """
INSERT INTO matriculas.calendario_periodo
    (anio, region, regimen, con_jec, hito, fecha_inicio, fecha_fin, descripcion, rex)
VALUES %s
ON CONFLICT (anio, region, hito, (COALESCE(regimen, '')), (COALESCE(con_jec::text, '')), fecha_inicio)
DO UPDATE SET fecha_fin = EXCLUDED.fecha_fin, descripcion = EXCLUDED.descripcion, rex = EXCLUDED.rex
"""
SQL_DIA = """
INSERT INTO matriculas.calendario_dia_especial
    (anio, region, fecha, tipo, regimen, con_jec, cod_grado_desde, cod_grado_hasta, descripcion, rex)
VALUES %s
ON CONFLICT (anio, region, fecha, tipo, (COALESCE(regimen, '')), (COALESCE(con_jec::text, '')))
DO UPDATE SET cod_grado_desde = EXCLUDED.cod_grado_desde, cod_grado_hasta = EXCLUDED.cod_grado_hasta,
              descripcion = EXCLUDED.descripcion, rex = EXCLUDED.rex
"""

COMBINACIONES = [
    ("semestral, con JEC", dict(regimen="semestral", con_jec=True)),
    ("semestral, sin JEC", dict(regimen="semestral", con_jec=False)),
    ("trimestral con receso, con JEC", dict(regimen="trimestral", con_jec=True, receso_trimestral=True)),
    ("trimestral con vacaciones de invierno, con JEC", dict(regimen="trimestral", con_jec=True, receso_trimestral=False)),
    ("EPJA semestral", dict(regimen="semestral", con_jec=False, epja=True)),
]


def _filas_periodo():
    return [
        (datos.ANIO, datos.REGION, reg, jec, hito, ini, fin, desc, datos.REX_NUMERO)
        for (hito, ini, fin, reg, jec, desc) in datos.PERIODOS
    ]


def _filas_dia():
    return [
        (datos.ANIO, datos.REGION, f, tipo, reg, jec, gd, gh, desc, datos.REX_NUMERO)
        for (f, tipo, reg, jec, gd, gh, desc) in datos.DIAS_ESPECIALES
    ]


def _periodos_dict():
    return [
        {"hito": h, "fecha_inicio": i, "fecha_fin": f, "regimen": r, "con_jec": j}
        for (h, i, f, r, j, _d) in datos.PERIODOS
    ]


def _dias_dict():
    return [
        {"fecha": f, "tipo": t, "regimen": r, "con_jec": j, "cod_grado_desde": gd, "cod_grado_hasta": gh}
        for (f, t, r, j, gd, gh, _d) in datos.DIAS_ESPECIALES
    ]


def resumen():
    periodos, dias = _periodos_dict(), _dias_dict()
    print(f"Calendario {datos.ANIO} región {datos.REGION} ({datos.REX_DESCRIPCION})")
    print(f"  calendario_periodo: {len(periodos)} hitos")
    por_tipo = Counter(d["tipo"] for d in dias)
    print(f"  calendario_dia_especial: {len(dias)} días -> " + ", ".join(f"{t}={n}" for t, n in sorted(por_tipo.items())))
    print("  Días trabajados (lectivos) resultantes:")
    for nombre, kw in COMBINACIONES:
        regimen, con_jec = kw["regimen"], kw["con_jec"]
        extra = {k: v for k, v in kw.items() if k not in ("regimen", "con_jec")}
        meses = [
            cal.dias_trabajados_mes(datos.ANIO, m, regimen, con_jec, periodos, dias, [], None, **extra)
            for m in range(1, 13)
        ]
        semanas = sum(meses) / 5
        print(f"    {nombre}: {sum(meses)} días ({semanas:.1f} semanas) | por mes: " + " ".join(str(n) for n in meses))


def main():
    ap = argparse.ArgumentParser(description="Carga el calendario escolar regional de un año. DRY-RUN por defecto.")
    ap.add_argument("--apply", action="store_true", help="Escribe en la base (si no, DRY-RUN)")
    ap.add_argument("--anio", type=int, default=2027, help="Año del calendario (usa calendario_<anio>_datos.py)")
    args = ap.parse_args()
    _cargar_datos(args.anio)

    resumen()
    if not args.apply:
        print("DRY-RUN: no se escribió nada. Use --apply para cargar.")
        return

    from psycopg2.extras import execute_values
    from database import get_db_connection, close_db_pool

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT to_regclass('matriculas.calendario_periodo'), to_regclass('matriculas.calendario_dia_especial')")
        if not all(cur.fetchone()):
            print("ABORTADO: faltan las tablas. Aplique antes apply_calendario_escolar_migration.py --apply.")
            sys.exit(1)
        execute_values(cur, SQL_PERIODO, _filas_periodo())
        execute_values(cur, SQL_DIA, _filas_dia())
        conn.commit()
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
