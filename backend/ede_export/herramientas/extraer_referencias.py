"""Herramienta de desarrollo (no se usa en producción): lee la plantilla oficial SQLCipher del Mineduc y la
hoja ListValidations de listValidationData.xlsx, y escribe las instantáneas JSON versionadas en
backend/ede_export/datos/ (ref_chile.json y listas_validacion.json). Son catálogos públicos, sin datos personales.

Uso (desde backend/):
  python -m ede_export.herramientas.extraer_referencias --plantilla <db> --xlsx <listValidationData.xlsx>
"""
import argparse
import json
import os

CLAVE_PLANTILLA = "BD en blanco solo con parámetros definidos por Enlaces-Mineduc"  # clave pública de la plantilla vacía
DIR_DATOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "datos")


def _filas(cur, sql):
    cur.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, f)) for f in cur.fetchall()]


def extraer_ref_chile(plantilla: str) -> dict:
    from sqlcipher3 import dbapi2 as sqlcipher
    c = sqlcipher.connect(plantilla)
    c.execute(f"PRAGMA key='{CLAVE_PLANTILLA}'")
    c.execute("PRAGMA cipher_compatibility = 3")  # la plantilla se creó con SQLCipher 3
    cur = c.cursor()
    pais = _filas(cur, "SELECT RefCountryId AS id, Code AS code, Description AS description FROM RefCountry")
    estados = _filas(cur, "SELECT RefStateId AS id, Code AS code, Description AS description FROM RefState "
                          "WHERE RefStateId BETWEEN 63 AND 78")
    comunas = _filas(cur, "SELECT RefCountyId AS id, Code AS code, Description AS description FROM RefCounty")
    etnias = _filas(cur, "SELECT RefTribalAffiliationId AS id, Code AS code, Description AS description "
                         "FROM RefTribalAffiliation WHERE RefTribalAffiliationId BETWEEN 578 AND 586")
    grados = _filas(cur, "SELECT RefDegreeOrCertificateTypeId AS id, Code AS code, Description AS description "
                         "FROM RefDegreeOrCertificateType WHERE RefDegreeOrCertificateTypeId BETWEEN 15 AND 25")
    roles = _filas(cur, "SELECT RoleId AS id, Name AS description FROM Role")
    c.close()
    return {"RefCountry": pais, "RefState": estados, "RefCounty": comunas,
            "RefTribalAffiliation": etnias, "RefDegreeOrCertificateType": grados, "Role": roles}


def extraer_listas_validacion(xlsx: str) -> dict:
    import pandas as pd
    df = pd.read_excel(xlsx, sheet_name="ListValidations", dtype=str)
    salida = {}
    for col in df.columns:
        valores = [str(v) for v in df[col].dropna().tolist()]
        salida[str(col)] = valores
    return salida


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plantilla", required=True)
    ap.add_argument("--xlsx", required=True)
    ap.add_argument("--salida", default=DIR_DATOS)
    a = ap.parse_args(argv)
    os.makedirs(a.salida, exist_ok=True)
    ref = extraer_ref_chile(a.plantilla)
    listas = extraer_listas_validacion(a.xlsx)
    with open(os.path.join(a.salida, "ref_chile.json"), "w", encoding="utf-8") as f:
        json.dump(ref, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.salida, "listas_validacion.json"), "w", encoding="utf-8") as f:
        json.dump(listas, f, ensure_ascii=False, indent=1)
    print({k: len(v) for k, v in ref.items()}, {k: len(v) for k, v in listas.items()})


if __name__ == "__main__":
    main()
