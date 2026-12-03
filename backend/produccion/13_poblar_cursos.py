# -*- coding: utf-8 -*-
"""
HERRAMIENTA 13 — POBLAR la tabla curso desde las matrículas existentes. DRY-RUN por defecto.

Agrupa las matrículas (excepto Anuladas) por establecimiento, año, tipo de enseñanza, grado y letra y crea un
`curso` por grupo. matricula.curso es texto libre: el grado es matricula.cod_grado (código SIGE; el número del
texto no sirve en parvularia ni EPJA) y, si falta, el número del texto ('4°'); la letra, del final del texto o
de matricula.letra_curso (ver parseo_cursos.py). `curso_textos` guarda TODOS los textos exactos de matricula.curso del grupo, para unir sin
reescribir matricula. Los grupos sin tipo de enseñanza o sin grado determinable NO se cargan y se listan.

NO escribe en matricula. UPSERT por (anio, establecimiento, tipo, grado, letra): actualiza clave, etiqueta y
textos, y NO toca jornada ni profesor jefe. El DRY-RUN solo LEE (transacción READ ONLY).
Requiere (solo con --apply) haber aplicado apply_estructura_academica_migration.py.

Uso (desde backend/)
====================
    python produccion/13_poblar_cursos.py                        # DRY-RUN, todos los años
    python produccion/13_poblar_cursos.py --anio 2026 --anio 2027
    python produccion/13_poblar_cursos.py --establecimiento 17 --apply
"""
import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from parseo_cursos import parsear_curso  # noqa: E402

SQL_LECTURA = """
SELECT id_establecimiento, anio_escolar, cod_tipo_ensenanza, cod_grado, letra_curso, curso, COUNT(*)
FROM matriculas.matricula
WHERE curso IS NOT NULL AND btrim(curso) <> '' AND COALESCE(estado, '') <> 'Anulada'
  {filtros}
GROUP BY id_establecimiento, anio_escolar, cod_tipo_ensenanza, cod_grado, letra_curso, curso
"""
SQL_UPSERT = """
INSERT INTO matriculas.curso
    (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, curso_clave, curso_etiqueta, curso_textos)
VALUES %s
ON CONFLICT (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra) DO UPDATE SET
    curso_clave = EXCLUDED.curso_clave, curso_etiqueta = EXCLUDED.curso_etiqueta, curso_textos = EXCLUDED.curso_textos
"""
LOTE = 500


def agrupar_cursos(filas):
    """filas: (id_est, anio, cod_tipo, cod_grado_matricula, letra_matricula, texto_curso, n_matriculas).
    Devuelve (cursos, no_cargados, estadisticas). cursos: lista de dicts listos para insertar."""
    grupos = defaultdict(lambda: {"textos": Counter(), "matriculas": 0})
    no_cargados = Counter()
    est = {"filas": len(filas), "grado_texto_distinto_de_codigo": 0}
    for id_est, anio, cod_tipo, cod_grado, letra, texto, n in filas:
        if cod_tipo is None:
            no_cargados[(id_est, anio, texto, "sin tipo de enseñanza")] += n
            continue
        p = parsear_curso(texto, cod_grado, letra)
        if p is None:
            no_cargados[(id_est, anio, texto, "grado no determinable")] += n
            continue
        if cod_grado is not None and p["grado_texto"] is not None and int(cod_grado) != p["grado_texto"]:
            est["grado_texto_distinto_de_codigo"] += n
        g = grupos[(id_est, anio, cod_tipo, p["grado"], p["letra"])]
        g["textos"][texto] += n
        g["matriculas"] += n
    cursos = []
    for (id_est, anio, cod_tipo, grado, letra), g in grupos.items():
        texto_principal = g["textos"].most_common(1)[0][0]
        p = parsear_curso(texto_principal, grado, letra)
        cursos.append({
            "id_establecimiento": id_est, "anio": anio, "cod_tipo_ensenanza": cod_tipo, "cod_grado": grado,
            "letra": letra, "curso_clave": p["clave"], "curso_etiqueta": p["etiqueta"],
            "curso_textos": sorted(g["textos"]), "matriculas": g["matriculas"],
        })
    cursos.sort(key=lambda c: (c["anio"], c["id_establecimiento"], c["cod_tipo_ensenanza"], c["cod_grado"], c["letra"]))
    return cursos, no_cargados, est


