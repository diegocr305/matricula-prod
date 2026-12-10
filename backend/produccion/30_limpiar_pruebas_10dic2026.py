"""HERRAMIENTA 30: limpieza de las pruebas de TI del 09 y 10-12-2026 y restauración de la alumna real afectada.

Verificado en auditoria_registro (cuenta diego.cabrera@slepvalparaiso.cl):
- Alumna REAL María Jesús Vargas (id_estudiante 31779, matrícula 2027 103047, RBD 1520): el 09-12 12:22 se confirmó su
  renovación de prueba (domicilio, lat/lon, correo personal de TI, región/ciudad de nacimiento, vive_con, sin_datos_madre,
  titular 9312 -> apoderado de prueba 33587, id_padre 33587) y a las 12:24 se firmó en SIMPLE con el RUN de TI (firma 54).
  Se restaura todo a lo que tenía antes y la matrícula vuelve a «Por renovar».
- Alumno de prueba 97827 (24039623-8, matrícula 103099) y 97845 (Antonella, 24839169-3, matrícula 113780), con sus
  fichas de salud y dependientes; apoderados de prueba 33587 (24039623-8) y 33588 (24096448-1).
- Alumno real 21273: se tocó entre 11:25 y 11:29 del 10-12 pero quedó con sus apoderados originales (4413/4414); se verifica.
DRY-RUN por defecto; --apply escribe en una transacción con respaldo JSON previo.
"""
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import get_db_connection  # noqa: E402

ALUMNOS_PRUEBA = (97827, 97845)
APODERADOS_PRUEBA = (33587, 33588)
MJ = 31779
MAT_MJ = 103047
FIRMA_PRUEBA = 54

RESTAURAR_MJ = """
UPDATE matricula SET estado_renovacion = 'Por renovar', fecha_matricula = DATE '2027-03-01', numero_correlativo = NULL,
       invitacion_firma_destino = NULL, invitacion_firma_enviada_en = NULL,
       estado_firma = 'Pendiente', metodo_firma = NULL, opcion_religion = NULL,
       acepta_compromiso = false, autoriza_entrevista = false, autoriza_imagen = false
 WHERE id_matricula = %s"""

RESTAURAR_EST = """
UPDATE estudiante SET calle = 'PASAJE CONTI CASA N° 5 CERRO MARIPOSA', numero = NULL, sector = NULL,
       domicilio = %s, latitud = '-33.0608937', longitud = '-71.6225941', geo_precision = 'osm',
       correo_personal = NULL, id_apoderado_principal = 9312, id_padre = NULL,
       ciudad_nacimiento = NULL, region_nacimiento = NULL, vive_con = NULL, sin_datos_madre = false
 WHERE id_estudiante = %s"""


