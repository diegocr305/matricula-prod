"""HERRAMIENTA 32: alinea el texto del curso de las matriculas con la estructura de cursos del colegio.

La pre-matricula automatica (script 21) pudo escribir textos como «Kinder A» y la estructura del colegio tiene
«2° nivel de Transicion (Kinder) A» para el mismo (tipo, grado, letra). El servidor acepta la matricula, pero la
pantalla podia avisar «no esta en la estructura confirmada» y confundir al funcionario.
Para cada matricula del anio no anulada cuyo (colegio, tipo, grado, letra) existe en `curso` y cuyo texto no es una
variante conocida de ese curso, cambia `matricula.curso` a la etiqueta del curso. No toca matriculas sin curso
equivalente, correlativos ni estados. La logica vive en services/alineacion_curso_service.py (la misma que usa
proceso_anual_service.guardar_estructura al confirmar o modificar la estructura).
DRY-RUN por defecto; --apply guarda con respaldo JSON.
Uso (desde backend/): python produccion/32_alinear_texto_curso_2027.py [--anio 2027] [--rbd 1534] [--apply]
"""
import json
import os
import sys
from collections import Counter
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import get_db_connection  # noqa: E402
from services.alineacion_curso_service import alinear_texto_curso  # noqa: E402


def main():
    aplicar = "--apply" in sys.argv
    rbd = sys.argv[sys.argv.index("--rbd") + 1] if "--rbd" in sys.argv else None
    anio = int(sys.argv[sys.argv.index("--anio") + 1]) if "--anio" in sys.argv else 2027
    conn = get_db_connection()
    cur = conn.cursor()
    cambios = alinear_texto_curso(cur, anio, rbd=rbd, aplicar=True)
    print(f"Matriculas a alinear: {len(cambios)}")
    for (r, a, b), n in sorted(Counter((c["rbd"], c["curso_anterior"], c["curso_nuevo"]) for c in cambios).items()):
        print(f"  RBD {r}: '{a}' -> '{b}' ({n})")
    if aplicar:
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"respaldo_32_{datetime.now():%Y%m%d_%H%M%S}.json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump([{"id_matricula": c["id_matricula"], "curso_anterior": c["curso_anterior"]} for c in cambios],
                      f, ensure_ascii=False, indent=1)
        conn.commit()
        print("APLICADO. Respaldo:", ruta)
    else:
        conn.rollback()
        print("DRY-RUN: no se escribio nada. Use --apply para guardar.")
    conn.close()


if __name__ == "__main__":
    main()