def main():
    ap = argparse.ArgumentParser(description="Puebla la tabla curso desde las matrículas. DRY-RUN por defecto.")
    ap.add_argument("--apply", action="store_true", help="Escribe en la base (si no, DRY-RUN)")
    ap.add_argument("--anio", type=int, action="append", help="Limita a ese año (repetible)")
    ap.add_argument("--establecimiento", type=int, help="Limita a ese id_establecimiento")
    args = ap.parse_args()

    from database import get_db_connection, close_db_pool

    filtros, params = "", []
    if args.anio:
        filtros += " AND anio_escolar = ANY(%s)"
        params.append(args.anio)
    if args.establecimiento:
        filtros += " AND id_establecimiento = %s"
        params.append(args.establecimiento)

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not args.apply:
            cur.execute("SET TRANSACTION READ ONLY")  # el DRY-RUN no puede escribir ni por error
        cur.execute(SQL_LECTURA.format(filtros=filtros), tuple(params))
        filas = cur.fetchall()
        cursos, no_cargados, est = agrupar_cursos(filas)

        por_anio = Counter(c["anio"] for c in cursos)
        print(f"Grupos (colegio/año/tipo/curso texto) leídos: {est['filas']}")
        print(f"Cursos a cargar: {len(cursos)} en {len({c['id_establecimiento'] for c in cursos})} establecimientos")
        print("  por año: " + ", ".join(f"{a}={n}" for a, n in sorted(por_anio.items())))
        print(f"  matrículas cubiertas: {sum(c['matriculas'] for c in cursos)}")
        print(f"  cursos con más de un texto distinto: {sum(1 for c in cursos if len(c['curso_textos']) > 1)}")
        print(f"  matrículas donde el número del texto difiere de cod_grado (se usa cod_grado; parvularia/EPJA): {est['grado_texto_distinto_de_codigo']}")
        print(f"No cargados (no parseables): {len(no_cargados)} grupos, {sum(no_cargados.values())} matrículas")
        for (id_est, anio, texto, motivo), n in no_cargados.most_common(15):
            print(f"  - est {id_est} {anio} {texto!r}: {motivo} ({n} matrículas)")
        for c in cursos[:5]:
            print(f"  ej: {c['anio']} est {c['id_establecimiento']} tipo {c['cod_tipo_ensenanza']} grado {c['cod_grado']} "
                  f"letra {c['letra']!r} -> {c['curso_etiqueta']!r} {c['curso_textos']}")

        if not args.apply:
            cur.connection.rollback()
            print("DRY-RUN: no se escribió nada. Use --apply para cargar.")
            return

        cur.execute("SELECT to_regclass('matriculas.curso')")
        if not cur.fetchone()[0]:
            print("ABORTADO: falta la tabla curso. Aplique antes apply_estructura_academica_migration.py --apply.")
            conn.rollback()
            sys.exit(1)
        from psycopg2.extras import execute_values
        conn.rollback()
        valores = [
            (c["anio"], c["id_establecimiento"], c["cod_tipo_ensenanza"], c["cod_grado"], c["letra"],
             c["curso_clave"], c["curso_etiqueta"], c["curso_textos"])
            for c in cursos
        ]
        for i in range(0, len(valores), LOTE):
            execute_values(cur, SQL_UPSERT, valores[i:i + LOTE])
            conn.commit()
            print(f"  {min(i + LOTE, len(valores))}/{len(valores)}", flush=True)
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