def filas(cur, sql, args=()):
    cur.execute(sql, args)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def main():
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    # Domicilio original exacto de MJ (desde la auditoría, el texto completo)
    cur.execute("""SELECT antes->>'domicilio', antes->>'calle' FROM auditoria_registro WHERE tabla='estudiante' AND pk::text='31779'
                   AND antes->>'domicilio' IS DISTINCT FROM despues->>'domicilio' AND correo='diego.cabrera@slepvalparaiso.cl'
                   ORDER BY fecha LIMIT 1""")
    dom_orig, calle_orig = cur.fetchone()
    mats_prueba = [r["id_matricula"] for r in filas(cur, "SELECT id_matricula FROM matricula WHERE id_estudiante = ANY(%s)", (list(ALUMNOS_PRUEBA),))]
    respaldo = {
        "estudiante_mj": filas(cur, "SELECT * FROM estudiante WHERE id_estudiante=%s", (MJ,)),
        "matricula_mj": filas(cur, "SELECT * FROM matricula WHERE id_matricula=%s", (MAT_MJ,)),
        "firma_prueba": filas(cur, "SELECT * FROM firma_matricula WHERE id_firma=%s", (FIRMA_PRUEBA,)),
        "estudiantes_prueba": filas(cur, "SELECT * FROM estudiante WHERE id_estudiante = ANY(%s)", (list(ALUMNOS_PRUEBA),)),
        "matriculas_prueba": filas(cur, "SELECT * FROM matricula WHERE id_matricula = ANY(%s)", (mats_prueba,)),
        "apoderados_prueba": filas(cur, "SELECT * FROM apoderado WHERE id_apoderado = ANY(%s)", (list(APODERADOS_PRUEBA),)),
    }

    # 1. Restaurar a María Jesús Vargas
    cur.execute("DELETE FROM firma_matricula WHERE id_firma = %s AND id_matricula = %s", (FIRMA_PRUEBA, MAT_MJ))
    print("firma de prueba borrada:", cur.rowcount)
    cur.execute(RESTAURAR_MJ, (MAT_MJ,)); print("matrícula 103047 a 'Por renovar':", cur.rowcount)
    cur.execute(RESTAURAR_EST.replace("'PASAJE CONTI CASA N° 5 CERRO MARIPOSA'", "%s"), (calle_orig, dom_orig, MJ))
    print("estudiante 31779 restaurado:", cur.rowcount)

    # 2. Borrar dependientes de las matrículas de prueba, matrículas, dependientes de alumnos, alumnos y apoderados
    for tabla, col in (("alerta_matricula_otro_colegio", "id_matricula_destino"), ("alerta_matricula_otro_colegio", "id_matricula_origen"),
                       ("documento_matricula", "id_matricula"), ("encuesta_retiro", "id_matricula"), ("firma_matricula", "id_matricula"),
                       ("matricula_anulacion_solicitud", "id_matricula"), ("sae_excepcion", "id_matricula"),
                       ("seguimiento_ausencia", "id_matricula"), ("sige_conciliacion", "id_matricula_rgm")):
        cur.execute(f"DELETE FROM {tabla} WHERE {col} = ANY(%s)", (mats_prueba,))
        if cur.rowcount:
            print(f"  {tabla}.{col}: {cur.rowcount}")
    cur.execute("DELETE FROM matricula WHERE id_matricula = ANY(%s)", (mats_prueba,)); print("matrículas de prueba:", cur.rowcount)
    for tabla in ("alerta_matricula_otro_colegio", "asistencia_diaria", "asistencia_mensual", "calificacion_final", "documento",
                  "encuesta_retiro", "ficha_salud", "restriccion_persona_acceso", "restriccion_persona"):
        cur.execute(f"DELETE FROM {tabla} WHERE id_estudiante = ANY(%s)", (list(ALUMNOS_PRUEBA),))
        if cur.rowcount:
            print(f"  {tabla}: {cur.rowcount}")
    cur.execute("UPDATE sige_conciliacion SET id_estudiante_rgm = NULL WHERE id_estudiante_rgm = ANY(%s)", (list(ALUMNOS_PRUEBA),))
    cur.execute("DELETE FROM sae_excepcion WHERE id_matricula IS NULL AND regexp_replace(run,'[.\\-]','','g') IN ('240396238','248391693')")
    cur.execute("DELETE FROM estudiante WHERE id_estudiante = ANY(%s)", (list(ALUMNOS_PRUEBA),)); print("alumnos de prueba:", cur.rowcount)
    cur.execute("""SELECT count(*) FROM estudiante WHERE id_apoderado_principal = ANY(%s) OR id_apoderado_suplente = ANY(%s)
                   OR id_padre = ANY(%s) OR id_madre = ANY(%s)""", (list(APODERADOS_PRUEBA),) * 4)
    enlazados = cur.fetchone()[0]
    if enlazados:
        raise SystemExit(f"Aún hay {enlazados} alumno(s) enlazados a los apoderados de prueba; no se borran. Se deshace todo.")
    cur.execute("DELETE FROM apoderado WHERE id_apoderado = ANY(%s)", (list(APODERADOS_PRUEBA),)); print("apoderados de prueba:", cur.rowcount)

    # 3. Verificación del alumno 21273
    cur.execute("SELECT id_apoderado_principal, id_apoderado_suplente, id_padre, id_madre FROM estudiante WHERE id_estudiante = 21273")
    print("alumno 21273 (esperado 4413, 4414, 4414, 4413):", cur.fetchone())

    if aplicar:
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"respaldo_30_{datetime.now():%Y%m%d_%H%M%S}.json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(respaldo, f, ensure_ascii=False, indent=1, default=str)
        conn.commit()
        print("APLICADO. Respaldo:", ruta)
    else:
        conn.rollback()
        print("DRY-RUN: se deshizo. Use --apply para guardar.")
    conn.close()


if __name__ == "__main__":
    main()
