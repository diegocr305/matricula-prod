"""Barrido manual de avisos del proceso anual (steering 28). No hay tarea periodica nueva (evita duplicar envios).
- Al Director/a de cada colegio en configuracion: los pasos que faltan para activar.
- Al Director/a: alertas criticas de la proyeccion (grado con demanda sin cursos, deficit de cupos, cupos sobre capacidad...).
- A UATP: colegios con deficit de cupos.
Los avisos se deduplican por usuario, tipo y colegio cada 24 horas. Solo crea filas en aviso_usuario (campana del sistema).
DRY-RUN por defecto (rollback): cuenta lo que avisaria. Con --apply guarda.
Uso (desde backend/):
    python produccion/23_avisos_proceso_anual.py --anio 2027           # DRY-RUN
    python produccion/23_avisos_proceso_anual.py --anio 2027 --apply
"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--anio", type=int, default=2027)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    from database import get_db_connection
    from services import proyeccion_service
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        r = proyeccion_service.barrer_avisos(cur, a.anio)
        if r["no_disponible"]:
            print("ABORTADO: falta aplicar apply_proceso_anual_migration.py.")
            conn.rollback()
            sys.exit(1)
        print(f"Colegios revisados: {r['colegios']}. Avisos {'creados' if a.apply else 'que se crearian'}: {r['avisos']}.")
        if r.get("sin_columna_resuelto"):
            print("AVISO: falta apply_aviso_resuelto_migration.py; sin ella no se crean avisos de pasos ni de alertas.")
        if a.apply:
            conn.commit()
            print("APLICADO.")
        else:
            conn.rollback()
            print("DRY-RUN: nada se guardo. Use --apply para crear los avisos.")
    finally:
        cur.close()
        conn.close()
if __name__ == "__main__":
    main()
