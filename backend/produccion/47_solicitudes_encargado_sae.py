"""Deja listas, para aprobar en Usuarios y perfiles > Solicitudes, las solicitudes de acceso (Matriculador,
funcion Encargado/a SAE) de los encargados que informa la Declaracion de Cupos del Mineduc (PDF).

* Solo crea solicitudes 'pendiente' (UATP/TI las aprueba una a una; no se crea ningun acceso).
* Omite a quien ya tiene acceso al colegio, a correos que no son @slepvalparaiso.cl y a perfiles SLEP/otros que requieren revision.
* Solicitante registrado: el usuario TI indicado en --solicitante (por defecto diego.cabrera@slepvalparaiso.cl);
  la observacion deja claro el origen. DRY-RUN por defecto; --apply escribe en una transaccion.
"""
import argparse
import glob
import importlib.util
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
spec = importlib.util.spec_from_file_location("c44", os.path.join(AQUI, "44_cruce_declaracion_cupos.py"))
c44 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c44)

OBS = "Precargada desde la Declaración de Cupos del Mineduc (SAE 2026-2027): figura como Encargado/a SAE del establecimiento."


def leer_encargados(carpeta):
    import pdfplumber
    res = {}
    for ruta in sorted(glob.glob(os.path.join(carpeta, "*.pdf"))):
        with pdfplumber.open(ruta) as p:
            t = p.pages[0].extract_text(x_tolerance=1) or ""
        m_rbd = re.search(r"RBD\s+(\d+)", t)
        i = t.find("Encargado SAE")
        seg = t[i:i + 400] if i >= 0 else ""
        nom = re.search(r"NOMBRES\s+(.+)", seg)
        cor = re.search(r"Correo electr\S*\s+(\S+)", seg)
        if m_rbd and nom and cor and m_rbd.group(1) not in res:
            res[m_rbd.group(1)] = (" ".join(w.capitalize() for w in nom.group(1).split()), cor.group(1).strip().lower())
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--carpeta", default=c44.CARPETA)
    ap.add_argument("--solicitante", default="diego.cabrera@slepvalparaiso.cl")
    a = ap.parse_args()
    enc = leer_encargados(a.carpeta)
    print(f"Encargados leidos: {len(enc)}")

    from dotenv import load_dotenv
    load_dotenv(os.path.join(AQUI, "..", ".env"))
    import psycopg2
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = con.cursor()
    cur.execute("SELECT id_establecimiento, rbd, nombre FROM matriculas.establecimiento")
    est = {str(r[1]): (r[0], r[2]) for r in cur.fetchall()}
    cur.execute("SELECT lower(correo), id_establecimiento FROM matriculas.acceso_establecimiento")
    acc = {(c, i) for c, i in cur.fetchall()}
    cur.execute("SELECT lower(email_institucional), rol, id_establecimiento FROM matriculas.usuario")
    usu = {r[0]: r[1:] for r in cur.fetchall()}
    cur.execute("SELECT id_usuario FROM matriculas.usuario WHERE lower(email_institucional)=%s AND rol='admin_slep' AND activo", (a.solicitante.lower(),))
    fila = cur.fetchone()
    if not fila:
        sys.exit("Solicitante no encontrado o no es TI activo.")
    id_sol = fila[0]
    cur.execute("SELECT lower(correo), id_establecimiento FROM matriculas.acceso_solicitud WHERE estado='pendiente'")
    pend = {(c, i) for c, i in cur.fetchall()}

    crear, omit = [], []
    for rbd, (nombre, correo) in sorted(enc.items()):
        if rbd not in est:
            omit.append((rbd, correo, "RBD no esta en el RGM"))
            continue
        ide = est[rbd][0]
        if not correo.endswith("@slepvalparaiso.cl"):
            omit.append((rbd, correo, "correo no institucional"))
        elif (correo, ide) in acc:
            omit.append((rbd, correo, "ya tiene acceso al colegio"))
        elif (correo, ide) in pend:
            omit.append((rbd, correo, "ya hay solicitud pendiente"))
        elif correo in usu:
            omit.append((rbd, correo, f"ya es usuario del sistema (rol {usu[correo][0]}): revisar a mano"))
        else:
            crear.append((rbd, ide, nombre, correo))
    print(f"A crear: {len(crear)}")
    for r in crear:
        print("  crear", r[0], r[2], r[3])
    print(f"Omitidos: {len(omit)} (ya con acceso: {sum(1 for o in omit if 'ya tiene acceso' in o[2])})")
    for o in omit:
        if "ya tiene acceso" not in o[2]:
            print("  omitido", o)
    if not a.apply:
        print("DRY-RUN: no se escribio nada.")
        con.rollback()
        return
    from services import aviso_service
    from services.solicitud_acceso_service import _destinatarios_centrales
    try:
        for rbd, ide, nombre, correo in crear:
            cur.execute(
                "INSERT INTO matriculas.acceso_solicitud (id_establecimiento, id_solicitante, nombre, correo, funcion, "
                "rol_solicitado, cursos, observacion, estado) VALUES (%s,%s,%s,%s,'encargado_sae','Matriculador',%s::jsonb,%s,'pendiente')",
                (ide, id_sol, nombre, correo, json.dumps([]), OBS))
        if crear:
            msg = (f"Hay {len(crear)} solicitudes de acceso de Encargados/as SAE precargadas desde la Declaración de Cupos del Mineduc. "
                   "Revise la bandeja de solicitudes.")
            for dest in _destinatarios_centrales(cur):
                aviso_service.crear_aviso(cur, dest, "solicitud_acceso_nueva", "Nuevas solicitudes de acceso (Encargado/a SAE)", msg,
                                          enlace="/usuarios?pestana=solicitudes")
        con.commit()
        print(f"Aplicado: {len(crear)} solicitudes pendientes.")
    except Exception:
        con.rollback()
        raise


if __name__ == "__main__":
    main()
