"""Migracion: lista de resultados SAE y excepciones (steering 27).
Idempotente. DRY-RUN por defecto (se ejecuta y se deshace); --apply para guardar.
  python apply_sae_admision_migration.py
  python apply_sae_admision_migration.py --apply
Crea matriculas.sae_carga (bitacora), sae_resultado (lista vigente por anio y colegio) y sae_excepcion.
RLS activado sin politicas. sae_resultado se audita ocultando valores (guarda contactos de apoderados).
No borra ni reescribe datos existentes. Requiere apply_auditoria_registro_migration.py aplicada antes.
"""
import sys
from database import get_db_connection
SQL_EXISTE_FN_AUDITORIA = (
    "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
    "WHERE n.nspname = 'matriculas' AND p.proname = 'fn_auditoria_registro'"
)
SQL = [
    ("tabla sae_carga", """
CREATE TABLE IF NOT EXISTS matriculas.sae_carga (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    anio integer NOT NULL,
    id_establecimiento integer NOT NULL REFERENCES matriculas.establecimiento(id_establecimiento),
    archivo varchar(255) NOT NULL,
    sha256 char(64) NOT NULL,
    estado varchar(12) NOT NULL DEFAULT 'vigente' CHECK (estado IN ('vigente','reemplazada')),
    n_total integer NOT NULL DEFAULT 0,
    n_continua integer NOT NULL DEFAULT 0,
    n_nuevo integer NOT NULL DEFAULT 0,
    n_se_va integer NOT NULL DEFAULT 0,
    n_desconocido integer NOT NULL DEFAULT 0,
    n_invalidas integer NOT NULL DEFAULT 0,
    id_usuario integer REFERENCES matriculas.usuario(id_usuario),
    creada_en timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_sae_carga_vigente ON matriculas.sae_carga (anio, id_establecimiento) WHERE estado = 'vigente';
CREATE INDEX IF NOT EXISTS idx_sae_carga_colegio ON matriculas.sae_carga (id_establecimiento, anio, creada_en);
ALTER TABLE matriculas.sae_carga ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.sae_carga;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.sae_carga
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('id');"""),
    ("tabla sae_resultado", """
CREATE TABLE IF NOT EXISTS matriculas.sae_resultado (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_carga bigint NOT NULL REFERENCES matriculas.sae_carga(id) ON DELETE CASCADE,
    anio integer NOT NULL,
    id_establecimiento integer NOT NULL REFERENCES matriculas.establecimiento(id_establecimiento),
    run varchar(20) NOT NULL,
    nombre varchar(200),
    estado_sae varchar(12) NOT NULL CHECK (estado_sae IN ('continua','nuevo','se_va','desconocido')),
    estado_original varchar(80),
    cod_tipo_ensenanza integer,
    cod_grado integer,
    grado_texto varchar(120),
    jornada varchar(60),
    apoderado_nombre varchar(200),
    apoderado_celular varchar(40),
    apoderado_email varchar(200),
    CONSTRAINT uq_sae_resultado_run UNIQUE (anio, id_establecimiento, run)
);
CREATE INDEX IF NOT EXISTS idx_sae_resultado_carga ON matriculas.sae_resultado (id_carga);
ALTER TABLE matriculas.sae_resultado ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.sae_resultado;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.sae_resultado
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('id', 'ocultar');"""),
    ("tabla sae_excepcion", """
CREATE TABLE IF NOT EXISTS matriculas.sae_excepcion (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    anio integer NOT NULL,
    id_establecimiento integer NOT NULL REFERENCES matriculas.establecimiento(id_establecimiento),
    run varchar(20) NOT NULL,
    nombre_alumno varchar(200),
    estado_sae varchar(12),
    estado varchar(12) NOT NULL CHECK (estado IN ('solicitada','autorizada','rechazada','usada')),
    motivo text NOT NULL,
    id_usuario_solicita integer REFERENCES matriculas.usuario(id_usuario),
    id_usuario_resuelve integer REFERENCES matriculas.usuario(id_usuario),
    motivo_rechazo text,
    id_matricula integer REFERENCES matriculas.matricula(id_matricula),
    creada_en timestamptz NOT NULL DEFAULT now(),
    resuelta_en timestamptz,
    usada_en timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_sae_excepcion_abierta ON matriculas.sae_excepcion (anio, id_establecimiento, run) WHERE estado IN ('solicitada','autorizada');
CREATE INDEX IF NOT EXISTS idx_sae_excepcion_colegio ON matriculas.sae_excepcion (id_establecimiento, anio, estado);
ALTER TABLE matriculas.sae_excepcion ENABLE ROW LEVEL SECURITY;
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.sae_excepcion;
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.sae_excepcion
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
