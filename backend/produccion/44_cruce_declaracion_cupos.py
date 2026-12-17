"""Cruce de la declaracion oficial de cupos SAE 2027 (PDF Mineduc) contra el RGM.

SOLO LECTURA (transaccion READ ONLY). No escribe en la base.
Uso (desde backend/):
    python produccion/44_cruce_declaracion_cupos.py [--carpeta RUTA] [--salida RUTA] [--solo-parser]

Genera CSVs (sin datos personales) en la carpeta de salida.
"""
import argparse
import csv
import glob
import os
import re
import sys
from collections import defaultdict

import pdfplumber

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))

CARPETA = os.path.join(AQUI, "..", "..", "csv pruebas", "declaracion_cupos_2027", "declaracindecuposfinal")
SALIDA = os.path.join(AQUI, "..", "..", "csv pruebas", "declaracion_cupos_2027", "salida")

GRADO_RE = r"(1erniveldeTransición\(Pre-kinder\)|2°niveldeTransición\(Kinder\)|\d°básico|\d°medio)"
FILA_RE = re.compile(
    r"^(?P<pre>.*?)" + GRADO_RE + r"\s+(?P<jornada>[A-ZÁÉÍÓÚÑ\-]+)\s+(?P<genero>MIXTO|FEMENINO|MASCULINO|[A-ZÁÉÍÓÚÑ]+)\s+"
    r"(?P<cupos>\d+)\s+(?P<cursos>\d+)\s+(?P<preinscr>\d+)\s+\S+\s+\S+\s*$"
)
REP_RE = re.compile(r"^(?P<pre>.*?)" + GRADO_RE + r"\s+(?P<letra>[A-Z])\s+(?P<rep>\d+)\s*$")
PREFIJOS = ("Educación", "Enseñanza", "SEDE", "Nivel", "Totales", "Tipo-", "Repitientes", "El Establec", "ElEstablec")


def grupo_de(pre: str) -> str:
    if "Parvularia" in pre:
        return "parvularia"
    if "Básica" in pre:
        return "basica"
    if "Humanista" in pre:
        return "media_hc"
    if "Técnico" in pre or "Tecnico" in pre:
        return "media_tp"
    return "otro"


def grado_num(tok: str) -> int:
    if tok.startswith("1erniveldeTransición"):
        return 4
    if tok.startswith("2°niveldeTransición"):
        return 5
    return int(tok[0])


def parsear_pdf(ruta):
    with pdfplumber.open(ruta) as p:
        texto = "\n".join((pg.extract_text() or "") for pg in p.pages)
    m = re.search(r"RBD\s+(\d+)", texto)
    rbd = m.group(1) if m else ""
    m = re.search(r"NombredelEstablecimiento\s+(.+)", texto)
    nombre = m.group(1).strip() if m else ""
    i = texto.find("DECLARACIÓNDECUPOS")
    j = texto.find("REPITENCIA")
    bloque = texto[i:j] if i >= 0 and j > i else ""
    sede = "principal"
    filas = []
    ultima = None
    for ln in bloque.splitlines():
        ln = ln.strip()
        if ln.startswith("SEDEANEXO"):
            sede = "anexo"
            ultima = None
            continue
        f = FILA_RE.match(ln)
        if f:
            d = f.groupdict()
            grado_tok = re.search(GRADO_RE, ln).group(1)
            ultima = {
                "rbd": rbd, "sede": sede, "grupo": grupo_de(d["pre"]), "grado": grado_num(grado_tok),
                "jornada": d["jornada"], "cupos": int(d["cupos"]), "n_cursos": int(d["cursos"]),
                "preinscr": int(d["preinscr"]), "especialidad": "",
            }
            filas.append(ultima)
        elif ultima is not None and ln and not ln.startswith(PREFIJOS) and not ln.startswith(("2/", "1/", "3/")):
            if not ultima["especialidad"]:
                ultima["especialidad"] = ln
    rep = []
    k = texto.find("Tipo-Enseñanza")
    for ln in texto[k:].splitlines() if k >= 0 else []:
        r = REP_RE.match(ln.strip())
        if r:
            g = re.search(GRADO_RE, ln).group(1)
            rep.append({"rbd": rbd, "grupo": grupo_de(r.group("pre")), "grado": grado_num(g), "letra": r.group("letra")})
    return {"rbd": rbd, "nombre": nombre, "filas": filas, "letras": rep}


def grupo_sistema(cod_tipo):
    if cod_tipo == 10:
        return "parvularia"
    if cod_tipo == 110:
        return "basica"
    if cod_tipo == 310:
        return "media_hc"
    if cod_tipo in (410, 510, 610, 810):
        return "media_tp"
    return "otro"


def escribir(nombre, filas, cols):
    os.makedirs(SALIDA, exist_ok=True)
    ruta = os.path.join(SALIDA, nombre)
    with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)
    print(f"  -> {os.path.normpath(ruta)} ({len(filas)} filas)")


