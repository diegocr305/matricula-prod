"""Migracion: alerta al colegio de origen cuando otro colegio matricula a un alumno con matricula vigente (steering 26).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_alerta_otro_colegio_migration.py
  python apply_alerta_otro_colegio_migration.py --apply
Crea matriculas.alerta_matricula_otro_colegio (RLS activado sin politicas, auditada por trigger).
No borra ni reescribe datos. Requiere apply_auditoria_registro_migration.py y apply_anulacion_matricula_migration.py
(tabla aviso_usuario) aplicadas antes.
"""
import sys
from database import get_db_connection

SQL_EXISTE_FN_AUDITORIA = (
    "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
    "WHERE n.nspname = 'matriculas' AND p.proname = 'fn_auditoria_registro'"
)
SQL_EXISTE_AVISO = "SELECT to_regclass('matriculas.aviso_usuario')"

SQL = [
    ("tabla alerta_matricula_otro_colegio", """
CREATE TABLE IF NOT EXISTS matriculas.alerta_matricula_otro_colegio (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    anio_escolar integer NOT NULL,
    id_estudiante integer NOT NULL REFERENCES matriculas.estudiante(id_estudiante),
    id_matricula_origen integer NOT NULL REFERENCES matriculas.matricula(id_matricula),
    id_matricula_destino integer NOT NULL REFERENCES matriculas.matricula(id_matricula),
    id_establecimiento_origen integer NOT NULL,
    id_establecimiento_destino integer NOT NULL,
    id_usuario_registra integer REFERENCES matriculas.usuario(id_usuario),
    estado varchar(12) NOT NULL DEFAULT 'abierta' CHECK (estado IN ('abierta','informativa','resuelta')),
    creada_en timestamptz NOT NULL DEFAULT now(),
    resuelta_por integer REFERENCES matriculas.usuario(id_usuario),
    resuelta_en timestamptz,
    nota_resolucion text
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_alerta_otro_colegio_par ON matriculas.alerta_matricula_otro_colegio (id_matricula_origen, id_matricula_destino);
CREATE INDEX IF NOT EXISTS idx_alerta_otro_colegio_estado ON matriculas.alerta_matricula_otro_colegio (estado, anio_escolar);
CREATE INDEX IF NOT EXISTS idx_alerta_otro_colegio_origen ON matriculas.alerta_matricula_otro_colegio (id_establecimiento_origen, estado);
ALTER TABLE matriculas.alerta_matricula_otro_colegio ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.alerta_matricula_otro_colegio;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.alerta_matricula_otro_colegio
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('id');"""),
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
        cur.execute(SQL_EXISTE_AVISO)
        if not cur.fetchone()[0]:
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
