"""Solo lectura: inspecciona la BD plantilla oficial del Mineduc (SQLCipher) del repo DockerEdeCode.
Uso: python "csv pruebas/libro-digital/inspeccionar_plantilla_ede.py" [tabla ...]
"""
import os
import sys

from sqlcipher3 import dbapi2 as sqlcipher

AQUI = os.path.dirname(os.path.abspath(__file__))
BD = os.path.join(AQUI, "DockerEdeCode", "ede", "ede", "ceds-nds-v7_1_encryptedD3.db")
CLAVE = "BD en blanco solo con parámetros definidos por Enlaces-Mineduc"  # clave pública de la plantilla vacía

c = sqlcipher.connect(BD)
c.execute(f"PRAGMA key='{CLAVE}'")
c.execute("PRAGMA cipher_compatibility = 3")  # la plantilla se creó con SQLCipher 3
tablas = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY 1")]
vistas = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='view' ORDER BY 1")]
if len(sys.argv) > 1:
    for t in sys.argv[1:]:
        cols = [f"{r[1]}:{r[2]}{'*' if r[3] else ''}" for r in c.execute(f'PRAGMA table_info("{t}")')]
        print(t, "->", ", ".join(cols))
        for fila in c.execute(f'SELECT * FROM "{t}" LIMIT 60'):
            print("   ", fila)
    sys.exit()
print("tablas:", len(tablas), "| vistas:", len(vistas), vistas)
llenas = []
for t in tablas:
    n = c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
    if n and not t.startswith("Ref"):
        llenas.append((t, n))
print("tablas NO-Ref con datos:", llenas)
print("tablas Ref:", sum(1 for t in tablas if t.startswith("Ref")))
