# -*- coding: utf-8 -*-
"""
HERRAMIENTA 19 - Cargar la lista de resultados SAE (Sistema de Admision Escolar) de un colegio (steering 27).
DRY-RUN por defecto: lee el archivo, abre la base en transaccion READ ONLY y muestra que haria. --apply escribe
(reemplaza la lista vigente del mismo anio y colegio, deja bitacora en sae_carga). El archivo SAE no se versiona.
Requiere apply_sae_admision_migration.py aplicada para --apply.

Formatos: .xlsx/.xls (descarga por colegio: RBD y anio salen del nombre) y .csv (descarga masiva
lista_admision_<RBD>_<fecha>.csv: RBD de la columna rbd, validado contra el nombre; el anio escolar se indica con
--anio porque el del nombre es la fecha de descarga).

Uso (desde backend/)
====================
    python produccion/19_cargar_lista_sae.py --archivo "<archivo.xlsx o .csv>" --solo-parser   # sin BD
    python produccion/19_cargar_lista_sae.py --archivo "<archivo.xlsx>"                            # DRY-RUN
    python produccion/19_cargar_lista_sae.py --archivo "<archivo.xlsx>" --apply
    python produccion/19_cargar_lista_sae.py --carpeta "<carpeta con CSV>" --anio 2027 [--apply]   # un colegio por archivo
    python produccion/19_cargar_lista_sae.py --purgar-contactos --anio 2027 [--apply]
Opciones: --establecimiento ID (solo con un archivo; por defecto el del RBD), --anio N (obligatorio en CSV).
Con una carpeta cada archivo va en su propia transaccion (un error no afecta a los demas) y al final se imprime un
resumen por colegio (conteos por estado, invalidas, RBD no encontrado). Nunca imprime RUN, nombres ni contactos.
--purgar-contactos pone en NULL celular y email de los apoderados en sae_resultado del anio (plan: a mas tardar
el 31 de marzo del anio escolar).
"""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import HTTPException  # noqa: E402

from services import sae_parser  # noqa: E402

ESTADOS_CON_PROBLEMA = ("error", "ilegible", "sin filas validas", "RBD no encontrado", "RBD distinto")


def _archivos(ruta: str) -> list:
    p = Path(ruta)
    if p.is_dir():
        return sorted(f for f in p.iterdir()
                      if f.suffix.lower() in (".xlsx", ".xlsm", ".xls", ".csv") and not f.name.startswith("~$"))
    return [p]


def _imprimir(nombre: str, parsed: dict) -> None:
    r = parsed["resumen"]
    print(f"Archivo: {nombre}")
    print(f"  RBD: {parsed['rbd']}  Anio: {parsed['anio']}  Colegio: {parsed['nombre_colegio']}")
    print(f"  Alumnos: {r['total']}  continua: {r['continua']}  nuevo: {r['nuevo']}  se_va: {r['se_va']}  "
          f"desconocido: {r['desconocido']}  invalidas: {r['invalidas']}")
    for t, n in r["estados_desconocidos"].items():
        print(f"  Estado no reconocido: {t!r} x {n}")
    for i in parsed["invalidas"][:20]:
        print(f"  Fila {i['fila']} invalida: {i['motivo']}")


def _purgar(anio: int, aplicar: bool) -> None:
    from database import get_db_connection
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not aplicar:
            cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("SELECT count(*) FROM sae_resultado WHERE anio = %s AND (apoderado_celular IS NOT NULL OR apoderado_email IS NOT NULL)", (anio,))
        n = cur.fetchone()[0]
        print(f"Filas con contactos del anio {anio}: {n}")
        if aplicar:
            cur.execute("UPDATE sae_resultado SET apoderado_celular = NULL, apoderado_email = NULL WHERE anio = %s", (anio,))
            conn.commit()
            print("APLICADO: contactos puestos en NULL.")
        else:
            conn.rollback()
            print("DRY-RUN: no se escribio nada. Use --apply para purgar.")
    finally:
        cur.close()
        conn.close()


