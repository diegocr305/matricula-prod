"""HERRAMIENTA 36: foto diaria del proceso de matricula (tabla proceso_foto_diaria, vista ejecutiva).
Escribe la foto de HOY por colegio (proyectados, matriculados, por confirmar, firmas, nuevos SAE; solo conteos) y, con
--reconstruir, rellena dias anteriores con una curva APROXIMADA (no considera retiros ni anulaciones posteriores; nunca pisa
una foto real). Requiere apply_foto_diaria_migration.py aplicada para escribir.
DRY-RUN por defecto: calcula e imprime SOLO numeros (sin RUN ni nombres) y no escribe. --apply escribe.
Uso (desde backend/):
    python produccion/36_foto_diaria.py [--anio 2027] [--reconstruir] [--apply]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import get_db_connection  # noqa: E402
from reglas_vista_ejecutiva import anio_admision_vigente  # noqa: E402
from services import foto_diaria_service as fds  # noqa: E402
from services.matricula_service import info_anios_matricula  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--anio", type=int, default=None)
    ap.add_argument("--reconstruir", action="store_true")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    anio = a.anio or anio_admision_vigente(info_anios_matricula())
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not a.apply:
            cur.execute("SET TRANSACTION READ ONLY")
        existe = fds.tabla_existe(cur)
        print(f"Modo: {'APPLY' if a.apply else 'DRY-RUN (no escribe)'} | ano {anio} | tabla proceso_foto_diaria: "
              f"{'existe' if existe else 'NO existe (aplique apply_foto_diaria_migration.py)'}")
        if a.apply and not existe:
            print("ABORTADO: falta la tabla.")
            sys.exit(1)
        filas = fds.filas_de_hoy(anio)
        t = fds.totales_fotos(filas)
        grupos = fds.totales_fotos_por_grupo(filas)
        print("  Desglose (sub-grupos sin proceso SAE cuentan todos sus niveles; total SLEP = SAE + sub-grupos):")
        etiquetas = dict(__import__("reglas_vista_ejecutiva").SUBGRUPOS)
        lineas = [("Colegios con proceso SAE", grupos["sae"])] + [(etiquetas[c], g) for c, g in grupos["subgrupos"].items()]
        lineas.append(("Total SLEP (SAE + sub-grupos)", grupos["total_slep"]))
        for rotulo, tg in lineas:
            n = f" ({tg['colegios_total']} establecimientos)" if "colegios_total" in tg else ""
            print(f"  {rotulo}{n}: proyectados {tg['proyectados']} | matriculados {tg['matriculados']} | por confirmar {tg['por_confirmar']}")
        print(f"Foto de hoy (total SLEP): {len(filas)} colegios | proyectados {t['proyectados']} | matriculados {t['matriculados']} | "
              f"por confirmar {t['por_confirmar']} | firmadas CU {t['firmadas_cu']} | firmadas papel {t['firmadas_papel']} | "
              f"nuevos SAE sin matricular {t['nuevos_sae_sin_matricular']}")
        if a.apply:
            for f in filas:
                cur.execute(fds.SQL_UPSERT, f)
            print(f"Escritas {len(filas)} filas de la foto de hoy.")
        if a.reconstruir:
            if a.apply:
                r = fds.reconstruir(cur, anio)
                print(f"Reconstruccion: {r['filas']} filas, {r['dias']} dias, de {r['desde']} a {r['hasta']} (aproximada).")
            else:
                filas_r = fds.filas_reconstruidas(cur, anio)
                dias = sorted({f["fecha"] for f in filas_r})
                print(f"Reconstruccion (no escribe): {len(filas_r)} filas, {len(dias)} dias"
                      + (f", de {dias[0]} a {dias[-1]}" if dias else "") + " (aproximada).")
        if a.apply:
            conn.commit()
            print("APLICADO.")
        else:
            conn.rollback()
            print("DRY-RUN: no se escribio nada. Use --apply para guardar.")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
