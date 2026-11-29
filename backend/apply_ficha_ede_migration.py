"""Migración: campos de la ficha exigidos por la Circular 0030 / mapeo EDE que el RGM no guardaba.

Idempotente y aditiva (solo columnas nuevas, NULL o con default). DRY-RUN por defecto; --apply para guardar.
  python apply_ficha_ede_migration.py
  python apply_ficha_ede_migration.py --apply

estudiante: nombre_social, identidad_genero (Ley 21.120), nacionalidad (país), pueblo_originario,
            region_nacimiento, ciudad_nacimiento, vive_con,
            id_padre / id_madre (persona en la tabla apoderado) y sin_datos_padre / sin_datos_madre
            (casilla "no se cuenta con datos": si no está marcada, el dato es obligatorio).
apoderado:  nivel_educacional.
matricula:  tipo_matricula ('Definitiva' | 'Provisoria'); las existentes quedan NULL (sin dato histórico),
            las nuevas nacen 'Definitiva'.
Los triggers de auditoría ya cubren estas tablas.
"""
import sys

from database import get_db_connection

SQL = [
    ("estudiante: identidad y origen", """
ALTER TABLE matriculas.estudiante
    ADD COLUMN IF NOT EXISTS nombre_social varchar(150),
    ADD COLUMN IF NOT EXISTS identidad_genero varchar(40),
    ADD COLUMN IF NOT EXISTS nacionalidad varchar(80),
    ADD COLUMN IF NOT EXISTS pueblo_originario varchar(80),
    ADD COLUMN IF NOT EXISTS region_nacimiento varchar(80),
    ADD COLUMN IF NOT EXISTS ciudad_nacimiento varchar(80),
    ADD COLUMN IF NOT EXISTS vive_con varchar(40);"""),
    ("estudiante: padre y madre", """
ALTER TABLE matriculas.estudiante
    ADD COLUMN IF NOT EXISTS id_padre integer REFERENCES matriculas.apoderado(id_apoderado),
    ADD COLUMN IF NOT EXISTS id_madre integer REFERENCES matriculas.apoderado(id_apoderado),
    ADD COLUMN IF NOT EXISTS sin_datos_padre boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS sin_datos_madre boolean NOT NULL DEFAULT false;"""),
    ("apoderado: nivel educacional", """
ALTER TABLE matriculas.apoderado ADD COLUMN IF NOT EXISTS nivel_educacional varchar(40);"""),
    ("matricula: tipo de matrícula", """
ALTER TABLE matriculas.matricula ADD COLUMN IF NOT EXISTS tipo_matricula varchar(15);
ALTER TABLE matriculas.matricula ALTER COLUMN tipo_matricula SET DEFAULT 'Definitiva';
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_matricula_tipo_matricula') THEN
        ALTER TABLE matriculas.matricula ADD CONSTRAINT ck_matricula_tipo_matricula
            CHECK (tipo_matricula IS NULL OR tipo_matricula IN ('Definitiva', 'Provisoria'));
    END IF;
END $$;"""),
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
