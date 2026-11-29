"""Migración: aviso de protección de datos + PIN de segundo factor.

Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_seguridad_acceso_migration.py
  python apply_seguridad_acceso_migration.py --apply

Crea en el schema matriculas (RLS activado sin políticas: la API pública no las ve):
  - aviso_aceptacion: una fila por aceptación (correo, versión, fecha, IP, navegador). Solo inserción.
  - usuario_seguridad: PIN (hash bcrypt), intentos fallidos, bloqueo. Auditada por trigger (sin valores).
Requiere apply_auditoria_registro_migration.py aplicada antes.
"""
import sys

from database import get_db_connection

SQL = [
    ("tabla aviso_aceptacion", """
CREATE TABLE IF NOT EXISTS matriculas.aviso_aceptacion (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    correo text NOT NULL,
    id_usuario integer,
    version text NOT NULL,
    fecha timestamptz NOT NULL DEFAULT now(),
    ip text,
    user_agent text
);
CREATE INDEX IF NOT EXISTS idx_aviso_aceptacion_correo ON matriculas.aviso_aceptacion (correo, version);
ALTER TABLE matriculas.aviso_aceptacion ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_aviso_inmutable ON matriculas.aviso_aceptacion;
CREATE TRIGGER trg_aviso_inmutable BEFORE UPDATE OR DELETE ON matriculas.aviso_aceptacion
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_inmutable();"""),
    ("tabla usuario_seguridad", """
CREATE TABLE IF NOT EXISTS matriculas.usuario_seguridad (
    correo text PRIMARY KEY,
    pin_hash text,
    pin_creado_en timestamptz,
    intentos_fallidos integer NOT NULL DEFAULT 0,
    bloqueado_hasta timestamptz,
    ultimo_ingreso timestamptz,
    actualizado_en timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE matriculas.usuario_seguridad ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.usuario_seguridad;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.usuario_seguridad
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('correo', 'ocultar');"""),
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
            print("DRY-RUN: se ejecutó dentro de una transacción y se deshizo. Use --apply para guardar.")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
