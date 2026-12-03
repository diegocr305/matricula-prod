# -*- coding: utf-8 -*-
"""
HERRAMIENTA 15 — VALIDAR en lote los alumnos con matrícula del año contra ValidaAlumnoSige (steering 22).
DRY-RUN por defecto: solo LEE la base (transacción READ ONLY) y muestra cuántos alumnos consultaría y de qué
colegios. No construye el cliente, no usa credenciales y no hace llamadas de red.
Con --apply consulta getValidación uno por uno (pausa entre llamadas) y escribe un CSV con los alumnos que SIGE
devolvió con código 2 (identificación no corresponde), 4 (sin ficha SIGE) o 5 (RUN no válido) para revisión.
Requiere credenciales del convenio en el entorno (SIGE_WS_*); sin ellas termina con error. No escribe en la BD.
Los alumnos con IPE (sin RUN) no se consultan: se cuentan aparte. Las credenciales nunca se imprimen.
Uso (desde backend/)
====================
    python produccion/15_validar_alumnos_sige.py --establecimiento 17 --limite 5          # DRY-RUN
    python produccion/15_validar_alumnos_sige.py --apply --establecimiento 17 --anio 2027
"""
import argparse
import csv
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CODIGOS_REVISION = (2, 4, 5)
SALIDA_DEFECTO = Path(__file__).resolve().parent / "salida"

SQL_ALUMNOS = """
SELECT DISTINCT ON (e.id_estudiante)
       e.run_ipe, e.nombres, e.apellido_paterno, e.apellido_materno, est.rbd, m.curso
FROM matriculas.matricula m
JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante
JOIN matriculas.establecimiento est ON est.id_establecimiento = m.id_establecimiento
WHERE m.anio_escolar = %s AND COALESCE(m.estado, '') <> 'Anulada'
  {filtro}
ORDER BY e.id_estudiante, m.fecha_matricula DESC NULLS LAST, m.id_matricula DESC
"""


def cargar_alumnos(anio: int, establecimiento=None, limite=None) -> list:
    """Lee los alumnos (READ ONLY). Cada fila: dict run_ipe, nombres, apellido_paterno, apellido_materno, rbd, curso."""
    from database import get_db_connection
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SET TRANSACTION READ ONLY")
        params = [anio]
        filtro = ""
        if establecimiento is not None:
            filtro = "AND m.id_establecimiento = %s"
            params.append(establecimiento)
        cur.execute(SQL_ALUMNOS.format(filtro=filtro), params)
        filas = [dict(zip(("run_ipe", "nombres", "apellido_paterno", "apellido_materno", "rbd", "curso"), f))
                 for f in cur.fetchall()]
    finally:
        conn.rollback()
        cur.close()
        conn.close()
    return filas[:limite] if limite else filas


def seleccionar(filas: list, limite=None) -> tuple:
    """(consultables [(fila, (numero, dv))], cantidad con IPE o RUN no utilizable, faltan_nombres).
    Solo valores que pasan el validador de RUN; un IPE nunca se envía con un RUN inventado."""
    from services.sige_ws.xml_builders import partir_run
    consultables, sin_run, sin_nombre = [], 0, 0
    for f in filas:
        run = partir_run(f.get("run_ipe"))
        if run is None:
            sin_run += 1
        elif not (f.get("nombres") and f.get("apellido_paterno") and f.get("apellido_materno")):
            sin_nombre += 1  # SIGE exige nombres y ambos apellidos no vacíos
        else:
            consultables.append((f, run))
    return (consultables[:limite] if limite else consultables), sin_run, sin_nombre


