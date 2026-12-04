"""Migracion: avisos internos y anulacion de matricula por error de registro (steering 26).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_anulacion_matricula_migration.py
  python apply_anulacion_matricula_migration.py --apply
Crea en el schema matriculas (RLS activado sin politicas, auditadas por trigger):
  - aviso_usuario: avisos internos por usuario (campana del sistema).
  - matricula_anulacion_solicitud: solicitud de anulacion de Matriculador/Docente_Jefe que el Director/a resuelve.
  - matricula.anulada_por / anulada_en / motivo_anulacion / estado_previo_anulacion.
  - buscar_matricula_por_rut ya no devuelve matriculas con estado 'Anulada'.
No borra ni reescribe datos. Requiere apply_auditoria_registro_migration.py y apply_firma_migration.py aplicadas antes.
"""
import sys
from database import get_db_connection
SQL_EXISTE_FN_AUDITORIA = (
    "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
    "WHERE n.nspname = 'matriculas' AND p.proname = 'fn_auditoria_registro'"
)
# Misma definicion que apply_firma_migration.py; solo se agrega el filtro por estado 'Anulada'.
SQL_FUNCION_BUSCAR = """
CREATE OR REPLACE FUNCTION matriculas.buscar_matricula_por_rut(p_rut text, p_anio integer DEFAULT NULL)
RETURNS TABLE(
    id_estudiante integer,
    id_apoderado_principal integer,
    id_apoderado_suplente integer,
    id_matricula integer,
    anio_escolar integer,
    id_establecimiento integer,
    estado character varying
)
LANGUAGE sql
SECURITY DEFINER
SET search_path TO 'matriculas'
AS $function$
  WITH norm AS (
    SELECT upper(regexp_replace(p_rut, '[.\\-\\s]', '', 'g')) AS rut
  ),
  est AS (
    SELECT e.id_estudiante, e.id_apoderado_principal, e.id_apoderado_suplente
    FROM matriculas.estudiante e, norm
    WHERE upper(regexp_replace(e.run_ipe, '[.\\-\\s]', '', 'g')) = norm.rut
    LIMIT 1
  )
  SELECT est.id_estudiante, est.id_apoderado_principal, est.id_apoderado_suplente,
         m.id_matricula, m.anio_escolar, m.id_establecimiento, m.estado
  FROM est
  JOIN matriculas.matricula m ON m.id_estudiante = est.id_estudiante
  WHERE (p_anio IS NULL OR m.anio_escolar = p_anio)
    AND m.estado IS DISTINCT FROM 'Anulada'
  ORDER BY m.anio_escolar DESC
  LIMIT 1;
$function$;
"""
SQL = [
    ("columnas de anulacion en matricula", """
ALTER TABLE matriculas.matricula ADD COLUMN IF NOT EXISTS anulada_por integer REFERENCES matriculas.usuario(id_usuario);
ALTER TABLE matriculas.matricula ADD COLUMN IF NOT EXISTS anulada_en timestamptz;
ALTER TABLE matriculas.matricula ADD COLUMN IF NOT EXISTS motivo_anulacion text;
ALTER TABLE matriculas.matricula ADD COLUMN IF NOT EXISTS estado_previo_anulacion varchar(30);"""),
    ("tabla aviso_usuario", """
CREATE TABLE IF NOT EXISTS matriculas.aviso_usuario (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario integer NOT NULL REFERENCES matriculas.usuario(id_usuario),
    tipo varchar(40) NOT NULL,
    titulo varchar(200) NOT NULL,
    mensaje text NOT NULL,
    id_matricula integer,
    enlace varchar(300),
    creado_en timestamptz NOT NULL DEFAULT now(),
    leido_en timestamptz
);
CREATE INDEX IF NOT EXISTS idx_aviso_usuario_bandeja ON matriculas.aviso_usuario (id_usuario, leido_en, creado_en DESC);
ALTER TABLE matriculas.aviso_usuario ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.aviso_usuario;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.aviso_usuario
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('id');"""),
    ("tabla matricula_anulacion_solicitud", """
CREATE TABLE IF NOT EXISTS matriculas.matricula_anulacion_solicitud (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_matricula integer NOT NULL REFERENCES matriculas.matricula(id_matricula),
    id_establecimiento integer NOT NULL,
    id_solicitante integer NOT NULL REFERENCES matriculas.usuario(id_usuario),
    motivo text NOT NULL,
    estado varchar(12) NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','aprobada','rechazada')),
    creado_en timestamptz NOT NULL DEFAULT now(),
    resuelta_por integer REFERENCES matriculas.usuario(id_usuario),
    resuelta_en timestamptz,
    motivo_resolucion text
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_anulacion_solicitud_pendiente ON matriculas.matricula_anulacion_solicitud (id_matricula) WHERE estado = 'pendiente';
CREATE INDEX IF NOT EXISTS idx_anulacion_solicitud_colegio ON matriculas.matricula_anulacion_solicitud (id_establecimiento, estado);
ALTER TABLE matriculas.matricula_anulacion_solicitud ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.matricula_anulacion_solicitud;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.matricula_anulacion_solicitud
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('id');"""),
    ("funcion buscar_matricula_por_rut sin matriculas anuladas", SQL_FUNCION_BUSCAR),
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
