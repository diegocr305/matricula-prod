"""Borra el dato crudo (sige_importacion + sige_matricula_staging) cuya fecha de conservación venció.

Política acordada: se conserva el año escolar y UN AÑO MÁS (hasta el 31-12 del año siguiente).
El registro de cargas y cambios (sige_carga, sige_carga_cambio) NO se borra nunca.

    python -m etl.purgar_crudo            # muestra qué borraría
    python -m etl.purgar_crudo --apply    # borra
"""
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import get_db_connection  # noqa: E402


def main(apply: bool):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_importacion, rbd, anio, tipo_fuente, conservar_hasta, total_filas FROM sige_importacion "
                    "WHERE conservar_hasta < CURRENT_DATE ORDER BY conservar_hasta")
        vencidos = cur.fetchall()
        for i, rbd, anio, tipo, hasta, n in vencidos:
            print(f"  #{i} RBD {rbd} {anio} {tipo}: {n} filas, vencía el {hasta}")
        print(f"{len(vencidos)} importaciones vencidas.")
        if apply and vencidos:
            cur.execute("DELETE FROM sige_importacion WHERE conservar_hasta < CURRENT_DATE")   # el staging se borra en cascada
            conn.commit()
            print("Borradas.")
        elif not apply:
            print("DRY-RUN: no se borró nada. Use --apply para borrar.")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main("--apply" in sys.argv)
