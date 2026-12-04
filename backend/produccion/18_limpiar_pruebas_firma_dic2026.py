# -*- coding: utf-8 -*-
"""
HERRAMIENTA 18: limpieza de las pruebas de firma de dic 2026 (TI) y restauración de los alumnos reales afectados.

Contexto (verificado en auditoria_registro):
- El 04-12-2026, probando «Confirmar renovación», se ingresó el RUN 24039623-8 (de TI) como RUN de la apoderada
  del alumno real Sebastián Ignacio Díaz Fabres (id_estudiante 31159). Se creó el apoderado 33575 (RUN de TI con el
  nombre de la madre), se lo dejó como titular y madre, se asignó padre 8148, se modificó el domicilio y la
  matrícula 2027 (103048) quedó «Firmada» por la firma de prueba en SIMPLE.
- Alumnos de prueba 97818 (24039623-8) y 97819 (11111111-1) con matrículas 2026 103078 y 103079 y apoderado 33576
  (24096448-1), todos de prueba.
- Firma de prueba de septiembre (id_firma 6) sobre la matrícula 2026 de la alumna real Ninoska Abarca (220).

Qué hace (DRY-RUN por defecto; --apply escribe en una transacción, con respaldo JSON previo):
1. Sebastián (31159): titular vuelve a 8147, madre y padre a NULL, domicilio al valor previo según la auditoría.
2. Matrícula 103048: vuelve a «Por renovar», sin firma ni respuestas, sin correlativo, fecha 2027-03-01.
3. Ninoska (220): estado de firma «Pendiente», sin método ni respuestas.
4. Borra las firmas SIMPLE de prueba (6, 18, 19, 20), las matrículas 103078 y 103079, la ficha de salud y los
   alumnos 97818 y 97819, y los apoderados 33575 y 33576.
La auditoría registra cada cambio. Uso: python produccion/18_limpiar_pruebas_firma_dic2026.py [--apply]
"""
import argparse
import datetime
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
import psycopg2  # noqa: E402

FIRMAS = [6, 18, 19, 20]
MATRICULAS_BORRAR = [103078, 103079]
ESTUDIANTES_BORRAR = [97818, 97819]
APODERADOS_BORRAR = [33575, 33576]


def filas(cur, sql, params):
    cur.execute(sql, params)
    return [r[0] for r in cur.fetchall()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    c = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = c.cursor()
    cur.execute("SET search_path TO matriculas, public")
    cur.execute("SET LOCAL app.motivo = 'Limpieza de pruebas de firma dic 2026 y restauracion (TI)'")
    cur.execute("SET LOCAL app.origen = 'script:18_limpiar_pruebas_firma'")

    respaldo = {
        "estudiante": filas(cur, "SELECT row_to_json(e) FROM estudiante e WHERE id_estudiante = ANY(%s)", ([31159] + ESTUDIANTES_BORRAR,)),
        "matricula": filas(cur, "SELECT row_to_json(m) FROM matricula m WHERE id_matricula = ANY(%s)", ([103048, 220] + MATRICULAS_BORRAR,)),
        "firma_matricula": filas(cur, "SELECT row_to_json(f) FROM firma_matricula f WHERE id_firma = ANY(%s)", (FIRMAS,)),
        "apoderado": filas(cur, "SELECT row_to_json(x) FROM apoderado x WHERE id_apoderado = ANY(%s)", (APODERADOS_BORRAR,)),
        "ficha_salud": filas(cur, "SELECT row_to_json(f) FROM ficha_salud f WHERE id_estudiante = ANY(%s)", (ESTUDIANTES_BORRAR,)),
    }
    # Domicilio previo de Sebastián según la auditoría (el UPDATE del 04-12 que agregó «380, cerro placeres»)
    cur.execute("""SELECT antes->>'domicilio' FROM auditoria_registro
                   WHERE tabla = 'estudiante' AND pk::text = '31159' AND antes ? 'domicilio'
                     AND correo = 'diego.cabrera@slepvalparaiso.cl' ORDER BY fecha LIMIT 1""")
    fila = cur.fetchone()
    domicilio_previo = fila[0] if fila else None
    print("Domicilio previo de Sebastián:", domicilio_previo)
    if not domicilio_previo:
        sys.exit("No se encontró el domicilio previo en la auditoría; se aborta.")

    pasos = []

    def ej(desc, sql, params):
        cur.execute(sql, params)
        pasos.append((desc, cur.rowcount))

    ej("Sebastián: apoderados y domicilio restaurados",
       "UPDATE estudiante SET id_apoderado_principal = 8147, id_madre = NULL, id_padre = NULL, domicilio = %s WHERE id_estudiante = 31159",
       (domicilio_previo,))
    ej("Matrícula 2027 de Sebastián a «Por renovar»",
       """UPDATE matricula SET estado_renovacion = 'Por renovar', estado_firma = 'Pendiente', metodo_firma = NULL,
              opcion_religion = NULL, acepta_compromiso = false, autoriza_entrevista = false, autoriza_imagen = false,
              numero_correlativo = NULL, fecha_matricula = DATE '2027-03-01'
          WHERE id_matricula = 103048""", ())
    ej("Ninoska: firma de prueba revertida",
       """UPDATE matricula SET estado_firma = 'Pendiente', metodo_firma = NULL, opcion_religion = NULL,
              acepta_compromiso = false, autoriza_entrevista = false, autoriza_imagen = false
          WHERE id_matricula = 220""", ())
    ej("Firmas SIMPLE de prueba borradas", "DELETE FROM firma_matricula WHERE id_firma = ANY(%s)", (FIRMAS,))
    ej("Matrículas de prueba borradas", "DELETE FROM matricula WHERE id_matricula = ANY(%s)", (MATRICULAS_BORRAR,))
    ej("Ficha de salud de prueba borrada", "DELETE FROM ficha_salud WHERE id_estudiante = ANY(%s)", (ESTUDIANTES_BORRAR,))
    ej("Alumnos de prueba borrados", "DELETE FROM estudiante WHERE id_estudiante = ANY(%s)", (ESTUDIANTES_BORRAR,))
    ej("Apoderados de prueba borrados", "DELETE FROM apoderado WHERE id_apoderado = ANY(%s)", (APODERADOS_BORRAR,))
    for d, n in pasos:
        print(f"  {d}: {n}")

    if a.apply:
        ruta = Path(__file__).resolve().parent / f"respaldo_limpieza_firma_{datetime.datetime.now():%Y%m%d_%H%M%S}.json"
        json.dump(respaldo, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        c.commit()
        print("APLICADO. Respaldo:", ruta)
    else:
        c.rollback()
        print("DRY-RUN: nada guardado. Agregue --apply.")


if __name__ == "__main__":
    main()
