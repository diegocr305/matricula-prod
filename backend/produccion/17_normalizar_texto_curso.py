# -*- coding: utf-8 -*-
"""
HERRAMIENTA 17: normalizar el texto de `matricula.curso` al texto canonico (DRY-RUN por defecto).

Problema: `matricula.curso` es texto libre. Las pre-matriculas 2027 del 1520 (apply_prematricula_2027.py) se crearon con
'1° medio A' (minuscula) y 2026 usa '1° Medio A'; los desplegables de curso mostraban ambos como si fueran dos cursos.

Que hace:
  - Calcula para cada fila de `matricula` el texto canonico (services.utils.normalizar_texto_curso).
  - Informa por ANIO y COLEGIO cuantas filas tienen un texto distinto del canonico y los pares texto -> canonico.
  - Con --apply actualiza SOLO los anios/colegios indicados (por defecto: anio 2027 del RBD 1520) y, en la misma
    transaccion, agrega el texto canonico a `curso.curso_textos` de los cursos afectados (el texto viejo se conserva
    en curso_textos: no se pierde ninguna union).
  - NO toca el historico (anios anteriores al actual) ni otros colegios salvo que se pida explicitamente con --anios/--rbd.
    Decision documentada: el script CONSIDERA TODO el sistema en el informe, pero solo ESCRIBE donde se le indica; el
    historico 2022-2025 es dato real de SIGE y su texto se corrige solo si el dueno lo decide con --anios.

Uso (desde backend/):
    python produccion/17_normalizar_texto_curso.py                       # DRY-RUN: informe de todo el sistema
    python produccion/17_normalizar_texto_curso.py --apply               # aplica 2027 del RBD 1520
    python produccion/17_normalizar_texto_curso.py --apply --anios 2026 2027 --rbd 1520
    python produccion/17_normalizar_texto_curso.py --apply --anios 2027 --todos-los-colegios
"""
import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from database import get_db_connection, close_db_pool  # noqa: E402
from services.utils import normalizar_texto_curso  # noqa: E402

ANIOS_DEFECTO = [2027]
RBD_DEFECTO = "1520"


def propuestas(filas):
    """filas: (anio, id_establecimiento, curso, cantidad). Devuelve lista de dicts con las que cambian de texto."""
    cambios = []
    for anio, id_est, curso, cantidad in filas:
        if curso is None:
            continue
        canonico = normalizar_texto_curso(curso)
        if canonico and canonico != curso:
            cambios.append({"anio": anio, "id_establecimiento": id_est, "curso": curso, "canonico": canonico, "filas": cantidad})
    return cambios


def seleccionar(cambios, anios, id_estudiantes_est):
    """Subconjunto que se escribiria: anios indicados y colegios indicados (None = todos)."""
    return [c for c in cambios if c["anio"] in anios and (id_estudiantes_est is None or c["id_establecimiento"] in id_estudiantes_est)]


