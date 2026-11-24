"""Punto de entrada del pipeline ETL (SOLO LECTURA en esta versión).

Uso (desde backend/):
    python -m etl.run --rbd 1520                 # analiza un colegio
    python -m etl.run --todos                    # analiza todas las carpetas de csv pruebas/matricula_<anio>/
    python -m etl.run --rbd 1520 --anio 2026 --sin-bd   # solo extrae y compara SIGE vs planilla (sin leer la BD)

Cada colegio vive en csv pruebas/matricula_<anio>/<rbd>/ con:
    * la exportación SIGE (.xls que es HTML)
    * la planilla de matrícula del colegio (.xlsx)
Los resultados se guardan en etl/salida/<anio>/<rbd>/ (informe.md, resumen.json, CSV).
"""
import argparse
import csv
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "etl"

from . import config
from .consolidar import clasificar, construir_plan, detectar_ipe_run, medir_calidad
from .extraer_planilla import leer_planilla
from .extraer_sige import leer_sige
from .informe import abrir_escritura, escribir_resultados, semaforo


def descubrir_archivos(carpeta: Path):
    """-> (archivos_sige [todos los .xls], planilla (.xlsx más reciente), avisos).

    SIGE exporta un archivo por tipo de enseñanza, así que se usan TODOS los .xls de la carpeta
    (leer_sige combina y avisa si dos cubren lo mismo). De la planilla se usa la más reciente."""
    avisos = []
    xls = sorted(f for f in carpeta.glob("*.xls") if not f.name.startswith("~$"))
    planillas = sorted((f for f in carpeta.glob("*.xlsx") if not f.name.startswith("~$")),
                       key=lambda f: f.stat().st_mtime, reverse=True)
    if len(planillas) > 1:
        avisos.append(f"hay {len(planillas)} planillas; se usa la más reciente: {planillas[0].name}")
    return xls, (planillas[0] if planillas else None), avisos


def procesar_rbd(rbd, anio, base, salida, con_bd=True):
    inicio = time.time()
    carpeta = base / str(rbd)
    if not carpeta.is_dir():
        raise SystemExit(f"No existe la carpeta {carpeta}")
    f_sige, f_plan, avisos = descubrir_archivos(carpeta)
    print(f"\n=== RBD {rbd} · {anio} ===")
    for a in avisos:
        print(f"  AVISO: {a}")

    S, dup, inf_sige = (leer_sige(f_sige) if f_sige else ({}, {}, {"utilizable": False, "motivo": "no hay archivo SIGE"}))
    P, inf_plan = (leer_planilla(f_plan) if f_plan else ({}, {"utilizable": False, "motivo": "no hay planilla", "columnas": {}}))
    n_usados = sum(1 for a in inf_sige.get("archivos", []) if a.get("usado"))
    print(f"  SIGE: {len(S)} alumnos en {n_usados}/{len(f_sige)} archivos ({'ok' if inf_sige.get('utilizable') else inf_sige.get('motivo')})")
    for a in inf_sige.get("avisos", []):
        print(f"  AVISO SIGE: {a}")
    print(f"  Planilla: {len(P)} alumnos ({'ok' if inf_plan.get('utilizable') else inf_plan.get('motivo')})")

    destino = salida / str(anio) / str(rbd)
    if not con_bd:
        resumen = _comparar_sin_bd(S, P, dup, inf_sige, inf_plan, rbd, anio, destino)
        print(f"  (sin BD) resultados en {destino}")
        return resumen

    from database import close_db_pool, get_db_connection
    from .extraer_rgm import id_establecimiento_de_rbd, leer_estudiantes_conocidos, leer_rgm
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        id_est, nombre_est = id_establecimiento_de_rbd(cur, rbd)
        if id_est is None:
            raise SystemExit(f"RBD {rbd} no existe en matriculas.establecimiento")
        R = leer_rgm(cur, id_est, anio)
        conocidos = leer_estudiantes_conocidos(cur)
    finally:
        cur.close()
        conn.close()
        close_db_pool()
    print(f"  RGM: {len(R)} matrículas ({nombre_est})")

    cat = clasificar(S, P, R, dup)
    ipe_run = detectar_ipe_run(S, P, R, cat)
    plan = construir_plan(S, P, R, cat, ipe_run, conocidos)
    calidad_filas, calidad_resumen = medir_calidad(S, P, R)
    resumen = escribir_resultados(destino, {
        "rbd": rbd, "anio": anio, "establecimiento": nombre_est, "S": S, "P": P, "R": R,
        "categorias": cat, "ipe_run": ipe_run, "plan": plan, "calidad_filas": calidad_filas,
        "calidad_resumen": calidad_resumen, "informe_planilla": inf_plan, "informe_sige": inf_sige,
    })
    print(f"  Semáforo {resumen['semaforo']} ({resumen['pct_a_revisar']}% a revisar) · "
          f"calidad {calidad_resumen['pct_hoy']}% -> {calidad_resumen['pct_consolidado']}% · "
          f"{sum(resumen['acciones'].values())} acciones · {time.time() - inicio:.1f}s")
    print(f"  Informe: {destino / 'informe.md'}")
    return resumen


