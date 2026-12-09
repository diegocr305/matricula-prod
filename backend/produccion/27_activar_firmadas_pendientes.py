"""HERRAMIENTA 27 - Pasar a 'Activa' las matriculas 'Pendiente Firma' ya firmadas con Clave Unica.

La Edge Function sync-matricula al firmar solo pone estado_firma / estado_renovacion = 'Firmada'; el estado queda en
'Pendiente Firma' y la grilla no ofrecia 'Emitir documento'. El backend ya las pasa a 'Activa' con un barrido periodico
(services/activar_firmadas_service.py); este script hace lo mismo una vez, para las que ya estaban.

DRY-RUN por defecto (transaccion READ ONLY): solo cuenta, por anio y en total. No imprime RUN ni nombres.
--apply hace un UPDATE condicional e idempotente (una segunda corrida deja 0).

Uso (desde backend/):
    python produccion/27_activar_firmadas_pendientes.py            # DRY-RUN
    python produccion/27_activar_firmadas_pendientes.py --apply
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="Escribe (por defecto solo cuenta).")
    a = ap.parse_args()
    from database import get_db_connection
    from services import activar_firmadas_service as svc
    conn = get_db_connection()
    conn.autocommit = False
    cur = conn.cursor()
    try:
        if not a.apply:
            cur.execute("SET TRANSACTION READ ONLY")
        total = svc.contar_pendientes(cur)
        cur.execute(f"SELECT anio_escolar, COUNT(*) FROM matricula WHERE {svc._FILTRO} GROUP BY anio_escolar ORDER BY 1")
        for anio, n in cur.fetchall():
            print(f"  anio {anio}: {n}")
        print(f"Matriculas 'Pendiente Firma' con estado_firma 'Firmada': {total}")
        if a.apply:
            n = svc.activar(cur)
            conn.commit()
            print(f"APLICADO: {n} pasaron a 'Activa'.")
        else:
            conn.rollback()
            print("DRY-RUN: no se escribio nada. Use --apply para activarlas.")
        return 0
    except Exception as e:
        conn.rollback()
        print(f"ERROR: {e}")
        return 1
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
