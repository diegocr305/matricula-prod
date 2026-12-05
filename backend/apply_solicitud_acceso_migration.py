"""Migracion: solicitudes de acceso del Director/a a UATP (steering 20).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_solicitud_acceso_migration.py
  python apply_solicitud_acceso_migration.py --apply
Crea en el schema matriculas (RLS activado sin politicas, auditada por trigger):
  - acceso_solicitud: una fila por persona que el Director/a pide agregar a su equipo; UATP o TI la aprueban
    (crea el acceso en acceso_establecimiento) o la rechazan con motivo.
No borra ni reescribe datos. Requiere apply_auditoria_registro_migration.py aplicada antes.
"""
import sys
from database import get_db_connection
SQL_EXISTE_FN_AUDITORIA = (
    "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
    "WHERE n.nspname = 'matriculas' AND p.proname = 'fn_auditoria_registro'"
)
SQL = [
    ("tabla acceso_solicitud", """
CREATE TABLE IF NOT EXISTS matriculas.acceso_solicitud (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_establecimiento integer NOT NULL REFERENCES matriculas.establecimiento(id_establecimiento),
    id_solicitante integer NOT NULL REFERENCES matriculas.usuario(id_usuario),
    nombre varchar(160) NOT NULL,
    correo varchar(200) NOT NULL,
    funcion varchar(40) NOT NULL CHECK (funcion IN ('encargado_sae','encargado_matricula','profesor_jefe','inspectoria','solo_consulta','otra')),
    rol_solicitado varchar(30) NOT NULL CHECK (rol_solicitado IN ('Matriculador','Docente_Jefe','Visualizador_Colegio')),
    cursos jsonb NOT NULL DEFAULT '[]'::jsonb,
    observacion varchar(500),
    estado varchar(12) NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','aprobada','rechazada','cancelada')),
    rol_aprobado varchar(30),
    motivo_resolucion varchar(500),
    id_resuelto_por integer REFERENCES matriculas.usuario(id_usuario),
    resuelto_en timestamptz,
    id_acceso integer,
    creado_en timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_acceso_solicitud_pendiente ON matriculas.acceso_solicitud (lower(correo), id_establecimiento) WHERE estado = 'pendiente';
CREATE INDEX IF NOT EXISTS idx_acceso_solicitud_estado ON matriculas.acceso_solicitud (estado, id_establecimiento);
ALTER TABLE matriculas.acceso_solicitud ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.acceso_solicitud;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.acceso_solicitud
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
