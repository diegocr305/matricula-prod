# -*- coding: utf-8 -*-
"""
HERRAMIENTA 14 — CARGA de calificaciones finales históricas desde la nómina SIGE. DRY-RUN por defecto.
Lee la nómina de calificaciones (HTML con extensión .xls; ver services/nomina_notas_parser.py), resuelve:
  estudiante      por run_ipe (normalizado, sin puntos ni guion)
  establecimiento por RBD
  curso           por (año, establecimiento, tipo de enseñanza, grado, letra); si no existe se crea (mismo criterio
                  de 13_poblar_cursos.py: textos de matricula.curso del grupo; si no hay, 'Desc Grado + letra')
  asignatura      por cod_subsector; las que faltan se crean con 'Desc Subsector'
y hace UPSERT en calificacion_final por (id_estudiante, anio, cod_subsector). Las asignaturas conceptuales
(MB/B/S/I) se guardan como concepto con nota NULL, nunca como 0. Los alumnos sin match se omiten y se listan.
El DRY-RUN solo LEE (transacción READ ONLY). Si las tablas nuevas aún no existen, informa los conteos del archivo.
Para --apply se requiere haber aplicado apply_estructura_academica_migration.py y apply_calificaciones_migration.py.

Uso (desde backend/)
====================
    python produccion/14_cargar_notas_historicas.py                       # DRY-RUN, archivo de ejemplo
    python produccion/14_cargar_notas_historicas.py --archivo "<xls o carpeta>"
    python produccion/14_cargar_notas_historicas.py --archivo "<xls o carpeta>" --apply
"""
import argparse
import importlib.util
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
import alcance_cursos  # noqa: E402
from services.nomina_notas_parser import parsear_nomina  # noqa: E402

_RELATIVO = Path("csv pruebas") / "libro-digital" / "sige-web-service" / "acta-notas" / "nomina_calificaciones2025_310 (3).xls"
# Los datos de ejemplo no se versionan: en un worktree viven en el repositorio principal (dos niveles arriba de .worktrees).
ARCHIVO_EJEMPLO = next((b / _RELATIVO for b in (BACKEND.parent, BACKEND.parent.parent.parent) if (b / _RELATIVO).exists()),
                       BACKEND.parent / _RELATIVO)
LOTE = 500
RUN_NORMALIZADO = "REPLACE(REPLACE(REPLACE(UPPER(run_ipe), '.', ''), '-', ''), ' ', '')"

SQL_UPSERT_ASIGNATURA = "INSERT INTO matriculas.asignatura (cod_subsector, nombre) VALUES %s ON CONFLICT (cod_subsector) DO NOTHING"
SQL_UPSERT_CURSO = """
INSERT INTO matriculas.curso
    (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, curso_clave, curso_etiqueta, curso_textos)
VALUES %s
ON CONFLICT (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra) DO NOTHING"""
SQL_UPSERT_NOTA = """
INSERT INTO matriculas.calificacion_final
    (id_estudiante, anio, id_establecimiento, id_curso, cod_tipo_ensenanza, cod_grado, letra,
     cod_subsector, nota, concepto, eximido, fuente)
VALUES %s
ON CONFLICT (id_estudiante, anio, cod_subsector) DO UPDATE SET
    id_establecimiento = EXCLUDED.id_establecimiento, id_curso = EXCLUDED.id_curso,
    cod_tipo_ensenanza = EXCLUDED.cod_tipo_ensenanza, cod_grado = EXCLUDED.cod_grado, letra = EXCLUDED.letra,
    nota = EXCLUDED.nota, concepto = EXCLUDED.concepto, eximido = EXCLUDED.eximido,
    fuente = EXCLUDED.fuente, actualizado_en = now()"""


def listar_archivos(ruta: Path):
    if ruta.is_dir():
        return sorted(p for p in ruta.iterdir() if p.suffix.lower() in (".xls", ".html", ".htm"))
    return [ruta]