def main():
    global SALIDA
    ap = argparse.ArgumentParser()
    ap.add_argument("--carpeta", default=CARPETA)
    ap.add_argument("--salida", default=SALIDA)
    ap.add_argument("--solo-parser", action="store_true")
    ap.add_argument("--anio", type=int, default=2027)
    a = ap.parse_args()
    SALIDA = a.salida

    docs = []
    for ruta in sorted(glob.glob(os.path.join(a.carpeta, "*.pdf"))):
        d = parsear_pdf(ruta)
        d["archivo"] = os.path.basename(ruta)
        docs.append(d)
    print(f"PDF leidos: {len(docs)}")
    rbd_vistos = defaultdict(list)
    for d in docs:
        rbd_vistos[d["rbd"]].append(d["archivo"])
        if not d["filas"]:
            print(f"  ATENCION sin filas de cupos: {d['archivo']}")
        prefijo = d["archivo"].split("-")[0].split(" ")[0]
        if prefijo != d["rbd"]:
            print(f"  ATENCION archivo {d['archivo']} dice RBD {prefijo} pero el PDF trae RBD {d['rbd']}")
    for rbd, fs in rbd_vistos.items():
        if len(fs) > 1:
            print(f"  ATENCION RBD {rbd} repetido en: {fs} (se usa solo el primero)")
    vistos = set()
    unicos = []
    for d in docs:
        if d["rbd"] not in vistos:
            vistos.add(d["rbd"])
            unicos.append(d)
    docs = unicos

    # Declarado agregado por (rbd, grupo, grado)
    dec = defaultdict(lambda: {"cupos": 0, "n_cursos": 0, "preinscr": 0, "jornadas": set(), "espec": set()})
    for d in docs:
        for f in d["filas"]:
            k = (d["rbd"], f["grupo"], f["grado"])
            x = dec[k]
            x["cupos"] += f["cupos"]
            x["n_cursos"] += f["n_cursos"]
            x["preinscr"] += f["preinscr"]
            x["jornadas"].add(f["jornada"])
            if f["especialidad"]:
                x["espec"].add(f["especialidad"])
    letras = defaultdict(set)
    for d in docs:
        for r in d["letras"]:
            letras[(d["rbd"], r["grupo"], r["grado"])].add(r["letra"])
    nombres = {d["rbd"]: d["nombre"] for d in docs}

    declarado_rows = []
    for (rbd, g, gr), x in sorted(dec.items()):
        declarado_rows.append({
            "rbd": rbd, "colegio": nombres.get(rbd, ""), "grupo": g, "grado": gr, "cupos_declarados": x["cupos"],
            "cursos_declarados": x["n_cursos"], "letras_repitencia": "".join(sorted(letras.get((rbd, g, gr), []))),
            "cupos_por_curso": round(x["cupos"] / x["n_cursos"], 1) if x["n_cursos"] else "",
            "preinscritos": x["preinscr"], "jornadas": "/".join(sorted(x["jornadas"])), "especialidades": " | ".join(sorted(x["espec"])),
        })
    escribir("01_declarado_por_grado.csv", declarado_rows, list(declarado_rows[0].keys()) if declarado_rows else [])
    print(f"Declarado: {len(dec)} combinaciones colegio-grado, {sum(x['cupos'] for x in dec.values())} cupos totales")
    if a.solo_parser:
        return

    from dotenv import load_dotenv
    load_dotenv(os.path.join(AQUI, "..", ".env"))
    import psycopg2
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    con.set_session(readonly=True)
    cur = con.cursor()
    cur.execute("SELECT id_establecimiento, rbd, nombre FROM matriculas.establecimiento")
    est = {str(r[1]): (r[0], r[2]) for r in cur.fetchall()}
    id2rbd = {v[0]: k for k, v in est.items()}

    cur.execute(
        "SELECT id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, capacidad_autorizada, cupos_ofrecidos "
        "FROM matriculas.oferta_educativa WHERE anio=%s", (a.anio,))
    sis = defaultdict(lambda: {"cursos": set(), "capacidad": 0, "cupos": 0, "sin_cap": 0})
    for ide, ct, cg, letra, cap, cup in cur.fetchall():
        rbd = id2rbd.get(ide)
        s = sis[(rbd, grupo_sistema(ct), cg)]
        s["cursos"].add(letra)
        if cap is None:
            s["sin_cap"] += 1
        s["capacidad"] += cap or 0
        s["cupos"] += cup or 0
    cur.execute(
        "SELECT id_establecimiento, cod_tipo_ensenanza, cod_grado, count(*) FROM matriculas.matricula "
        "WHERE anio_escolar=%s AND estado <> 'Anulada' GROUP BY 1,2,3", (a.anio,))
    mat = defaultdict(int)
    for ide, ct, cg, n in cur.fetchall():
        mat[(id2rbd.get(ide), grupo_sistema(ct), cg)] += n

    claves = set(dec) | set(sis)
    cruce = []
    alertas = []
    for (rbd, g, gr) in sorted(claves, key=lambda k: (str(k[0]), k[1], k[2] or 0)):
        if g == "otro" and (rbd, g, gr) not in dec:
            continue
        x = dec.get((rbd, g, gr))
        s = sis.get((rbd, g, gr))
        nm = mat.get((rbd, g, gr), 0)
        fila = {
            "rbd": rbd, "colegio": nombres.get(rbd) or est.get(rbd, ("", ""))[1], "grupo": g, "grado": gr,
            "cupos_declarados": x["cupos"] if x else "", "cursos_declarados": x["n_cursos"] if x else "",
            "letras_repitencia": "".join(sorted(letras.get((rbd, g, gr), []))),
            "cursos_sistema": len(s["cursos"]) if s else "", "letras_sistema": "".join(sorted(c for c in s["cursos"] if c)) if s else "",
            "capacidad_sistema": s["capacidad"] if s else "", "cupos_ofrecidos_sistema": s["cupos"] if s else "",
            "cursos_sin_capacidad": s["sin_cap"] if s else "", "matriculas_2027": nm,
            "capacidad_propuesta_por_curso": round(x["cupos"] / x["n_cursos"]) if x and x["n_cursos"] else "",
        }
        cruce.append(fila)

        def alerta(codigo, detalle):
            alertas.append({"rbd": rbd, "colegio": fila["colegio"], "grupo": g, "grado": gr, "alerta": codigo, "detalle": detalle})

        if x is None and s is not None and g != "otro":
            alerta("GRADO_NO_DECLARADO", f"El sistema tiene {len(s['cursos'])} curso(s) y {nm} matriculas, el Mineduc no declaro cupos")
            continue
        if x is not None and s is None:
            alerta("GRADO_SIN_ESTRUCTURA", f"Mineduc declara {x['n_cursos']} curso(s) y {x['cupos']} cupos; el sistema no tiene curso en la estructura ({nm} matriculas)")
            continue
        if x is None:
            continue
        if len(s["cursos"]) > x["n_cursos"]:
            alerta("CURSOS_DE_MAS", f"Sistema {len(s['cursos'])} curso(s) vs declarados {x['n_cursos']}")
        elif len(s["cursos"]) < x["n_cursos"]:
            alerta("CURSOS_DE_MENOS", f"Sistema {len(s['cursos'])} curso(s) vs declarados {x['n_cursos']}")
        if s["capacidad"] and s["capacidad"] > x["cupos"]:
            alerta("CAPACIDAD_SOBRE_DECLARADO", f"Capacidad sistema {s['capacidad']} > cupos declarados {x['cupos']}")
        if s["sin_cap"]:
            alerta("CAPACIDAD_SIN_REGISTRAR", f"{s['sin_cap']} curso(s) sin capacidad en el sistema")
        if nm > x["cupos"]:
            alerta("MATRICULA_SOBRE_DECLARADO", f"{nm} matriculas 2027 > {x['cupos']} cupos declarados")
        let = letras.get((rbd, g, gr), set())
        if let and len(let) != x["n_cursos"]:
            alerta("DECLARACION_INCONSISTENTE", f"El PDF declara {x['n_cursos']} curso(s) pero lista letras {''.join(sorted(let))} en repitencia")

    # Colegios del sistema sin PDF
    cur.execute("SELECT DISTINCT id_establecimiento FROM matriculas.oferta_educativa WHERE anio=%s", (a.anio,))
    sin_pdf = [id2rbd.get(r[0]) for r in cur.fetchall() if id2rbd.get(r[0]) not in nombres]
    for rbd in sorted(r for r in sin_pdf if r):
        alertas.append({"rbd": rbd, "colegio": est[rbd][1], "grupo": "", "grado": "", "alerta": "SIN_DECLARACION", "detalle": "Colegio con estructura 2027 sin PDF de declaracion"})
    cur.execute("SELECT rbd, nombre FROM matriculas.establecimiento")
    for rbd, nom in cur.fetchall():
        if str(rbd) not in nombres and str(rbd) not in {a_["rbd"] for a_ in alertas if a_["alerta"] == "SIN_DECLARACION"}:
            alertas.append({"rbd": rbd, "colegio": nom, "grupo": "", "grado": "", "alerta": "SIN_DECLARACION", "detalle": "No hay PDF de declaracion en la carpeta"})

    cols = list(cruce[0].keys())
    escribir("02_cruce_declarado_vs_sistema.csv", cruce, cols)
    escribir("03_alertas.csv", alertas, ["rbd", "colegio", "grupo", "grado", "alerta", "detalle"])
    resumen = defaultdict(int)
    for al in alertas:
        resumen[al["alerta"]] += 1
    print("Alertas por tipo:")
    for k, v in sorted(resumen.items(), key=lambda t: -t[1]):
        print(f"  {k}: {v}")
    print("Colegios con PDF:", len(nombres), "| con alguna alerta:", len({al['rbd'] for al in alertas}))


if __name__ == "__main__":
    main()
