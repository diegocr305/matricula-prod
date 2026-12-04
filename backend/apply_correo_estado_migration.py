"""Migracion: correo automatico al apoderado al quedar Firmada la matricula e invitacion a firmar en SIMPLE (steering 26).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_correo_estado_migration.py
  python apply_correo_estado_migration.py --apply
Agrega columnas NULL a matriculas.matricula (no crea tablas, no usa RLS nueva) y un indice parcial.
Con --apply marca como YA notificadas las matriculas que hoy estan Firmadas, para que al activar
CORREO_ESTADO_AUTOMATICO no salga una rafaga de correos por el historico.
"""
import sys
from database import get_db_connection

SQL = [
    ("columnas de correo por estado e invitacion a firmar", """
ALTER TABLE matriculas.matricula
    ADD COLUMN IF NOT EXISTS correo_estado_enviado_en timestamptz,
    ADD COLUMN IF NOT EXISTS correo_estado_error text,
    ADD COLUMN IF NOT EXISTS correo_estado_intentos integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS invitacion_firma_enviada_en timestamptz,
    ADD COLUMN IF NOT EXISTS invitacion_firma_destino text;"""),
    ("indice parcial de matriculas Firmadas sin correo", """
CREATE INDEX IF NOT EXISTS idx_matricula_firmada_sin_correo ON matriculas.matricula (id_matricula)
    WHERE estado_renovacion = 'Firmada' AND correo_estado_enviado_en IS NULL;"""),
]
# Solo se ejecuta con --apply: el historico ya Firmado no recibe correo retroactivo.
SQL_MARCAR_HISTORICO = """
UPDATE matriculas.matricula SET correo_estado_enviado_en = now()
WHERE estado_renovacion = 'Firmada' AND correo_estado_enviado_en IS NULL"""


def main():
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        for nombre, sql in SQL:
            print(f"-- {nombre}")
            cur.execute(sql)
        if aplicar:
            print("-- marcar como notificadas las matriculas ya Firmadas")
            cur.execute(SQL_MARCAR_HISTORICO)
            print(f"   filas marcadas: {cur.rowcount}")
            conn.commit()
            print("APLICADO.")
        else:
            cur.execute("SELECT count(*) FROM matriculas.matricula WHERE estado_renovacion = 'Firmada'")
            print(f"   (con --apply se marcarian como notificadas {cur.fetchone()[0]} matriculas Firmadas)")
            conn.rollback()
            print("DRY-RUN: se ejecuto dentro de una transaccion y se deshizo. Use --apply para guardar.")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
