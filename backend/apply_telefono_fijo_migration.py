"""Migración: teléfono fijo opcional del apoderado (además del móvil en `telefono`).

Idempotente y aditiva (columna NULL, no toca datos). DRY-RUN por defecto; --apply para guardar.
  python apply_telefono_fijo_migration.py
  python apply_telefono_fijo_migration.py --apply
Se guarda en 9 dígitos nacionales (ej. 322345678), validado con telefonos.validar_telefono_cl(tipo='fijo').
"""
import sys

from database import get_db_connection

SQL = "ALTER TABLE matriculas.apoderado ADD COLUMN IF NOT EXISTS telefono_fijo varchar(20);"


def main():
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        print("-- apoderado.telefono_fijo")
        cur.execute(SQL)
        if aplicar:
            conn.commit()
            print("APLICADO.")
        else:
            conn.rollback()
            print("DRY-RUN: se ejecutó y se deshizo. Use --apply para guardar.")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
