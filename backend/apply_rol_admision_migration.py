"""Migración: admitir el rol Admision_SLEP en el CHECK de `rol` (si existe).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_rol_admision_migration.py
  python apply_rol_admision_migration.py --apply
Si usuario / acceso_establecimiento tiene un CHECK sobre `rol` que no menciona 'admision_slep',
se reemplaza por uno que admite todos los alias del catálogo (roles._ALIAS_INDEX). No escribe datos.
"""
import sys

TABLAS_CON_ROL = ("usuario", "acceso_establecimiento")
ROL_NUEVO = "admision_slep"


def definicion_admite_admision(definicion: str) -> bool:
    """True si el CHECK existente ya menciona el rol nuevo."""
    return ROL_NUEVO in (definicion or "").lower()


def main():
    import apply_acceso_curso_migration as base  # perezoso, igual que database
    from database import get_db_connection

    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        for tabla in TABLAS_CON_ROL:
            cur.execute(base.SQL_CHECKS_ROL, (tabla,))
            checks = cur.fetchall()
            if not checks:
                print(f"-- {tabla}: sin CHECK sobre rol (nada que ajustar)")
                continue
            for nombre, definicion in checks:
                print(f"-- {tabla}: CHECK {nombre} = {definicion}")
                if definicion_admite_admision(definicion):
                    print("   ya admite Admision_SLEP")
                    continue
                print("   NO admite Admision_SLEP: " + ("se reemplaza." if aplicar else "se reemplazaría con --apply."))
                if aplicar:
                    cur.execute(f'ALTER TABLE matriculas.{tabla} DROP CONSTRAINT "{nombre}"')
                    cur.execute(base.sql_check_rol(tabla))
        if aplicar:
            conn.commit()
            print("APLICADO.")
        else:
            conn.rollback()
            print("DRY-RUN: se ejecutó dentro de una transacción y se deshizo. Use --apply para guardar.")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
