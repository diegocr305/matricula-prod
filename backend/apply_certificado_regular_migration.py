"""Migracion: configuracion del certificado de alumno regular por colegio y ano (steering 25).
Idempotente y aditiva. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_certificado_regular_migration.py
  python apply_certificado_regular_migration.py --apply
Tabla matriculas.certificado_regular_config (colegio, ano):
  fecha_habilitacion  NULL = usar el hito inicio_clases del calendario del ano.
  antes_de_inicio     'certificado_matricula' (defecto) o 'bloquear'.
  envio_automatico    envia el certificado al titular al emitirlo (defecto false).
Trigger de auditoria (fn_auditoria_registro). No escribe datos.
"""
import sys

SQL = [
    ("tabla certificado_regular_config", """
CREATE TABLE IF NOT EXISTS matriculas.certificado_regular_config (
    id_establecimiento integer NOT NULL REFERENCES matriculas.establecimiento(id_establecimiento) ON DELETE CASCADE,
    anio integer NOT NULL,
    fecha_habilitacion date,
    antes_de_inicio varchar(30) NOT NULL DEFAULT 'certificado_matricula'
        CHECK (antes_de_inicio IN ('certificado_matricula', 'bloquear')),
    envio_automatico boolean NOT NULL DEFAULT false,
    actualizado_por integer REFERENCES matriculas.usuario(id_usuario),
    actualizado_en timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_establecimiento, anio)
);
ALTER TABLE matriculas.certificado_regular_config ENABLE ROW LEVEL SECURITY;"""),
    ("trigger de auditoria en certificado_regular_config", """
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.certificado_regular_config;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.certificado_regular_config
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('id_establecimiento');"""),
]

SQL_EXISTE_FN_AUDITORIA = """
SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'matriculas' AND p.proname = 'fn_auditoria_registro'"""


def main():
    from database import get_db_connection  # import perezoso: el modulo se puede importar sin BD
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(SQL_EXISTE_FN_AUDITORIA)
        if not cur.fetchone():
            print("ABORTADO: no existe matriculas.fn_auditoria_registro. Aplique antes "
                  "apply_auditoria_registro_migration.py.")
            conn.rollback()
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