def _comparar_sin_bd(S, P, dup, inf_sige, inf_plan, rbd, anio, destino):
    """Sin acceso a la BD solo se puede comparar SIGE contra la planilla."""
    from .textos import cursos_equivalentes
    destino.mkdir(parents=True, exist_ok=True)
    solo_s, solo_p = sorted(set(S) - set(P)), sorted(set(P) - set(S))
    ambos = sorted(set(S) & set(P))
    curso_dist = [k for k in ambos if P[k].get("curso") and not cursos_equivalentes(S[k]["curso"], S[k].get("cod_ensenanza"), P[k]["curso"], P[k].get("tipo_ensenanza_cod"))]
    ret_dist = [k for k in ambos if S[k]["retirado"] != P[k]["retirado"]]
    resumen = {"rbd": rbd, "anio": anio, "conteos": {"sige": len(S), "planilla": len(P)},
               "solo_sige": len(solo_s), "solo_planilla": len(solo_p), "en_ambos": len(ambos),
               "curso_distinto": len(curso_dist), "retiro_distinto": len(ret_dist),
               "duplicados_sige": len(dup), "planilla": inf_plan, "sige": inf_sige}
    import json
    with abrir_escritura(destino / "resumen_sin_bd.json", encoding="utf-8") as fh:
        fh.write(json.dumps(resumen, ensure_ascii=False, indent=2, default=str))
    print(f"  solo SIGE {len(solo_s)} · solo planilla {len(solo_p)} · en ambos {len(ambos)} · "
          f"curso distinto {len(curso_dist)} · retiro distinto {len(ret_dist)}")
    return resumen


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pipeline ETL de consolidación SIGE + planilla + RGM (solo lectura)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--rbd", help="RBD a procesar")
    g.add_argument("--todos", action="store_true", help="todas las carpetas de matricula_<anio>/")
    ap.add_argument("--anio", type=int, default=2026)
    ap.add_argument("--base", help="carpeta con una subcarpeta por RBD (por defecto csv pruebas/matricula_<anio>)")
    ap.add_argument("--salida", help="carpeta de resultados (por defecto etl/salida)")
    ap.add_argument("--sin-bd", action="store_true", help="no leer el RGM: solo compara SIGE vs planilla")
    args = ap.parse_args(argv)

    base = Path(args.base) if args.base else config.carpeta_entrada(args.anio)
    salida = Path(args.salida) if args.salida else config.SALIDA_DEFECTO
    rbds = [args.rbd] if args.rbd else sorted(d.name for d in base.iterdir() if d.is_dir() and d.name.isdigit())
    if not rbds:
        raise SystemExit(f"No hay carpetas de colegios en {base}")

    resultados = []
    for rbd in rbds:
        try:
            r = procesar_rbd(rbd, args.anio, base, salida, con_bd=not args.sin_bd)
            resultados.append((rbd, r, ""))
        except SystemExit as e:
            resultados.append((rbd, None, str(e)))
            print(f"  ERROR en {rbd}: {e}")
        except Exception as e:                       # un colegio con problemas no detiene a los demás
            resultados.append((rbd, None, f"{type(e).__name__}: {e}"))
            print(f"  ERROR en {rbd}: {type(e).__name__}: {e}")

    if len(rbds) > 1 and not args.sin_bd:
        ruta = salida / str(args.anio) / "resumen_global.csv"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with abrir_escritura(ruta, encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["rbd", "establecimiento", "semaforo", "pct_a_revisar", "sige", "planilla", "rgm",
                        "calidad_hoy", "calidad_consolidada", "planilla_utilizable", "error"])
            for rbd, r, err in resultados:
                if r:
                    w.writerow([rbd, r.get("establecimiento"), r["semaforo"], r["pct_a_revisar"],
                                r["conteos"]["sige"], r["conteos"]["planilla"], r["conteos"]["rgm"],
                                r["calidad"]["pct_hoy"], r["calidad"]["pct_consolidado"],
                                r["planilla"].get("utilizable"), ""])
                else:
                    w.writerow([rbd, "", "ERROR", "", "", "", "", "", "", "", err])
        print(f"\nResumen global: {ruta}")


if __name__ == "__main__":
    main()
