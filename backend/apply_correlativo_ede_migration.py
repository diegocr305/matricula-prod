"""Migración: correlativo del Registro de Matrícula por nivel EDE (desde 2027).

Idempotente. DRY-RUN por defecto; --apply para ejecutar.
  python apply_correlativo_ede_migration.py            # muestra lo que haría
  python apply_correlativo_ede_migration.py --apply

Crea (schema matriculas):
  - función matriculas.nivel_ede(int) IMMUTABLE  (código de enseñanza -> '01'..'08')
  - tabla matriculas.correlativo_contador (id_establecimiento, anio_escolar, nivel_ede, ultimo)
    sembrada con el máximo existente para años >= 2027
  - matricula.numero_correlativo pasa a aceptar NULL (pre-matrícula sin correlativo hasta confirmarse)
  - índice único parcial: (colegio, año, nivel EDE, correlativo) para años >= 2027
No modifica ni renumera datos de 2022-2026.
"""
import sys

from catalogo_ensenanza import TIPOS_ENSENANZA
from database import get_db_connection
from services.correlativo_service import ANIO_INICIO_CORRELATIVO_EDE as ANIO

casos = "\n".join(f"        WHEN {cod} THEN '{niv}'" for cod, (_, niv) in sorted(TIPOS_ENSENANZA.items()))
SQL = [
    ("función nivel_ede", f"""
CREATE OR REPLACE FUNCTION matriculas.nivel_ede(cod integer) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE cod
{casos}
        ELSE '00' END
$$;"""),
    ("tabla correlativo_contador", """
CREATE TABLE IF NOT EXISTS matriculas.correlativo_contador (
    id_establecimiento integer NOT NULL,
    anio_escolar integer NOT NULL,
    nivel_ede text NOT NULL,
    ultimo integer NOT NULL DEFAULT 0,
    PRIMARY KEY (id_establecimiento, anio_escolar, nivel_ede)
);"""),
    ("sembrar contador con lo existente", f"""
INSERT INTO matriculas.correlativo_contador (id_establecimiento, anio_escolar, nivel_ede, ultimo)
SELECT id_establecimiento, anio_escolar, matriculas.nivel_ede(cod_tipo_ensenanza), MAX(numero_correlativo)
FROM matriculas.matricula
WHERE anio_escolar >= {ANIO} AND numero_correlativo IS NOT NULL
GROUP BY 1, 2, 3
ON CONFLICT (id_establecimiento, anio_escolar, nivel_ede)
DO UPDATE SET ultimo = GREATEST(matriculas.correlativo_contador.ultimo, EXCLUDED.ultimo);"""),
    ("numero_correlativo acepta NULL", "ALTER TABLE matriculas.matricula ALTER COLUMN numero_correlativo DROP NOT NULL;"),
    ("índice único por nivel EDE", f"""
CREATE UNIQUE INDEX IF NOT EXISTS uq_matricula_correlativo_ede
ON matriculas.matricula (id_establecimiento, anio_escolar, matriculas.nivel_ede(cod_tipo_ensenanza), numero_correlativo)
WHERE anio_escolar >= {ANIO} AND numero_correlativo IS NOT NULL;"""),
]


def main():
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(f"""SELECT COUNT(*) FROM (
            SELECT 1 FROM matriculas.matricula
            WHERE anio_escolar >= {ANIO} AND numero_correlativo IS NOT NULL
            GROUP BY id_establecimiento, anio_escolar, cod_tipo_ensenanza, numero_correlativo HAVING COUNT(*) > 1) t""")
        dup = cur.fetchone()[0]
        print(f"Duplicados de correlativo en años >= {ANIO} (por código): {dup}")
        for nombre, sql in SQL:
            print(f"-- {nombre}")
            if aplicar:
                cur.execute(sql)
        if aplicar:
            conn.commit()
            print("APLICADO.")
        else:
            conn.rollback()
            print("DRY-RUN: no se cambió nada. Use --apply para ejecutar.")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
