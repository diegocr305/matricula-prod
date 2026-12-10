"""HERRAMIENTA 31 (solo lectura): firmas SIMPLE guardadas en firma_matricula cuya matricula no quedo 'Firmada'.

La Edge Function sync-matricula guarda la firma y despues actualiza la matricula en dos operaciones separadas; si la
segunda falla, la firma queda a medias. El barrido del backend avisa a TI una vez al dia; este script muestra el detalle
(id_matricula, RBD, fecha de la firma, estados actuales), sin datos personales. No escribe nada.

Uso (desde backend/):  python produccion/31_conciliar_firmas.py
Para corregir un caso: confirmar con el colegio y reenviar la firma desde SIMPLE, o actualizar la matricula a mano con
las respuestas guardadas en firma_matricula.respuestas.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import get_db_connection  # noqa: E402


def main():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SET TRANSACTION READ ONLY")
    cur.execute("""
        SELECT m.id_matricula, es.rbd, m.anio_escolar, m.estado, m.estado_firma, m.estado_renovacion, f.fecha_firma
          FROM matriculas.firma_matricula f
          JOIN matriculas.matricula m ON m.id_matricula = f.id_matricula
          JOIN matriculas.establecimiento es ON es.id_establecimiento = m.id_establecimiento
         WHERE f.estado = 'firmado' AND lower(COALESCE(m.estado_firma, '')) <> 'firmada' AND m.estado <> 'Anulada'
         ORDER BY f.fecha_firma""")
    filas = cur.fetchall()
    print(f"Firmas parciales: {len(filas)}")
    for f in filas:
        print(f"  id_matricula {f[0]} | RBD {f[1]} | {f[2]} | estado {f[3]} | firma {f[4]} | renovacion {f[5]} | firmada en SIMPLE {f[6]}")
    conn.rollback()
    conn.close()


if __name__ == "__main__":
    main()