def escribir_csv(ruta: Path, filas: list) -> None:
    """CSV UTF-8 con BOM y ';' (Excel en español). Columnas: run, nombres, rbd, curso, codigo, glosa."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["run", "nombres", "rbd", "curso", "codigo", "glosa"])
        for r in filas:
            w.writerow([r["run"], r["nombres"], r["rbd"], r["curso"], r["codigo"], r["glosa"]])


def validar(cliente, consultables: list, pausa: float, sleep=time.sleep, progreso=None) -> tuple:
    """Consulta uno por uno respetando la pausa. Devuelve (filas de revisión, conteo por código, errores)."""
    revision, conteo, errores = [], Counter(), 0
    for i, (f, run) in enumerate(consultables):
        if i and pausa > 0:
            sleep(pausa)
        try:
            r = cliente.valida_alumno(run, f["nombres"], f["apellido_paterno"], f["apellido_materno"])
        except Exception as e:  # error de red/HTTP: se cuenta y se sigue; el mensaje no lleva credenciales
            errores += 1
            if progreso:
                progreso(f"  error en una consulta: {type(e).__name__}")
            continue
        conteo[r.codigo] += 1
        if r.codigo in CODIGOS_REVISION:
            revision.append({
                "run": f"{run[0]}-{run[1]}", "nombres": f"{f['nombres']} {f['apellido_paterno']} {f['apellido_materno']}",
                "rbd": f.get("rbd"), "curso": f.get("curso"), "codigo": r.codigo, "glosa": r.glosa,
            })
    return revision, conteo, errores


def main(argv=None, leer=cargar_alumnos, sleep=time.sleep, fabrica_cliente=None, salida=print) -> int:
    ap = argparse.ArgumentParser(description="Valida alumnos con matrícula contra ValidaAlumnoSige (DRY-RUN por defecto).")
    ap.add_argument("--anio", type=int, default=date.today().year)
    ap.add_argument("--establecimiento", type=int, help="id_establecimiento (omitir = todos)")
    ap.add_argument("--limite", type=int, help="máximo de alumnos a consultar")
    ap.add_argument("--pausa", type=float, default=None, help="segundos entre llamadas (defecto SIGE_WS_PAUSA_S)")
    ap.add_argument("--apply", action="store_true", help="consulta realmente a SIGE (requiere credenciales)")
    ap.add_argument("--salida", type=Path, help="ruta del CSV de revisión")
    a = ap.parse_args(argv)

    filas = leer(a.anio, a.establecimiento, None)
    consultables, sin_run, sin_nombre = seleccionar(filas, a.limite)
    colegios = Counter(f.get("rbd") for f, _ in consultables)
    salida(f"Año {a.anio}: {len(filas)} alumnos con matrícula; {len(consultables)} a consultar en {len(colegios)} colegio(s); "
           f"{sin_run} con IPE o RUN no utilizable (no se consultan); {sin_nombre} sin nombres/apellidos completos.")
    for rbd, n in colegios.most_common(10):
        salida(f"  RBD {rbd}: {n}")

    if not a.apply:
        salida("DRY-RUN: no se hizo ninguna llamada a SIGE. Use --apply (con credenciales en el entorno) para consultar.")
        return 0

    from services.sige_ws import cliente as cliente_mod
    cfg = cliente_mod.cargar_config()
    if not cfg.configurado:
        salida("ERROR: integración SIGE no configurada. Faltan variables: " + ", ".join(cfg.faltantes()))
        return 2
    cliente = (fabrica_cliente or cliente_mod.obtener_cliente)()
    pausa = cfg.pausa_s if a.pausa is None else a.pausa
    salida(f"Consultando en ambiente '{cfg.ambiente}' con pausa de {pausa}s entre llamadas...")
    revision, conteo, errores = validar(cliente, consultables, pausa, sleep, salida)
    ruta = a.salida or SALIDA_DEFECTO / f"validacion_sige_{a.anio}.csv"
    escribir_csv(ruta, revision)
    salida("Resultado por código: " + (", ".join(f"{k}={v}" for k, v in sorted(conteo.items())) or "sin respuestas")
           + f"; errores de comunicación: {errores}.")
    salida(f"{len(revision)} alumno(s) para revisión (códigos 2, 4 y 5) escritos en {ruta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
