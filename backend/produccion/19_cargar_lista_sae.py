# -*- coding: utf-8 -*-
"""
HERRAMIENTA 19 - Cargar la lista de resultados SAE (Sistema de Admision Escolar) de un colegio (steering 27).
DRY-RUN por defecto: lee el archivo, abre la base en transaccion READ ONLY y muestra que haria. --apply escribe
(reemplaza la lista vigente del mismo anio y colegio, deja bitacora en sae_carga). El archivo SAE no se versiona.
Requiere apply_sae_admision_migration.py aplicada para --apply.

Uso (desde backend/)
====================
    python produccion/19_cargar_lista_sae.py --archivo "<archivo.xlsx o carpeta>" --solo-parser   # sin BD
    python produccion/19_cargar_lista_sae.py --archivo "<archivo.xlsx>"                            # DRY-RUN
    python produccion/19_cargar_lista_sae.py --archivo "<archivo.xlsx>" --apply
    python produccion/19_cargar_lista_sae.py --purgar-contactos --anio 2027 [--apply]
Opciones: --establecimiento ID (por defecto el del RBD del nombre del archivo), --anio N.
--purgar-contactos pone en NULL celular y email de los apoderados en sae_resultado del anio (plan: a mas tardar
el 31 de marzo del anio escolar).
"""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import sae_parser  # noqa: E402


def _archivos(ruta: str) -> list:
    p = Path(ruta)
    if p.is_dir():
        return sorted(f for f in p.iterdir() if f.suffix.lower() in (".xlsx", ".xlsm", ".xls") and not f.name.startswith("~$"))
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
        print(f"  Fila {i['fila']} invalida ({i['run']}): {i['motivo']}")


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


def _cargar(archivo: Path, establecimiento, anio_opt, aplicar: bool) -> int:
    contenido = archivo.read_bytes()
    parsed = sae_parser.leer_lista_sae(contenido, archivo.name)
    _imprimir(archivo.name, parsed)
    anio = parsed["anio"] or anio_opt
    if not anio or not parsed["rbd"]:
        print("ERROR: el nombre del archivo no trae RBD y anio; no lo renombre o indique --anio.")
        return 1
    if not parsed["filas"]:
        print("ERROR: ninguna fila valida.")
        return 1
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
            return 1
        if str(est[1]).strip() != str(parsed["rbd"]).strip():
            print(f"ERROR: el archivo es del RBD {parsed['rbd']} y el establecimiento es el RBD {est[1]}.")
            return 1
        sha = hashlib.sha256(contenido).hexdigest()
        vigente = sae_service.obtener_lista_vigente(cur, anio, est[0])
        print(f"Colegio destino: {est[2]} (id {est[0]}). Lista vigente actual: {'si' if vigente else 'no'}.")
        if vigente and vigente["sha256"] == sha:
            print("Sin cambios: el mismo archivo ya esta cargado.")
            return 0
        if not aplicar:
            print("DRY-RUN: no se escribio nada. Use --apply para cargar (reemplaza la lista vigente).")
            return 0
        sae_service._exigir_migracion(cur)
        id_carga = sae_service.escribir_carga(cur, anio, est[0], archivo.name, sha, parsed, None)
        conn.commit()
        print(f"APLICADO: carga {id_carga} con {parsed['resumen']['total']} alumnos.")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archivo")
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
    if not a.archivo:
        print("ERROR: indique --archivo.")
        return 1
    archivos = _archivos(a.archivo)
    if not archivos:
        print("ERROR: no hay archivos para procesar.")
        return 1
    codigo = 0
    for f in archivos:
        if a.solo_parser:
            _imprimir(f.name, sae_parser.leer_lista_sae(f.read_bytes(), f.name))
        else:
            codigo = max(codigo, _cargar(f, a.establecimiento, a.anio, a.apply))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
