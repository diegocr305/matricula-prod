"""Completa capacidad_autorizada y cupos_ofrecidos 2027 desde la declaracion oficial de cupos (SAE).

Reglas (decididas con el dueño):
  * NO pisa nada: solo toca filas YA existentes de oferta_educativa con capacidad_autorizada NULL.
  * NO crea cursos (los colegios sin estructura no se siembran).
  * Solo colegios con PDF de declaracion.
  * Solo si el numero de cursos del grado en el sistema coincide con el declarado y el grupo no es
    tecnico-profesional (las especialidades se reparten a mano).
  * Reparto exacto: cupos // cursos, el resto a las primeras letras (la suma = cupos declarados).
  * Las filas que ya tienen capacidad distinta de la propuesta NO se tocan: salen en el CSV de diferencias.
DRY-RUN por defecto; --apply escribe en una transaccion y deja respaldo JSON.
"""
import argparse
import csv
import importlib.util
import json
import os
import sys
from collections import defaultdict
from datetime import datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
spec = importlib.util.spec_from_file_location("cruce44", os.path.join(AQUI, "44_cruce_declaracion_cupos.py"))
c44 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c44)


def repartir(cupos, letras):
    n = len(letras)
    base, resto = divmod(cupos, n)
    return {l: base + (1 if i < resto else 0) for i, l in enumerate(sorted(letras))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--anio", type=int, default=2027)
    ap.add_argument("--carpeta", default=c44.CARPETA)
    a = ap.parse_args()

    import glob
    docs, vistos = [], set()
    for ruta in sorted(glob.glob(os.path.join(a.carpeta, "*.pdf"))):
        d = c44.parsear_pdf(ruta)
        if d["rbd"] and d["rbd"] not in vistos:
            vistos.add(d["rbd"])
            docs.append(d)
    dec = defaultdict(lambda: {"cupos": 0, "n": 0})
    for d in docs:
        for f in d["filas"]:
            if f["sede"] != "principal":
                continue
            x = dec[(d["rbd"], f["grupo"], f["grado"])]
            x["cupos"] += f["cupos"]
            x["n"] += f["n_cursos"]

    from dotenv import load_dotenv
    load_dotenv(os.path.join(AQUI, "..", ".env"))
    import psycopg2
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = con.cursor()
    cur.execute("SELECT id_establecimiento, rbd FROM matriculas.establecimiento")
    id2rbd = {r[0]: str(r[1]) for r in cur.fetchall()}
    cur.execute("SELECT id_establecimiento, estado FROM matriculas.proceso_anual WHERE anio=%s", (a.anio,))
    cerrados = {r[0] for r in cur.fetchall() if r[1] == "cerrado"}
    cur.execute(
        "SELECT id, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, capacidad_autorizada, cupos_ofrecidos "
        "FROM matriculas.oferta_educativa WHERE anio=%s ORDER BY id", (a.anio,))
    grupos = defaultdict(list)
    for r in cur.fetchall():
        rbd = id2rbd.get(r[1])
        grupos[(rbd, c44.grupo_sistema(r[2]), r[3])].append(r)

    cambios, diferencias, omitidos = [], [], []
    for (rbd, g, gr), filas in sorted(grupos.items(), key=lambda t: (str(t[0][0]), t[0][1], t[0][2] or 0)):
        if rbd not in vistos or g == "otro":
            continue
        x = dec.get((rbd, g, gr))
        if x is None:
            continue
        sin_cap = [f for f in filas if f[5] is None]
        if g == "media_tp":
            if sin_cap:
                omitidos.append((rbd, g, gr, "TP: repartir por especialidad a mano", len(sin_cap)))
            continue
        if len(filas) != x["n"]:
            if sin_cap:
                omitidos.append((rbd, g, gr, f"cursos sistema {len(filas)} != declarados {x['n']}", len(sin_cap)))
            continue
        if any(f[1] in cerrados for f in filas):
            continue
        letras = [f[4] for f in filas]
        if len(set(letras)) != len(letras):
            omitidos.append((rbd, g, gr, "letras repetidas", len(sin_cap)))
            continue
        prop = repartir(x["cupos"], letras)
        for f in filas:
            if f[5] is None:
                cambios.append({"id": f[0], "rbd": rbd, "grupo": g, "grado": gr, "letra": f[4],
                                "capacidad_nueva": prop[f[4]], "cupos_previos": f[6]})
            elif f[5] != prop[f[4]]:
                diferencias.append({"rbd": rbd, "grupo": g, "grado": gr, "letra": f[4], "capacidad_sistema": f[5],
                                    "cupos_ofrecidos_sistema": f[6], "propuesta_mineduc": prop[f[4]],
                                    "total_sistema": sum(z[5] or 0 for z in filas), "total_declarado": x["cupos"]})

    print(f"Filas a completar: {len(cambios)} en {len({c['rbd'] for c in cambios})} colegios")
    print(f"Filas con capacidad distinta a la declarada (NO se tocan): {len(diferencias)} en {len({d['rbd'] for d in diferencias})} colegios")
    print(f"Grados omitidos con filas sin capacidad: {len(omitidos)}")
    for o in omitidos:
        print("  omitido", o)
    c44.SALIDA = os.path.join(AQUI, "..", "..", "csv pruebas", "declaracion_cupos_2027", "salida")
    if cambios:
        c44.escribir("04_capacidad_a_completar.csv", cambios, list(cambios[0].keys()))
    if diferencias:
        c44.escribir("05_capacidad_distinta_a_decidir.csv", diferencias, list(diferencias[0].keys()))
    if omitidos:
        c44.escribir("06_omitidos.csv", [dict(zip(["rbd", "grupo", "grado", "motivo", "filas_sin_capacidad"], o)) for o in omitidos],
                     ["rbd", "grupo", "grado", "motivo", "filas_sin_capacidad"])

    if not a.apply:
        print("DRY-RUN: no se escribio nada. Use --apply.")
        con.rollback()
        return
    if not cambios:
        print("Nada que aplicar.")
        return
    resp = os.path.join(AQUI, f"respaldo_oferta_capacidad_{datetime.now():%Y%m%d_%H%M%S}.json")
    with open(resp, "w", encoding="utf-8") as fh:
        json.dump([{"id": c["id"], "capacidad_autorizada": None, "cupos_ofrecidos": c["cupos_previos"]} for c in cambios], fh)
    print("Respaldo:", resp)
    try:
        for c in cambios:
            cur.execute(
                "UPDATE matriculas.oferta_educativa SET capacidad_autorizada=%s, "
                "cupos_ofrecidos=COALESCE(cupos_ofrecidos,%s), actualizado_en=now() "
                "WHERE id=%s AND capacidad_autorizada IS NULL",
                (c["capacidad_nueva"], c["capacidad_nueva"], c["id"]))
        con.commit()
        print("Aplicado.")
    except Exception:
        con.rollback()
        raise


if __name__ == "__main__":
    main()
