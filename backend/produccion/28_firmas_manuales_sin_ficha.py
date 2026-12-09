"""HERRAMIENTA 28 - Matriculas del wizard con firma manual (papel) que aun no tienen la ficha firmada registrada.
El metodo 'Manual (Papel)' del wizard guarda la matricula 'Activa' con metodo_firma 'Manual', estado_firma 'Pendiente' y
sin escaneo; la firma nunca se registraba (steering 06). Este script SOLO LEE (transaccion READ ONLY, no tiene --apply):
cuenta esas matriculas del anio por colegio y lista sus id_matricula. No imprime RUN ni nombres.
Uso (desde backend/):
    python produccion/28_firmas_manuales_sin_ficha.py [--anio 2027]
"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
SQL = """
    SELECT est.rbd, m.id_matricula
    FROM matricula m
    JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento
    WHERE m.anio_escolar = %s
      AND lower(coalesce(m.metodo_firma, '')) LIKE 'manual%%'
      AND lower(coalesce(m.estado_firma, '')) <> 'firmada'
      AND lower(coalesce(m.estado_renovacion, '')) <> 'firmada'
      AND lower(coalesce(m.estado, '')) NOT IN ('anulada', 'retirado', 'retirada', 'inactiva', 'inactivo', 'promovido', 'repitente', 'pendiente retiro')
    ORDER BY est.rbd, m.id_matricula"""
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--anio", type=int, default=2027)
    a = ap.parse_args()
    from database import get_db_connection
    conn = get_db_connection()
    conn.autocommit = False
    cur = conn.cursor()
    try:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute(SQL, (a.anio,))
        por_colegio = {}
        for rbd, id_mat in cur.fetchall():
            por_colegio.setdefault(rbd, []).append(id_mat)
        for rbd, ids in por_colegio.items():
            print(f"RBD {rbd}: {len(ids)} matricula(s): {', '.join(str(i) for i in ids)}")
        print(f"Total {a.anio} sin ficha firmada (papel): {sum(len(v) for v in por_colegio.values())}")
        conn.rollback()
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