def main():
    ap = argparse.ArgumentParser(description="Normaliza matricula.curso al texto canonico (DRY-RUN por defecto)")
    ap.add_argument("--apply", action="store_true", help="Escribe los cambios (si no, DRY-RUN)")
    ap.add_argument("--anios", type=int, nargs="+", default=ANIOS_DEFECTO, help="Anios a escribir (defecto: 2027)")
    ap.add_argument("--rbd", nargs="+", default=[RBD_DEFECTO], help="RBD de los colegios a escribir (defecto: 1520)")
    ap.add_argument("--todos-los-colegios", action="store_true", help="Escribe en todos los colegios de los anios indicados")
    ap.add_argument("--confirmo-respaldo", action="store_true", help="Obligatorio con --apply si se escribe un anio anterior al 2027")
    args = ap.parse_args()

    modo = "APLICAR" if args.apply else "DRY-RUN (no escribe)"
    print("=" * 64)
    print(f"NORMALIZAR TEXTO DE CURSO - Modo: {modo}")
    print("=" * 64)
    if args.apply and min(args.anios) < 2027 and not args.confirmo_respaldo:
        print("BLOQUEADO: corregir anios anteriores al 2027 toca el historico. Haga un respaldo (01_respaldo.py) y pase --confirmo-respaldo.")
        sys.exit(1)

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_establecimiento, rbd, nombre FROM matriculas.establecimiento")
        colegios = {r[0]: (str(r[1]), r[2]) for r in cur.fetchall()}
        cur.execute("""SELECT anio_escolar, id_establecimiento, curso, COUNT(*) FROM matriculas.matricula
                       WHERE curso IS NOT NULL GROUP BY anio_escolar, id_establecimiento, curso""")
        filas = cur.fetchall()
        cambios = propuestas(filas)

        print(f"\nTextos de curso distintos en el sistema: {len(filas)}; con texto no canonico: {len(cambios)} "
              f"({sum(c['filas'] for c in cambios)} matriculas).")
        por_anio = Counter()
        for c in cambios:
            por_anio[c["anio"]] += c["filas"]
        print("\nMatriculas con texto no canonico, por anio:")
        for anio in sorted(por_anio):
            print(f"  {anio}: {por_anio[anio]}")
        por_colegio = defaultdict(int)
        for c in cambios:
            por_colegio[(c["anio"], c["id_establecimiento"])] += c["filas"]
        print("\nPor anio y colegio (RBD):")
        for (anio, id_est), n in sorted(por_colegio.items()):
            rbd, nombre = colegios.get(id_est, ("?", "?"))
            print(f"  {anio}  RBD {rbd:<6} {nombre[:40]:<40} {n}")

        ids_escritura = None if args.todos_los_colegios else {i for i, (rbd, _n) in colegios.items() if rbd in set(args.rbd)}
        elegidos = seleccionar(cambios, set(args.anios), ids_escritura)
        alcance = "todos los colegios" if args.todos_los_colegios else "RBD " + ", ".join(args.rbd)
        print(f"\nSe {'ESCRIBIRIAN' if not args.apply else 'ESCRIBEN'} (anios {sorted(args.anios)}, {alcance}): "
              f"{len(elegidos)} textos, {sum(c['filas'] for c in elegidos)} matriculas.")
        for c in sorted(elegidos, key=lambda x: (x["anio"], x["id_establecimiento"], x["curso"])):
            print(f"  {c['anio']} RBD {colegios.get(c['id_establecimiento'], ('?',))[0]}: {c['curso']!r} -> {c['canonico']!r} ({c['filas']})")
        fuera = [c for c in cambios if c not in elegidos]
        if fuera:
            print(f"\nNo se tocan (fuera del alcance indicado): {len(fuera)} textos, {sum(c['filas'] for c in fuera)} matriculas.")

        if not args.apply:
            print("\nDRY-RUN: no se escribio nada. Use --apply para aplicar lo de la seccion 'Se ESCRIBIRIAN'.")
            return

        cur.execute("SELECT to_regclass('matriculas.curso') IS NOT NULL")
        hay_curso = bool(cur.fetchone()[0])
        if not hay_curso:
            print("Aviso: no existe matriculas.curso (migracion de estructura academica pendiente): solo se actualiza matricula.")
        total = 0
        for c in elegidos:
            cur.execute("UPDATE matriculas.matricula SET curso = %s WHERE anio_escolar = %s AND id_establecimiento = %s AND curso = %s",
                        (c["canonico"], c["anio"], c["id_establecimiento"], c["curso"]))
            total += cur.rowcount
            if hay_curso:
                cur.execute("""UPDATE matriculas.curso SET curso_textos = array_append(curso_textos, %s)
                               WHERE anio = %s AND id_establecimiento = %s AND curso_clave = %s AND NOT (%s = ANY(curso_textos))""",
                            (c["canonico"], c["anio"], c["id_establecimiento"], normalizar_clave(c["canonico"]), c["canonico"]))
        conn.commit()
        print(f"\nAPLICADO: {total} matriculas actualizadas.")
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
        close_db_pool()


def normalizar_clave(texto):
    from alcance_cursos import clave_curso
    return clave_curso(texto)


if __name__ == "__main__":
    main()
