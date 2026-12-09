"""Migracion: restricciones de personas sobre un estudiante (orden judicial, medida de protección).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_restriccion_persona_migration.py
  python apply_restriccion_persona_migration.py --apply
Crea matriculas.restriccion_persona (RLS activado sin politicas, auditada con fn_auditoria_registro en modo 'ocultar':
la bitacora guarda solo nombres de campo, nunca la descripcion ni el RUN) y matriculas.restriccion_persona_acceso
(registro append-only de cada consulta del detalle o del documento). No toca tablas existentes.
Requiere apply_auditoria_registro_migration.py aplicada antes.
"""
import sys
from database import get_db_connection

SQL_EXISTE_FN_AUDITORIA = (
    "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
    "WHERE n.nspname = 'matriculas' AND p.proname = 'fn_auditoria_registro'"
)
SQL = [
    ("tabla restriccion_persona", """
CREATE TABLE IF NOT EXISTS matriculas.restriccion_persona (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_estudiante integer NOT NULL REFERENCES matriculas.estudiante(id_estudiante),
    run_persona varchar(30) NOT NULL,
    nombre_persona varchar(200) NOT NULL,
    tipo varchar(30) NOT NULL CHECK (tipo IN ('no_retirar','no_informar','prohibicion_acercamiento','otra')),
    descripcion text NOT NULL CHECK (char_length(btrim(descripcion)) BETWEEN 10 AND 500),
    documento_ruta varchar(500),
    vigente_desde date NOT NULL DEFAULT CURRENT_DATE,
    vigente_hasta date,
    id_establecimiento integer NOT NULL REFERENCES matriculas.establecimiento(id_establecimiento),
    creada_por integer REFERENCES matriculas.usuario(id_usuario),
    creada_en timestamptz NOT NULL DEFAULT now(),
    estado varchar(10) NOT NULL DEFAULT 'vigente' CHECK (estado IN ('vigente','revocada')),
    revocada_por integer REFERENCES matriculas.usuario(id_usuario),
    revocada_en timestamptz,
    motivo_revocacion text,
    CHECK (vigente_hasta IS NULL OR vigente_hasta >= vigente_desde),
    CHECK (estado = 'vigente' OR (revocada_en IS NOT NULL AND motivo_revocacion IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_restriccion_persona_estudiante ON matriculas.restriccion_persona (id_estudiante, estado);
CREATE UNIQUE INDEX IF NOT EXISTS uq_restriccion_persona_vigente
    ON matriculas.restriccion_persona (id_estudiante, run_persona, tipo) WHERE estado = 'vigente';
ALTER TABLE matriculas.restriccion_persona ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.restriccion_persona;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.restriccion_persona
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('id', 'ocultar');"""),
    ("tabla restriccion_persona_acceso", """
CREATE TABLE IF NOT EXISTS matriculas.restriccion_persona_acceso (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_estudiante integer NOT NULL REFERENCES matriculas.estudiante(id_estudiante),
    id_restriccion bigint REFERENCES matriculas.restriccion_persona(id),
    id_usuario integer REFERENCES matriculas.usuario(id_usuario),
    correo_usuario varchar(200),
    rol_usuario varchar(40),
    id_establecimiento integer,
    accion varchar(20) NOT NULL CHECK (accion IN ('ver_detalle','ver_documento')),
    cantidad integer NOT NULL DEFAULT 1,
    creado_en timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_restriccion_acceso_estudiante ON matriculas.restriccion_persona_acceso (id_estudiante, creado_en DESC);
ALTER TABLE matriculas.restriccion_persona_acceso ENABLE ROW LEVEL SECURITY;"""),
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
