"""Migracion: codigos de un solo uso para recuperar el PIN por correo (steering 02).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_pin_recuperacion_migration.py
  python apply_pin_recuperacion_migration.py --apply
Crea en el schema matriculas (RLS activado sin politicas: la API publica no la ve):
  - usuario_pin_recuperacion: una fila por codigo emitido. Guarda solo el HASH del codigo (HMAC-SHA256), nunca el codigo,
    su vencimiento, los intentos de ingreso, y cuando se uso o se invalido. Auditada por trigger (valores ocultos).
Requiere apply_seguridad_acceso_migration.py y apply_auditoria_registro_migration.py aplicadas antes.
"""
import sys
from database import get_db_connection

SQL_EXISTE_FN_AUDITORIA = (
    "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
    "WHERE n.nspname = 'matriculas' AND p.proname = 'fn_auditoria_registro'"
)

SQL = [
    ("tabla usuario_pin_recuperacion", """
CREATE TABLE IF NOT EXISTS matriculas.usuario_pin_recuperacion (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    correo text NOT NULL,
    codigo_hash text NOT NULL,
    creado_en timestamptz NOT NULL DEFAULT now(),
    expira_en timestamptz NOT NULL,
    intentos integer NOT NULL DEFAULT 0 CHECK (intentos >= 0),
    usado_en timestamptz,
    invalidado_en timestamptz,
    ip text
);
CREATE INDEX IF NOT EXISTS idx_pin_recuperacion_correo ON matriculas.usuario_pin_recuperacion (correo, creado_en DESC);
ALTER TABLE matriculas.usuario_pin_recuperacion ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.usuario_pin_recuperacion;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.usuario_pin_recuperacion
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('id', 'ocultar');"""),
]


def main():
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(SQL_EXISTE_FN_AUDITORIA)
        if not cur.fetchone():
            print("ABORTA: falta matriculas.fn_auditoria_registro. Aplique primero apply_auditoria_registro_migration.py.")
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
