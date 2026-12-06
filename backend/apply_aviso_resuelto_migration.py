"""Migracion: avisos que se resuelven solos (campana, steering 26 y 28).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_aviso_resuelto_migration.py
  python apply_aviso_resuelto_migration.py --apply
Agrega a matriculas.aviso_usuario:
  - columna resuelto_en (timestamptz, NULL = abierto): el sistema la marca cuando el paso o la alerta ya se completo.
  - indice unico parcial uq_aviso_paso_abierto (id_usuario, tipo, enlace) sobre los avisos de pasos y alertas del proceso
    anual aun abiertos: asi consultar el estado muchas veces no duplica avisos.
No borra ni reescribe filas. Requiere apply_anulacion_matricula_migration.py aplicada antes (crea aviso_usuario).
"""
import sys
from database import get_db_connection
SQL_EXISTE_AVISO = (
    "SELECT 1 FROM information_schema.tables WHERE table_schema = 'matriculas' AND table_name = 'aviso_usuario'"
)
SQL = [
    ("columna resuelto_en", """
ALTER TABLE matriculas.aviso_usuario ADD COLUMN IF NOT EXISTS resuelto_en timestamptz;"""),
    ("indice unico de avisos de paso y alerta abiertos", """
CREATE UNIQUE INDEX IF NOT EXISTS uq_aviso_paso_abierto ON matriculas.aviso_usuario (id_usuario, tipo, enlace)
    WHERE resuelto_en IS NULL AND (tipo LIKE 'proceso_anual_paso%' OR tipo LIKE 'proceso_anual_alerta%');"""),
]
def main():
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(SQL_EXISTE_AVISO)
        if not cur.fetchone():
            print("ABORTA: falta matriculas.aviso_usuario. Aplique primero apply_anulacion_matricula_migration.py.")
            sys.exit(1)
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