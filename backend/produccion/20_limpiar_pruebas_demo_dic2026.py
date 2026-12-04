# -*- coding: utf-8 -*-
"""
HERRAMIENTA 20: limpieza de las pruebas del 04-12-2026 (tarde) y restauración de datos reales afectados.

Verificado en auditoria_registro (cambios hechos con la cuenta de TI entre 15:23 y 15:40):
- Confirmación de renovación de prueba sobre la alumna REAL Tatiana León (id_estudiante 30598), matrícula 2027 102816:
  se cambió su domicilio, se asignaron padre y madre (17184), región de nacimiento «Arica y Parinacota», etc.; se
  cambiaron teléfono y domicilio de los apoderados reales 17184 y 17185 (a este último también el correo de TI); la
  matrícula pasó a «Pendiente firma» con correlativo 2 y se envió la invitación a firmar.
- Alumno de prueba 97820 (24039623-8) con matrícula 103080, ficha de salud, documento de respaldo 11, firma SIMPLE 21
  (trámite 2060) y apoderada de prueba 33577 (24096448-1).
- Apoderado de prueba 18131 (24839169-3, sin alumnos) y correo de TI en los apoderados reales 10808 y 10809 (de antes
  de la auditoría; se deja vacío porque no se conoce el valor original).
- Certificado RGM-2D2W-QQD0-AGVV emitido sobre la matrícula 103048, hoy «No renueva (SAE)»: se anula.
DRY-RUN por defecto; --apply escribe en una transacción con respaldo JSON previo. La auditoría registra cada cambio.
"""
import argparse
import datetime
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
import psycopg2  # noqa: E402

RESTAURAR = [
    ("Tatiana León: domicilio y ficha EDE",
     """UPDATE estudiante SET calle = 'CAÑERIA 172 CASA B Nº 172 Cerro CORDILLERA', numero = NULL, sector = NULL,
            domicilio = 'CAÑERIA 172 CASA B Nº 172 Cerro CORDILLERA, Valparaíso',
            id_madre = NULL, id_padre = NULL, vive_con = NULL, identidad_genero = NULL,
            ciudad_nacimiento = NULL, region_nacimiento = NULL
        WHERE id_estudiante = 30598"""),
    ("Tatiana León: matrícula 2027 a «Por renovar»",
     """UPDATE matricula SET estado_renovacion = 'Por renovar', fecha_matricula = DATE '2027-03-01', numero_correlativo = NULL,
            invitacion_firma_destino = NULL, invitacion_firma_enviada_en = NULL
        WHERE id_matricula = 102816"""),
    ("Apoderado 17184: teléfono y domicilio",
     "UPDATE apoderado SET telefono = '45348289', domicilio = 'Sin registrar', calle = NULL, comuna = NULL, numero = NULL, sector = NULL WHERE id_apoderado = 17184"),
    ("Apoderado 17185: teléfono, domicilio, correo y nivel educacional",
     """UPDATE apoderado SET telefono = '35497822', domicilio = 'Sin registrar', correo_electronico = NULL,
            calle = NULL, comuna = NULL, numero = NULL, sector = NULL, nivel_educacional = NULL
        WHERE id_apoderado = 17185"""),
    ("Apoderados 10808 y 10809: quitar correo de TI",
     "UPDATE apoderado SET correo_electronico = NULL WHERE id_apoderado IN (10808, 10809) AND lower(correo_electronico) = 'diego.cabrera@slepvalparaiso.cl'"),
    ("Certificado RGM-2D2W-QQD0-AGVV anulado",
     "UPDATE documento_verificacion SET estado = 'anulado' WHERE codigo = 'RGM-2D2W-QQD0-AGVV' AND estado <> 'anulado'"),
    ("Firma SIMPLE de prueba 21", "DELETE FROM firma_matricula WHERE id_firma = 21"),
    ("Documento de respaldo de prueba 11", "DELETE FROM documento_matricula WHERE id_documento = 11"),
    ("Matrícula de prueba 103080", "DELETE FROM matricula WHERE id_matricula = 103080"),
    ("Ficha de salud de prueba", "DELETE FROM ficha_salud WHERE id_estudiante = 97820"),
    ("Alumno de prueba 97820", "DELETE FROM estudiante WHERE id_estudiante = 97820"),
    ("Apoderados de prueba 33577 y 18131", "DELETE FROM apoderado WHERE id_apoderado IN (33577, 18131)"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    c = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = c.cursor()
    cur.execute("SET search_path TO matriculas, public")
    cur.execute("SET LOCAL app.motivo = 'Limpieza de pruebas 04-12-2026 y restauracion de datos reales (TI)'")
    cur.execute("SET LOCAL app.origen = 'script:20_limpiar_pruebas_demo'")
    respaldo = {}
    for nombre, sql in (("estudiante", "SELECT row_to_json(x) FROM estudiante x WHERE id_estudiante IN (30598, 97820)"),
                        ("matricula", "SELECT row_to_json(x) FROM matricula x WHERE id_matricula IN (102816, 103080)"),
                        ("apoderado", "SELECT row_to_json(x) FROM apoderado x WHERE id_apoderado IN (17184, 17185, 10808, 10809, 33577, 18131)"),
                        ("firma_matricula", "SELECT row_to_json(x) FROM firma_matricula x WHERE id_firma = 21"),
                        ("documento_matricula", "SELECT row_to_json(x) FROM documento_matricula x WHERE id_documento = 11")):
        cur.execute(sql)
        respaldo[nombre] = [r[0] for r in cur.fetchall()]
    for desc, sql in RESTAURAR:
        cur.execute(sql)
        print(f"  {desc}: {cur.rowcount}")
    if a.apply:
        ruta = Path(__file__).resolve().parent / f"respaldo_limpieza_demo_{datetime.datetime.now():%Y%m%d_%H%M%S}.json"
        json.dump(respaldo, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        c.commit()
        print("APLICADO. Respaldo:", ruta)
    else:
        c.rollback()
        print("DRY-RUN: nada guardado. Agregue --apply.")


if __name__ == "__main__":
    main()
