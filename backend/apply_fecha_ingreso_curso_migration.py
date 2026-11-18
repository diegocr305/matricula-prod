"""Agrega matricula.fecha_ingreso_curso.

Contexto: SIGE entrega "Fecha Ingreso al Curso" (fecha en que el alumno entró a SU CURSO ACTUAL).
La norma (Res. Ex. 0030/2021, 5.1) ordena el registro por la fecha de MATRÍCULA en el
establecimiento, independiente del curso. Eran dos datos distintos guardados en una sola columna:

  - fecha_matricula      -> fecha de entrada al establecimiento (sirve al orden del correlativo).
  - fecha_ingreso_curso  -> fecha de entrada al curso actual (dato de SIGE; cambia con el cambio de curso).

Migración idempotente. DRY-RUN por defecto; --apply para escribir.
Relleno inicial: fecha_ingreso_curso = fecha_matricula en las filas existentes, porque hasta
hoy esa columna se llenaba con la "Fecha Incorporación Curso" de SIGE (importador) o con la fecha
de matrícula (alta manual). Solo rellena donde está vacía.

    python apply_fecha_ingreso_curso_migration.py
    python apply_fecha_ingreso_curso_migration.py --apply
"""
import sys

from database import get_db_connection


def main(apply: bool) -> None:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = 'matricula'
              AND column_name = 'fecha_ingreso_curso'
            """
        )
        existe = cur.fetchone() is not None
        print(f"Columna matricula.fecha_ingreso_curso: {'ya existe' if existe else 'NO existe (se creará)'}")

        if existe:
            cur.execute("SELECT count(*) FROM matricula WHERE fecha_ingreso_curso IS NULL AND fecha_matricula IS NOT NULL")
            por_rellenar = cur.fetchone()[0]
        else:
            cur.execute("SELECT count(*) FROM matricula WHERE fecha_matricula IS NOT NULL")
            por_rellenar = cur.fetchone()[0]
        print(f"Filas a rellenar con fecha_matricula: {por_rellenar}")

        if not apply:
            print("DRY-RUN: no se escribió nada. Use --apply para aplicar.")
            return

        cur.execute("ALTER TABLE matricula ADD COLUMN IF NOT EXISTS fecha_ingreso_curso DATE")
        cur.execute(
            "UPDATE matricula SET fecha_ingreso_curso = fecha_matricula "
            "WHERE fecha_ingreso_curso IS NULL AND fecha_matricula IS NOT NULL"
        )
        print(f"Filas rellenadas: {cur.rowcount}")
        conn.commit()
        print("Aplicado.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main("--apply" in sys.argv)
