"""Completa capacidad en los 2 cursos 2027 que quedaron sin ella (fuera de la declaracion del Mineduc):
  * 1502 3° Medio G (410): 35, igual que los otros 3° medios 410 del colegio.
  * 1511 Laboral 2 A (212, educacion especial): la capacidad mas frecuente de los demas cursos especiales del colegio.
Solo si esta NULL (no pisa nada). DRY-RUN por defecto; --apply."""
import os
import sys
from collections import Counter

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
from dotenv import load_dotenv
load_dotenv(os.path.join(AQUI, "..", ".env"))
import psycopg2

con = psycopg2.connect(os.environ["DATABASE_URL"])
cur = con.cursor()
cambios = []
cur.execute("SELECT o.id, o.curso_etiqueta FROM matriculas.oferta_educativa o JOIN matriculas.establecimiento e USING(id_establecimiento) "
            "WHERE e.rbd='1502' AND o.anio=2027 AND o.cod_tipo_ensenanza=410 AND o.cod_grado=3 AND o.letra='G' AND o.capacidad_autorizada IS NULL")
for i, et in cur.fetchall():
    cambios.append((i, et, 35))
cur.execute("SELECT o.id, o.curso_etiqueta, o.id_establecimiento FROM matriculas.oferta_educativa o JOIN matriculas.establecimiento e USING(id_establecimiento) "
            "WHERE e.rbd='1511' AND o.anio=2027 AND o.cod_tipo_ensenanza=212 AND o.capacidad_autorizada IS NULL")
for i, et, ide in cur.fetchall():
    cur.execute("SELECT capacidad_autorizada FROM matriculas.oferta_educativa WHERE id_establecimiento=%s AND anio=2027 AND cod_tipo_ensenanza BETWEEN 212 AND 218 "
                "AND capacidad_autorizada IS NOT NULL", (ide,))
    caps = Counter(r[0] for r in cur.fetchall())
    if caps:
        cambios.append((i, et, caps.most_common(1)[0][0]))
for c in cambios:
    print(c)
if "--apply" in sys.argv:
    for i, et, cap in cambios:
        cur.execute("UPDATE matriculas.oferta_educativa SET capacidad_autorizada=%s, cupos_ofrecidos=COALESCE(cupos_ofrecidos,%s), actualizado_en=now() WHERE id=%s AND capacidad_autorizada IS NULL", (cap, cap, i))
    con.commit(); print("Aplicado.")
else:
    con.rollback(); print("DRY-RUN.")
