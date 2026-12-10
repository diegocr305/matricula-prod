"""Versiona y corrige matriculas.pendientes_por_apoderado (la usa el trámite 59 de SIMPLE para listar al apoderado,
por su RUN de Clave Única, las matrículas que le falta firmar).

Cambio: además de estado 'Activa', acepta 'Pendiente Firma'. Desde el 10-12-2026 una matrícula nueva con firma digital
nace 'Pendiente Firma' (antes quedaba 'Activa' por error) y la función dejó de mostrarla en SIMPLE.
El resto de la lógica es idéntica a la versión que estaba en producción (que no estaba versionada).

Uso (desde backend/):  python apply_pendientes_apoderado_migration.py           # DRY-RUN
                       python apply_pendientes_apoderado_migration.py --apply
"""
import sys
from database import get_db_connection

SQL = """
CREATE OR REPLACE FUNCTION matriculas.pendientes_por_apoderado(p_rut text, p_anio integer DEFAULT NULL::integer)
 RETURNS TABLE(id_matricula integer, anio_escolar integer, id_establecimiento integer, establecimiento text, alumno text, curso text, run text)
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO 'matriculas'
AS $function$
  WITH norm AS (
    SELECT upper(regexp_replace(coalesce(p_rut, ''), '[.\\-\\s]', '', 'g')) AS rut
  ),
  apo AS (
    SELECT a.id_apoderado
    FROM matriculas.apoderado a, norm
    WHERE norm.rut <> ''
      AND upper(regexp_replace(coalesce(a.rut_pasaporte, ''), '[.\\-\\s]', '', 'g')) = norm.rut
  )
  SELECT m.id_matricula,
         m.anio_escolar,
         m.id_establecimiento,
         est.nombre::text,
         trim(concat_ws(' ', e.nombres, e.apellido_paterno, e.apellido_materno)),
         trim(concat_ws(' ', m.curso, m.letra_curso)),
         e.run_ipe::text
  FROM matriculas.matricula m
  JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante
  JOIN matriculas.establecimiento est ON est.id_establecimiento = m.id_establecimiento
  WHERE m.estado IN ('Activa', 'Pendiente Firma')
    AND (p_anio IS NULL OR m.anio_escolar = p_anio)
    AND lower(coalesce(m.estado_firma, '')) <> 'firmada'
    AND lower(coalesce(m.estado_renovacion, '')) <> 'firmada'
    AND (lower(coalesce(m.estado_renovacion, '')) = 'pendiente firma'
         OR (m.metodo_firma = 'Digital' AND lower(coalesce(m.estado_firma, '')) = 'pendiente'))
    AND (e.id_apoderado_principal IN (SELECT id_apoderado FROM apo)
      OR e.id_apoderado_suplente IN (SELECT id_apoderado FROM apo))
  ORDER BY est.nombre, e.apellido_paterno, e.nombres;
$function$;
"""


def main():
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        print("-- funcion pendientes_por_apoderado (acepta 'Pendiente Firma')")
        cur.execute(SQL)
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
