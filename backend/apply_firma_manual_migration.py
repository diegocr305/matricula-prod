"""Migracion: firma manual (papel) de la matricula (steering 06 y 05).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_firma_manual_migration.py
  python apply_firma_manual_migration.py --apply
Agrega columnas NULL a matriculas.matricula (no crea tablas ni toca datos existentes):
  ruta_documento_firma_manual (escaneo de la ficha firmada), firma_manual_por (usuario) y firma_manual_en (fecha).
Sin estas columnas, POST /matriculas/{id}/firma-manual responde 503 nombrando este script.
"""
import sys
from database import get_db_connection

SQL = [
    ("columnas de firma manual en matricula", """
ALTER TABLE matriculas.matricula
    ADD COLUMN IF NOT EXISTS ruta_documento_firma_manual VARCHAR(500),
    ADD COLUMN IF NOT EXISTS firma_manual_por INTEGER REFERENCES matriculas.usuario(id_usuario),
    ADD COLUMN IF NOT EXISTS firma_manual_en timestamptz;"""),
]


def main():
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        for nombre, sql in SQL:
            print(f"-- {nombre}")
            cur.execute(sql)
        if aplicar:
            conn.commit()
            print("APLICADO.")
        else:
            conn.rollback()
            print("DRY-RUN: se ejecuto dentro de una transaccion y se deshizo. Use --apply para guardar.")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