def _cargar(archivo: Path, establecimiento, anio_opt, aplicar: bool) -> tuple:
    """Carga un archivo en su propia transaccion. Devuelve (codigo_salida, resumen_del_archivo)."""
    res = {"archivo": archivo.name, "rbd": None, "estado": "error", "total": 0, "continua": 0, "nuevo": 0, "se_va": 0,
           "desconocido": 0, "invalidas": 0}
    contenido = archivo.read_bytes()
    try:
        parsed = sae_parser.leer_lista_sae(contenido, archivo.name, anio_opt)
    except HTTPException as e:
        print(f"Archivo: {archivo.name}\n  ERROR: {e.detail}")
        res["estado"] = "ilegible"
        return 1, res
    _imprimir(archivo.name, parsed)
    res["rbd"] = parsed["rbd"]
    res.update({k: parsed["resumen"][k] for k in ("total", "continua", "nuevo", "se_va", "desconocido", "invalidas")})
    anio = parsed["anio"] or anio_opt
    if not anio or not parsed["rbd"]:
        print("ERROR: falta el RBD o el anio; no renombre el archivo o indique --anio (obligatorio en CSV).")
        return 1, res
    if not parsed["filas"]:
        print("ERROR: ninguna fila valida.")
        res["estado"] = "sin filas validas"
        return 1, res
    from database import get_db_connection
    from services import sae_service
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not aplicar:
            cur.execute("SET TRANSACTION READ ONLY")
        if establecimiento:
            cur.execute("SELECT id_establecimiento, rbd, nombre FROM establecimiento WHERE id_establecimiento = %s", (establecimiento,))
        else:
            cur.execute("SELECT id_establecimiento, rbd, nombre FROM establecimiento WHERE rbd = %s", (str(parsed["rbd"]),))
        est = cur.fetchone()
        if not est:
            print("ERROR: establecimiento no encontrado.")
            res["estado"] = "RBD no encontrado"
            return 1, res
        if str(est[1]).strip() != str(parsed["rbd"]).strip():
            print(f"ERROR: el archivo es del RBD {parsed['rbd']} y el establecimiento es el RBD {est[1]}.")
            res["estado"] = "RBD distinto"
            return 1, res
        sha = hashlib.sha256(contenido).hexdigest()
        vigente = sae_service.obtener_lista_vigente(cur, anio, est[0])
        print(f"Colegio destino: {est[2]} (id {est[0]}). Lista vigente actual: {'si' if vigente else 'no'}.")
        if vigente and vigente["sha256"] == sha:
            print("Sin cambios: el mismo archivo ya esta cargado.")
            res["estado"] = "sin cambios"
            return 0, res
        if not aplicar:
            print("DRY-RUN: no se escribio nada. Use --apply para cargar (reemplaza la lista vigente).")
            res["estado"] = "dry-run (reemplaza)" if vigente else "dry-run (nueva)"
            return 0, res
        sae_service._exigir_migracion(cur)
        id_carga = sae_service.escribir_carga(cur, anio, est[0], archivo.name, sha, parsed, None)
        conn.commit()
        print(f"APLICADO: carga {id_carga} con {parsed['resumen']['total']} alumnos.")
        res["estado"] = "cargada"
        return 0, res
    except Exception as e:
        conn.rollback()
        print(f"ERROR al cargar (se deshizo la transaccion de este colegio): {type(e).__name__}")
        res["estado"] = "error"
        return 1, res
    finally:
        cur.close()
        conn.close()


def _resumen_final(resumenes: list, aplicar: bool) -> None:
    print("\n=== RESUMEN POR COLEGIO ===" + ("" if aplicar else " (DRY-RUN)"))
    print("RBD     estado                  total continua nuevo se_va desconocido invalidas")
    for r in resumenes:
        print(f"{str(r['rbd']):<7} {r['estado'][:22]:<23} {r['total']:>5} {r['continua']:>8} {r['nuevo']:>5} {r['se_va']:>5} "
              f"{r['desconocido']:>10} {r['invalidas']:>9}")
    con_problema = [r for r in resumenes if r["estado"] in ESTADOS_CON_PROBLEMA]
    print(f"Archivos: {len(resumenes)}  con problema: {len(con_problema)}")
    for r in con_problema:
        print(f"  {r['archivo']}: {r['estado']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archivo", help="un archivo (.xlsx o .csv) o una carpeta")
    ap.add_argument("--carpeta", help="carpeta con un archivo por colegio (cada uno en su propia transaccion)")
    ap.add_argument("--establecimiento", type=int)
    ap.add_argument("--anio", type=int)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--solo-parser", action="store_true", help="solo lee el archivo, no abre la BD")
    ap.add_argument("--purgar-contactos", action="store_true")
    a = ap.parse_args()
    if a.purgar_contactos:
        if not a.anio:
            print("ERROR: --purgar-contactos requiere --anio.")
            return 1
        _purgar(a.anio, a.apply)
        return 0
    ruta = a.carpeta or a.archivo
    if not ruta:
        print("ERROR: indique --archivo o --carpeta.")
        return 1
    archivos = _archivos(ruta)
    if not archivos:
        print("ERROR: no hay archivos para procesar.")
        return 1
    codigo, resumenes = 0, []
    for f in archivos:
        if a.solo_parser:
            try:
                _imprimir(f.name, sae_parser.leer_lista_sae(f.read_bytes(), f.name, a.anio))
            except HTTPException as e:
                print(f"Archivo: {f.name}\n  ERROR: {e.detail}")
                codigo = 1
        else:
            c, r = _cargar(f, a.establecimiento if len(archivos) == 1 else None, a.anio, a.apply)
            codigo = max(codigo, c)
            resumenes.append(r)
    if len(resumenes) > 1:
        _resumen_final(resumenes, a.apply)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
