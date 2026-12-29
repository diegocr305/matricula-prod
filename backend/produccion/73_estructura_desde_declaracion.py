"""Crea la estructura 2027 (curso + oferta_educativa) de colegios SIN estructura usando la declaracion oficial de cupos del Mineduc y
las matriculas 2027 existentes. Por (tipo, grado): letras = las de las matriculas vigentes 2027 + las letras de la declaracion
hasta completar el N de cursos declarados; capacidad por curso = cupos declarados / N (redondeado). Si hay mas letras con matriculas
que cursos declarados se incluyen todas (ningun alumno queda sin curso) y se informa. Idempotente. Solo basica, parvularia y media HC.
Uso: python 73_estructura_desde_declaracion.py --rbd 1548,1526 [--apply]  (DRY-RUN por defecto)."""
import argparse
import importlib.util
import os
import sys
from collections import defaultdict

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
spec = importlib.util.spec_from_file_location("c44", os.path.join(AQUI, "44_cruce_declaracion_cupos.py"))
c44 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c44)
import glob

TIPO_POR_GRUPO = {"parvularia": 10, "basica": 110, "media_hc": 310}
ANIO = 2027


def etiqueta(grupo, grado, letra):
    if grupo == "parvularia":
        return ("1er nivel de Transición (Pre-kinder) " if grado == 4 else "2° nivel de Transición (Kinder) ") + letra
    return f"{grado}° {'Básico' if grupo == 'basica' else 'Medio'} {letra}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rbd", required=True)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    rbds = [x.strip() for x in a.rbd.split(",") if x.strip()]
    docs = {}
    for ruta in sorted(glob.glob(os.path.join(c44.CARPETA, "*.pdf"))):
        d = c44.parsear_pdf(ruta)
        docs.setdefault(d["rbd"], d)
    from dotenv import load_dotenv
    load_dotenv(os.path.join(AQUI, "..", ".env"))
    import psycopg2
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = con.cursor()
    cur.execute("SELECT id_usuario FROM matriculas.usuario WHERE lower(email_institucional)='diego.cabrera@slepvalparaiso.cl'")
    ti = cur.fetchone()[0]
    for rbd in rbds:
        d = docs.get(rbd)
        if not d:
            print(rbd, "sin PDF de declaracion"); continue
        cur.execute("SELECT id_establecimiento FROM matriculas.establecimiento WHERE rbd=%s", (rbd,))
        ide = cur.fetchone()[0]
        dec = defaultdict(lambda: {"cupos": 0, "n": 0})
        for f in d["filas"]:
            if f["sede"] == "principal" and f["grupo"] in TIPO_POR_GRUPO:
                x = dec[(f["grupo"], f["grado"])]; x["cupos"] += f["cupos"]; x["n"] += f["n_cursos"]
        letras_dec = defaultdict(set)
        for r in d["letras"]:
            letras_dec[(r["grupo"], r["grado"])].add(r["letra"])
        cur.execute("SELECT cod_tipo_ensenanza, cod_grado, upper(coalesce(letra_curso,'')), count(*) FROM matriculas.matricula WHERE id_establecimiento=%s "
                    "AND anio_escolar=%s AND estado<>'Anulada' AND coalesce(estado_renovacion,'') NOT IN ('No renueva','Egresado') GROUP BY 1,2,3", (ide, ANIO))
        mat = defaultdict(dict)
        for tipo, grado, letra, n in cur.fetchall():
            mat[(tipo, grado)][letra] = n
        print(f"\n== {rbd} {d['nombre']}")
        total = 0
        for (grupo, grado), x in sorted(dec.items(), key=lambda kv: (kv[0][0] != "parvularia", kv[0][1])):
            tipo = TIPO_POR_GRUPO[grupo]
            con_mat = sorted(l for l in mat.get((tipo, grado), {}) if l)
            letras = list(con_mat)
            for l in sorted(letras_dec.get((grupo, grado), [])):
                if len(letras) >= x["n"]:
                    break
                if l not in letras:
                    letras.append(l)
            letras = sorted(letras) or ["A"]
            cap = round(x["cupos"] / x["n"]) if x["n"] else None
            aviso = f"  (OJO: {len(con_mat)} letras con matriculas > {x['n']} cursos declarados)" if len(con_mat) > x["n"] else ""
            print(f"  {etiqueta(grupo, grado, '')[:-1].strip():28} letras {letras} cap {cap} (declarado {x['cupos']}/{x['n']}) matriculados {dict(mat.get((tipo, grado), {}))}{aviso}")
            for l in letras:
                total += 1
                if not a.apply:
                    continue
                cur.execute("SELECT 1 FROM matriculas.oferta_educativa WHERE id_establecimiento=%s AND anio=%s AND cod_tipo_ensenanza=%s AND cod_grado=%s AND letra=%s",
                            (ide, ANIO, tipo, grado, l))
                if not cur.fetchone():
                    cur.execute("INSERT INTO matriculas.oferta_educativa (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta, "
                                "capacidad_autorizada, cupos_ofrecidos, actualizado_por, actualizado_en) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,now())",
                                (ide, ANIO, tipo, grado, l, etiqueta(grupo, grado, l), cap, cap, ti))
                cur.execute("SELECT 1 FROM matriculas.curso WHERE anio=%s AND id_establecimiento=%s AND cod_tipo_ensenanza=%s AND cod_grado=%s AND letra=%s",
                            (ANIO, ide, tipo, grado, l))
                if not cur.fetchone():
                    et = etiqueta(grupo, grado, l)
                    cur.execute("INSERT INTO matriculas.curso (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, curso_clave, curso_etiqueta, curso_textos) "
                                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", (ANIO, ide, tipo, grado, l, et.lower().replace("°", ""), et, [et]))
        # Matriculas en grados que el Mineduc no declara
        fuera = [(k, v) for k, v in mat.items() if (k[0] == 10 and ("parvularia", k[1]) not in dec) or (k[0] == 110 and ("basica", k[1]) not in dec)]
        if fuera:
            print("  Matriculas en grados sin declaracion (no se crean):", fuera)
        print(f"  Cursos: {total}")
    if a.apply:
        con.commit(); print("\nAplicado.")
    else:
        con.rollback(); print("\nDRY-RUN.")


if __name__ == "__main__":
    main()
