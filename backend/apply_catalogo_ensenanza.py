"""Corrige los nombres de matriculas.catalogo_tipo_ensenanza.

El importador SIGE guardaba 'Importado desde SIGE' como nombre de cada código nuevo, por lo
que los filtros y la grilla mostraban solo el código. Este script deja el nombre real.

Idempotente. DRY-RUN por defecto; usar --apply para escribir.
Solo toca los códigos de catalogo_ensenanza.TIPOS_ENSENANZA y solo si el nombre difiere.

    python apply_catalogo_ensenanza.py            # muestra qué cambiaría
    python apply_catalogo_ensenanza.py --apply    # aplica
"""
import sys

from catalogo_ensenanza import TIPOS_ENSENANZA
from database import get_db_connection


def main(apply: bool) -> None:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT codigo, descripcion FROM catalogo_tipo_ensenanza")
        actuales = {int(c): d for c, d in cur.fetchall()}

        cambios, nuevos = [], []
        for codigo, (nombre, _nivel) in TIPOS_ENSENANZA.items():
            if codigo not in actuales:
                nuevos.append((codigo, nombre))
            elif actuales[codigo] != nombre:
                cambios.append((codigo, actuales[codigo], nombre))

        for codigo, antes, despues in cambios:
            print(f"  ACTUALIZA {codigo}: '{antes}' -> '{despues}'")
        for codigo, nombre in nuevos:
            print(f"  INSERTA   {codigo}: '{nombre}'")
        sin_nombre = sorted(c for c in actuales if c not in TIPOS_ENSENANZA)
        if sin_nombre:
            print(f"  AVISO: códigos en la BD sin nombre definido en catalogo_ensenanza.py: {sin_nombre}")
        print(f"Total: {len(cambios)} por actualizar, {len(nuevos)} por insertar.")

        if not apply:
            print("DRY-RUN: no se escribió nada. Use --apply para aplicar.")
            return
        for codigo, _antes, despues in cambios:
            cur.execute("UPDATE catalogo_tipo_ensenanza SET descripcion = %s WHERE codigo = %s", (despues, codigo))
        for codigo, nombre in nuevos:
            cur.execute("INSERT INTO catalogo_tipo_ensenanza (codigo, descripcion) VALUES (%s, %s)", (codigo, nombre))
        conn.commit()
        print("Aplicado.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main("--apply" in sys.argv)
