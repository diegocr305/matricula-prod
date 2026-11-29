"""Migración: auditoría inmutable por trigger del Registro de Matrícula.

Res. Ex. 0030/2021 (5.1) y ORD 1355/2023 (punto 5): toda creación, modificación y eliminación
debe quedar registrada identificando inequívocamente al usuario. Esta auditoría la escribe la
BASE DE DATOS (no depende de que cada servicio la llame) y no se puede modificar ni borrar.

Idempotente. DRY-RUN por defecto; --apply para ejecutar.
  python apply_auditoria_registro_migration.py
  python apply_auditoria_registro_migration.py --apply

Crea en el schema matriculas:
  - tabla auditoria_registro (solo inserción; RLS activado sin políticas: la API pública no la ve)
  - trigger que impide UPDATE / DELETE / TRUNCATE sobre ella
  - función fn_auditoria_registro + triggers AFTER INSERT/UPDATE/DELETE en
    matricula, estudiante, apoderado y ficha_salud (de salud solo se guardan los NOMBRES de campo)
En UPDATE guarda solo los campos que cambiaron; si nada cambió, no registra.
La tabla antigua auditoria_matricula (pantalla de Trazabilidad) sigue igual.
"""
import sys

from database import get_db_connection

TABLAS = [  # (tabla, columna pk, ocultar valores)
    ("matricula", "id_matricula", False),
    ("estudiante", "id_estudiante", False),
    ("apoderado", "id_apoderado", False),
    ("ficha_salud", "id_ficha", True),
]

SQL = [
    ("tabla auditoria_registro", """
CREATE TABLE IF NOT EXISTS matriculas.auditoria_registro (
    id_auditoria bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fecha timestamptz NOT NULL DEFAULT now(),
    tabla text NOT NULL,
    pk text,
    accion text NOT NULL,
    antes jsonb,
    despues jsonb,
    id_usuario integer,
    correo text,
    ip text,
    motivo text,
    origen text
);
CREATE INDEX IF NOT EXISTS idx_auditoria_registro_tabla_pk ON matriculas.auditoria_registro (tabla, pk);
CREATE INDEX IF NOT EXISTS idx_auditoria_registro_fecha ON matriculas.auditoria_registro (fecha);
ALTER TABLE matriculas.auditoria_registro ENABLE ROW LEVEL SECURITY;"""),
    ("bloqueo de modificación (append-only)", """
CREATE OR REPLACE FUNCTION matriculas.fn_auditoria_inmutable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'auditoria_registro es de solo inserción: no se puede % ', TG_OP;
END $$;
DROP TRIGGER IF EXISTS trg_auditoria_inmutable ON matriculas.auditoria_registro;
CREATE TRIGGER trg_auditoria_inmutable BEFORE UPDATE OR DELETE ON matriculas.auditoria_registro
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_inmutable();
DROP TRIGGER IF EXISTS trg_auditoria_no_truncate ON matriculas.auditoria_registro;
CREATE TRIGGER trg_auditoria_no_truncate BEFORE TRUNCATE ON matriculas.auditoria_registro
    FOR EACH STATEMENT EXECUTE FUNCTION matriculas.fn_auditoria_inmutable();"""),
    ("función de auditoría", """
CREATE OR REPLACE FUNCTION matriculas.fn_auditoria_registro() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = matriculas, public AS $$
DECLARE
    v_antes jsonb; v_despues jsonb; v_pk text; k text;
    a jsonb := '{}'::jsonb; d jsonb := '{}'::jsonb;
    ocultar boolean := (TG_NARGS > 1 AND TG_ARGV[1] = 'ocultar');
BEGIN
    IF TG_OP = 'INSERT' THEN
        v_despues := to_jsonb(NEW); v_pk := v_despues ->> TG_ARGV[0];
    ELSIF TG_OP = 'DELETE' THEN
        v_antes := to_jsonb(OLD); v_pk := v_antes ->> TG_ARGV[0];
    ELSE
        v_antes := to_jsonb(OLD); v_despues := to_jsonb(NEW); v_pk := v_despues ->> TG_ARGV[0];
        FOR k IN SELECT jsonb_object_keys(v_despues) LOOP
            IF k <> 'fecha_actualizacion' AND (v_antes -> k) IS DISTINCT FROM (v_despues -> k) THEN
                a := a || jsonb_build_object(k, v_antes -> k);
                d := d || jsonb_build_object(k, v_despues -> k);
            END IF;
        END LOOP;
        IF d = '{}'::jsonb THEN RETURN NULL; END IF;
        v_antes := a; v_despues := d;
    END IF;
    IF ocultar THEN
        -- datos sensibles (salud): solo qué campos cambiaron, sin valores
        v_antes := (SELECT jsonb_object_agg(x, NULL) FROM jsonb_object_keys(COALESCE(v_antes, '{}')) x);
        v_despues := (SELECT jsonb_object_agg(x, NULL) FROM jsonb_object_keys(COALESCE(v_despues, '{}')) x);
    END IF;
    INSERT INTO matriculas.auditoria_registro (tabla, pk, accion, antes, despues, id_usuario, correo, ip, motivo, origen)
    VALUES (TG_TABLE_NAME, v_pk, TG_OP, v_antes, v_despues,
            NULLIF(current_setting('app.id_usuario', true), '')::integer,
            NULLIF(current_setting('app.correo', true), ''),
            NULLIF(current_setting('app.ip', true), ''),
            NULLIF(current_setting('app.motivo', true), ''),
            COALESCE(NULLIF(current_setting('app.origen', true), ''), 'directo:' || session_user));
    RETURN NULL;
END $$;"""),
] + [
    (f"trigger en {t}", f"""
DROP TRIGGER IF EXISTS trg_auditoria_registro ON matriculas.{t};
CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.{t}
    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('{pk}'{", 'ocultar'" if ocultar else ""});""")
    for t, pk, ocultar in TABLAS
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