def cargar_modulo_13():
    spec = importlib.util.spec_from_file_location("poblar_cursos_13", Path(__file__).resolve().parent / "13_poblar_cursos.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def clave_curso_fila(f, id_est):
    return (f["anio"], id_est, f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"])


def etiqueta_respaldo(f):
    base = f["desc_grado"] or f"Grado {f['cod_grado']}"
    return f"{base} {f['letra']}".strip()


def existe(cur, tabla):
    cur.execute("SELECT to_regclass(%s) IS NOT NULL", (f"matriculas.{tabla}",))
    return bool(cur.fetchone()[0])


def main():
    ap = argparse.ArgumentParser(description="Carga calificaciones históricas SIGE. DRY-RUN por defecto.")
    ap.add_argument("--archivo", default=str(ARCHIVO_EJEMPLO), help="Nómina .xls (HTML) o carpeta con varias")
    ap.add_argument("--apply", action="store_true", help="Escribe en la base (si no, DRY-RUN)")
    args = ap.parse_args()

    filas, errores, total = [], [], 0
    for archivo in listar_archivos(Path(args.archivo)):
        r = parsear_nomina(archivo)
        print(f"Archivo {archivo.name}: {r['total_leidas']} filas leídas, {len(r['filas'])} válidas, {len(r['errores'])} con error")
        total += r["total_leidas"]
        filas.extend(r["filas"])
        errores.extend((archivo.name, e) for e in r["errores"])
    # Un mismo alumno-subsector-año repetido entre archivos también es duplicado: gana el último archivo.
    unicas = {}
    for f in filas:
        unicas[(f["run"], f["anio"], f["cod_subsector"])] = f
    if len(unicas) != len(filas):
        print(f"Duplicados entre archivos: {len(filas) - len(unicas)} (se toma el último)")
    filas = list(unicas.values())

    alumnos = {f["run"] for f in filas}
    cursos_archivo = {(f["anio"], f["rbd"], f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]) for f in filas}
    asig_archivo = {f["cod_subsector"]: f["desc_subsector"] for f in filas}
    conceptuales = sum(1 for f in filas if f["nota"] is None and f["concepto"])
    print(f"Notas: {len(filas)} | alumnos distintos: {len(alumnos)} | cursos: {len(cursos_archivo)} | "
          f"asignaturas: {len(asig_archivo)} | conceptuales (concepto, nota NULL): {conceptuales} | "
          f"eximidos: {sum(1 for f in filas if f['eximido'])}")
    print(f"Errores de fila: {len(errores)}")
    for nombre, e in errores[:15]:
        print(f"  - {nombre} fila {e['fila']}: {e['motivo']}")
    if any(f["nota"] is not None and f["nota"] == 0 for f in filas):
        print("ALERTA: hay notas 0 (no debería ocurrir).")

    from database import get_db_connection, close_db_pool
    from psycopg2.extras import execute_values
    try:
        conn = get_db_connection()
        cur = conn.cursor()
    except Exception as e:  # sin BD alcanzable: el DRY-RUN informa solo los conteos del archivo
        if args.apply:
            raise
        print(f"Sin conexión a la base ({type(e).__name__}): se omite el match de alumnos/cursos. DRY-RUN solo con conteos del archivo.")
        close_db_pool()
        return
    try:
        if not args.apply:
            cur.execute("SET TRANSACTION READ ONLY")  # el DRY-RUN no puede escribir ni por error
        # --- match de establecimiento y estudiante (tablas existentes)
        rbds = sorted({str(f["rbd"]) for f in filas})
        cur.execute("SELECT rbd, id_establecimiento FROM matriculas.establecimiento WHERE rbd = ANY(%s)", (rbds,))
        est_por_rbd = {int(str(r[0]).strip()): r[1] for r in cur.fetchall() if str(r[0]).strip().isdigit()}
        sin_est = sorted({f["rbd"] for f in filas if f["rbd"] not in est_por_rbd})
        cur.execute(f"SELECT {RUN_NORMALIZADO}, id_estudiante FROM matriculas.estudiante WHERE {RUN_NORMALIZADO} = ANY(%s)",
                    ([r.replace("-", "") for r in alumnos],))
        est_por_run = {r[0]: r[1] for r in cur.fetchall()}
        sin_match = sorted(r for r in alumnos if r.replace("-", "") not in est_por_run)
        print(f"Establecimientos sin match por RBD: {sin_est or 0}")
        print(f"Alumnos sin match por RUN: {len(sin_match)} de {len(alumnos)}")
        for r in sin_match[:15]:
            print(f"  - {r}")
        filas_ok = [f for f in filas if f["rbd"] in est_por_rbd and f["run"].replace("-", "") in est_por_run]
        print(f"Notas con match completo: {len(filas_ok)} de {len(filas)} | alumnos: {len({f['run'] for f in filas_ok})}")

        # --- cursos y asignaturas que habría que crear
        hay_curso, hay_asig = existe(cur, "curso"), existe(cur, "asignatura")
        hay_notas = existe(cur, "calificacion_final")
        cursos_necesarios = {clave_curso_fila(f, est_por_rbd[f["rbd"]]) for f in filas_ok}
        if hay_curso:
            cur.execute("SELECT anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra FROM matriculas.curso "
                        "WHERE anio = ANY(%s)", (sorted({c[0] for c in cursos_necesarios}),))
            cursos_existentes = {tuple(r) for r in cur.fetchall()}
        else:
            cursos_existentes = set()
        cursos_nuevos = sorted(cursos_necesarios - cursos_existentes)
        if hay_asig:
            cur.execute("SELECT cod_subsector FROM matriculas.asignatura WHERE cod_subsector = ANY(%s)", (list(asig_archivo),))
            asig_existentes = {r[0] for r in cur.fetchall()}
        else:
            asig_existentes = set()
        asig_nuevas = {c: n for c, n in asig_archivo.items() if c not in asig_existentes}
        print(f"Cursos del archivo: {len(cursos_necesarios)} | a crear: {len(cursos_nuevos)}"
              + ("" if hay_curso else " (la tabla curso aún no existe: falta apply_estructura_academica_migration.py)"))
        print(f"Asignaturas del archivo: {len(asig_archivo)} | a crear: {len(asig_nuevas)}"
              + ("" if hay_asig else " (la tabla asignatura aún no existe)"))
        if not hay_notas:
            print("La tabla calificacion_final aún no existe: falta apply_calificaciones_migration.py.")

        if not args.apply:
            cur.connection.rollback()
            print("DRY-RUN: no se escribió nada. Use --apply para cargar.")
            return
        if not (hay_curso and hay_asig and hay_notas):
            print("ABORTADO: aplique antes apply_estructura_academica_migration.py y apply_calificaciones_migration.py.")
            conn.rollback()
            sys.exit(1)

        conn.rollback()  # cierra la lectura; a partir de aquí escribe por lotes
        # asignaturas faltantes
        if asig_nuevas:
            execute_values(cur, SQL_UPSERT_ASIGNATURA, sorted((c, n or f"Subsector {c}") for c, n in asig_nuevas.items()))
            conn.commit()
        # cursos faltantes (mismos textos de matricula.curso que 13_poblar_cursos.py; respaldo: Desc Grado + letra)
        if cursos_nuevos:
            m13 = cargar_modulo_13()
            anios = sorted({c[0] for c in cursos_nuevos})
            cur.execute(m13.SQL_LECTURA.format(filtros=" AND anio_escolar = ANY(%s) AND id_establecimiento = ANY(%s)"),
                        (anios, sorted({c[1] for c in cursos_nuevos})))
            por_clave = {(c["anio"], c["id_establecimiento"], c["cod_tipo_ensenanza"], c["cod_grado"], c["letra"]): c
                         for c in m13.agrupar_cursos(cur.fetchall())[0]}
            conn.rollback()
            ejemplo = {clave_curso_fila(f, est_por_rbd[f["rbd"]]): f for f in filas_ok}
            valores = []
            for clave in cursos_nuevos:
                c = por_clave.get(clave)
                if c:
                    valores.append((*clave, c["curso_clave"], c["curso_etiqueta"], c["curso_textos"]))
                else:
                    etiqueta = etiqueta_respaldo(ejemplo[clave])
                    valores.append((*clave, alcance_cursos.clave_curso(etiqueta), etiqueta, []))
            for i in range(0, len(valores), LOTE):
                execute_values(cur, SQL_UPSERT_CURSO, valores[i:i + LOTE])
            conn.commit()
        cur.execute("SELECT anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, id_curso FROM matriculas.curso "
                    "WHERE anio = ANY(%s)", (sorted({c[0] for c in cursos_necesarios}),))
        id_curso = {tuple(r[:5]): r[5] for r in cur.fetchall()}
        conn.rollback()
        valores = []
        for f in filas_ok:
            id_est = est_por_rbd[f["rbd"]]
            valores.append((est_por_run[f["run"].replace("-", "")], f["anio"], id_est,
                            id_curso.get(clave_curso_fila(f, id_est)), f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"],
                            f["cod_subsector"], f["nota"], f["concepto"], f["eximido"], "sige_nomina"))
        for i in range(0, len(valores), LOTE):
            execute_values(cur, SQL_UPSERT_NOTA, valores[i:i + LOTE])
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
