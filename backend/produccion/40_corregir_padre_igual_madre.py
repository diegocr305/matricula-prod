# -*- coding: utf-8 -*-
"""Corrige estudiantes cuyo padre y madre apuntan a la MISMA persona (estudiante.id_padre = estudiante.id_madre).
Causa: la ficha EDE ofrecía «Es el apoderado titular» para el padre y para la madre a la vez, y la sugerencia automática
por parentesco no se retiraba al cambiar el parentesco del titular; el backend aceptaba guardar ambos con el mismo id.
Regla (según el parentesco registrado de esa persona, apoderado.relacion_estudiante):
  - «Madre»  -> id_padre = NULL (queda solo como madre).
  - «Padre»  -> id_madre = NULL (queda solo como padre).
  - cualquier otro valor -> NO se cambia; se lista para revisión manual (id_estudiante y parentesco, sin RUN ni nombres).
No toca sin_datos_padre / sin_datos_madre ni otras columnas.
Uso (desde backend/):
    python produccion/40_corregir_padre_igual_madre.py            # DRY-RUN: sesión de solo lectura, solo conteos
    python produccion/40_corregir_padre_igual_madre.py --apply    # respaldo JSON + UPDATE en una transacción
El respaldo va a produccion/respaldo_40_<fecha>.json (datos de menores: no se versiona).
"""
import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SQL = """
SELECT e.id_estudiante, e.id_padre, e.id_madre, e.id_apoderado_principal, e.id_apoderado_suplente,
       e.sin_datos_padre, e.sin_datos_madre, a.relacion_estudiante
FROM matriculas.estudiante e
JOIN matriculas.apoderado a ON a.id_apoderado = e.id_padre
WHERE e.id_padre IS NOT NULL AND e.id_padre = e.id_madre
ORDER BY e.id_estudiante
"""


def decidir(parentesco):
    """'quitar_padre', 'quitar_madre' o None (revisión manual). Lógica pura."""
    p = str(parentesco or "").strip().lower()
    return {"madre": "quitar_padre", "padre": "quitar_madre"}.get(p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    from database import get_db_connection, close_db_pool
    conn = get_db_connection()
    try:
        if not a.apply:
            conn.rollback()
            conn.set_session(readonly=True)
        cur = conn.cursor()
        cur.execute(SQL)
        cols = [d[0] for d in cur.description]
        filas = [dict(zip(cols, r)) for r in cur.fetchall()]
        acciones = Counter()
        revisar = []
        for f in filas:
            f["accion"] = decidir(f["relacion_estudiante"])
            acciones[f["accion"] or "revision_manual"] += 1
            if not f["accion"]:
                revisar.append(f)
        rol = lambda f: ("titular" if f["id_padre"] == f["id_apoderado_principal"] else
                         "suplente" if f["id_padre"] == f["id_apoderado_suplente"] else "otra persona")
        print(f"Estudiantes con id_padre = id_madre: {len(filas)}")
        print(f"  quitar padre (persona registrada como Madre): {acciones['quitar_padre']}")
        print(f"  quitar madre (persona registrada como Padre): {acciones['quitar_madre']}")
        print(f"  revisión manual (otro parentesco): {acciones['revision_manual']}")
        print("  por vínculo de la persona:", dict(Counter(rol(f) for f in filas)))
        print("  revisión manual por parentesco:",
              dict(Counter(str(f["relacion_estudiante"] or "(vacío)") for f in revisar)))
        for f in revisar:
            print(f"  REVISAR id_estudiante {f['id_estudiante']} (persona {rol(f)}, parentesco «{f['relacion_estudiante'] or ''}»)")
        if not a.apply:
            conn.rollback()
            print("DRY-RUN: no se escribió nada. Use --apply para corregir.")
            return
        cambiar = [f for f in filas if f["accion"]]
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            f"respaldo_40_{datetime.now():%Y%m%d_%H%M%S}.json")
        with open(ruta, "w", encoding="utf-8") as fh:
            json.dump({"estudiante": cambiar}, fh, ensure_ascii=False, indent=1, default=str)
        for f in cambiar:
            col = "id_padre" if f["accion"] == "quitar_padre" else "id_madre"
            cur.execute(f"UPDATE matriculas.estudiante SET {col} = NULL WHERE id_estudiante = %s "
                        "AND id_padre = id_madre AND id_padre = %s", (f["id_estudiante"], f["id_padre"]))
        conn.commit()
        print(f"APLICADO: {len(cambiar)} estudiantes corregidos. Respaldo: {ruta}")
    finally:
        conn.close()
        close_db_pool()


if __name__ == "__main__":
    main()
