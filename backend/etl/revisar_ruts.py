"""Solo lectura. Para cada colegio, cruza los alumnos que están SOLO en la planilla
con los que están SOLO en SIGE y propone la pareja probable (misma fecha de nacimiento
y nombre parecido, o RUN casi igual). Sirve para detectar RUN mal escritos o IPE
que en SIGE ya se actualizaron a RUN.

Uso (desde backend/):  python -m etl.revisar_ruts            -> etl/salida/posibles_ruts.csv
"""
import csv
import difflib
import glob
import os
import unicodedata

from etl.extraer_planilla import leer_planilla
from etl.extraer_sige import leer_sige

BASE = os.path.join(os.path.dirname(__file__), "..", "..", "csv pruebas", "matricula_2026")
SALIDA = os.path.join(os.path.dirname(__file__), "salida")


def _norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return " ".join(t.split())


def _nombre(r):
    return _norm(f"{r.get('nombres','')} {r.get('apellido_paterno','')} {r.get('apellido_materno','')}")


def _dist(a, b):
    return sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))


def revisar(rbd):
    carpeta = os.path.join(BASE, rbd)
    sige = leer_sige(glob.glob(os.path.join(carpeta, "*.xls")))[0]
    plan = {}
    for f in glob.glob(os.path.join(carpeta, "*.xlsx")):
        plan.update(leer_planilla(f)[0])
    solo_p = {k: v for k, v in plan.items() if k not in sige}
    solo_s = {k: v for k, v in sige.items() if k not in plan}
    filas = []
    for kp, p in solo_p.items():
        mejor = None
        for ks, s in solo_s.items():
            mismo_nac = bool(p.get("fecha_nacimiento")) and p.get("fecha_nacimiento") == s.get("fecha_nacimiento")
            sim = difflib.SequenceMatcher(None, _nombre(p), _nombre(s)).ratio()
            d = _dist(kp, ks)
            puntaje = (2 if mismo_nac else 0) + sim + (1 if d <= 2 else 0)
            if (mismo_nac and sim >= 0.6) or d <= 1 or sim >= 0.9:
                if mejor is None or puntaje > mejor[0]:
                    mejor = (puntaje, ks, s, mismo_nac, sim, d)
        if mejor:
            _, ks, s, nac, sim, d = mejor
            filas.append([rbd, kp, f"{p.get('nombres','')} {p.get('apellido_paterno','')} {p.get('apellido_materno','')}".strip(),
                          ks, f"{s.get('nombres','')} {s.get('apellido_paterno','')} {s.get('apellido_materno','')}".strip(),
                          "si" if nac else "no", round(sim, 2), d, "IPE" if ks.startswith("100") else "RUN"])
        else:
            filas.append([rbd, kp, f"{p.get('nombres','')} {p.get('apellido_paterno','')} {p.get('apellido_materno','')}".strip(),
                          "", "", "", "", "", "SIN PAREJA EN SIGE"])
    return filas, len(solo_p)


def main():
    os.makedirs(SALIDA, exist_ok=True)
    todas = []
    for rbd in sorted(os.listdir(BASE)):
        if glob.glob(os.path.join(BASE, rbd, "*.xls")) and glob.glob(os.path.join(BASE, rbd, "*.xlsx")):
            f, _ = revisar(rbd)
            todas += f
    ruta = os.path.join(SALIDA, "posibles_ruts.csv")
    with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["rbd", "run_planilla", "nombre_planilla", "run_sige", "nombre_sige", "misma_fecha_nac",
                    "similitud_nombre", "digitos_distintos", "tipo_sige"])
        w.writerows(todas)
    con = sum(1 for x in todas if x[3])
    print(f"Solo en planilla: {len(todas)} | con pareja probable en SIGE: {con} | sin pareja: {len(todas) - con}")
    print(ruta)


if __name__ == "__main__":
    main()
