"""Correos de aviso por la declaracion oficial de cupos del Mineduc (SAE 2026-2027).

Un correo al Director/a de cada colegio con diferencias (capacidad, cursos, grados) y un resumen a UATP.
Requiere haber corrido antes 44_cruce_declaracion_cupos.py y 45_completar_capacidad_declarada.py (genera los CSV).
DRY-RUN por defecto: escribe vistas previas HTML en salida/correos/ y NO envia nada.
  --apply            envia de verdad (por correo_limitador).
  --solo-a CORREO    envia TODO a ese correo de prueba (sirve para revisar antes del envio real).
  --rbd 1520,1528    limita a esos colegios.
"""
import argparse
import csv
import os
import sys
from collections import defaultdict
from html import escape

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
SALIDA = os.path.join(AQUI, "..", "..", "csv pruebas", "declaracion_cupos_2027", "salida")

ETIQ_ALERTA = {
    "CURSOS_DE_MAS": "Tiene más cursos que los declarados",
    "CURSOS_DE_MENOS": "Tiene menos cursos que los declarados",
    "GRADO_NO_DECLARADO": "Grado con curso en el sistema, sin cupos declarados",
    "GRADO_SIN_ESTRUCTURA": "Cursos declarados que no están en la estructura del sistema",
    "MATRICULA_SOBRE_DECLARADO": "Matrículas 2027 sobre los cupos declarados",
}
ORDEN_ALERTA = list(ETIQ_ALERTA)


def etiqueta_grado(grupo, grado):
    g = int(grado)
    if grupo == "parvularia":
        return "Pre-kínder" if g == 4 else "Kínder"
    if grupo == "basica":
        return f"{g}° básico"
    if grupo == "media_hc":
        return f"{g}° medio (HC)"
    if grupo == "media_tp":
        return f"{g}° medio (TP)"
    return f"{g}°"


def leer(nombre):
    ruta = os.path.join(SALIDA, nombre)
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def tabla(cabeceras, filas):
    th = "".join(f'<th style="text-align:left;padding:6px 8px;background:#25306B;color:#fff;font-size:13px;">{escape(h)}</th>' for h in cabeceras)
    trs = []
    for i, f in enumerate(filas):
        bg = "#f9fafb" if i % 2 else "#ffffff"
        tds = "".join(f'<td style="padding:6px 8px;border-bottom:1px solid #e5e7eb;font-size:13px;">{escape(str(c))}</td>' for c in f)
        trs.append(f'<tr style="background:{bg};">{tds}</tr>')
    return ('<table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="border-collapse:collapse;margin:0 0 18px 0;">'
            f"<tr>{th}</tr>{''.join(trs)}</table>")


def subtitulo(txt):
    return f'<h2 style="margin:18px 0 8px 0;font-size:16px;color:#25306B;">{escape(txt)}</h2>'


def correo_colegio(rbd, nombre, alertas, difs):
    html = []
    if difs:
        por_grado = {}
        for d in difs:
            por_grado.setdefault((d["grupo"], d["grado"]), d)
        filas = [(etiqueta_grado(g, gr), d["total_sistema"], d["total_declarado"]) for (g, gr), d in por_grado.items()]
        html.append(subtitulo("Capacidad registrada distinta de los cupos declarados"))
        html.append(tabla(["Nivel", "Capacidad en el sistema", "Cupos declarados al Mineduc"], filas))
    for cod in ORDEN_ALERTA:
        fs = [a for a in alertas if a["alerta"] == cod]
        if fs:
            html.append(subtitulo(ETIQ_ALERTA[cod]))
            html.append(tabla(["Nivel", "Detalle"], [(etiqueta_grado(a["grupo"], a["grado"]), a["detalle"]) for a in fs]))
    return "".join(html)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--solo-a", default="")
    ap.add_argument("--rbd", default="")
    a = ap.parse_args()
    filtro = {x.strip() for x in a.rbd.split(",") if x.strip()}

    from dotenv import load_dotenv
    load_dotenv(os.path.join(AQUI, "..", ".env"))
    import psycopg2
    from config import FRONTEND_URL
    from services import correo_limitador
    from services.email_html import construir_correo, Bloque, _a_texto

    alertas = defaultdict(list)
    for r in leer("03_alertas.csv"):
        if r["alerta"] in ETIQ_ALERTA:
            alertas[r["rbd"]].append(r)
    difs = defaultdict(list)
    for r in leer("05_capacidad_distinta_a_decidir.csv"):
        difs[r["rbd"]].append(r)
    rbds = sorted(set(alertas) | set(difs))
    if filtro:
        rbds = [r for r in rbds if r in filtro]

    con = psycopg2.connect(os.environ["DATABASE_URL"])
    con.set_session(readonly=True)
    cur = con.cursor()
    cur.execute(
        "SELECT e.rbd, e.nombre, se.correo_director FROM matriculas.establecimiento e "
        "LEFT JOIN public.slep_establecimientos se ON se.id = e.slep_establecimiento_id")
    info = {str(r[0]): (r[1], r[2]) for r in cur.fetchall()}
    cur.execute("SELECT email_institucional FROM matriculas.usuario WHERE lower(rol)='uatp' AND activo")
    uatp = [r[0] for r in cur.fetchall() if r[0]]

    carpeta = os.path.join(SALIDA, "correos")
    os.makedirs(carpeta, exist_ok=True)
    url = f"{FRONTEND_URL}/proceso-anual?paso=cursos"
    intro = [
        "Según la Declaración de Cupos del Ministerio de Educación (comprobante final del Sistema de Admisión Escolar, "
        "período 2026-2027), encontramos diferencias entre lo que su establecimiento declaró y lo que está registrado en el RGM.",
        "Le pedimos revisar la estructura de cursos y los cupos 2027 y corregir en el sistema lo que corresponda. "
        "Ingrese a Proceso de matrícula 2027, paso «Cursos y cupos», o a Oferta educativa.",
    ]
    cierre = ["Si algún dato del Ministerio no corresponde a la realidad del establecimiento, indíquelo a UATP para coordinar la corrección con la SEREMI."]

    enviados = 0
    sin_destino = []
    resumen_uatp = []
    for rbd in rbds:
        nombre, dir_correo = info.get(rbd, (rbd, None))
        cuerpo = correo_colegio(rbd, nombre, alertas.get(rbd, []), difs.get(rbd, []))
        n_items = len(alertas.get(rbd, [])) + len({(d["grupo"], d["grado"]) for d in difs.get(rbd, [])})
        resumen_uatp.append((rbd, nombre, n_items, dir_correo or "SIN CORREO"))
        destino = a.solo_a or dir_correo
        msg = construir_correo(
            asunto=f"Revisión de cursos y cupos 2027 - {nombre} (RBD {rbd})", destinatarios=destino or "sin-destino@invalid",
            titulo="Revisión de cursos y cupos 2027", parrafos=[f"{nombre} · RBD {rbd}"] + intro,
            boton=("Revisar cursos y cupos", url), bloques=[Bloque(_h := (cuerpo + "".join(f'<p style="font-size:14px;color:#374151;">{escape(c)}</p>' for c in cierre)), _a_texto(_h))])
        html = msg.get_body(("html",)).get_content()
        with open(os.path.join(carpeta, f"colegio_{rbd}.html"), "w", encoding="utf-8") as fh:
            fh.write(html)
        if not destino:
            sin_destino.append(rbd)
            continue
        if a.apply:
            correo_limitador.enviar(msg, urgente=False)
            enviados += 1

    # Resumen UATP
    filas = [(r, n, c, d) for r, n, c, d in resumen_uatp]
    destino_u = [a.solo_a] if a.solo_a else uatp
    cuerpo_u = (subtitulo("Colegios con diferencias") +
                tabla(["RBD", "Establecimiento", "Diferencias", "Correo del Director/a"], filas))
    inconsist = [r for r in leer("03_alertas.csv") if r["alerta"] == "DECLARACION_INCONSISTENTE"]
    if inconsist:
        cuerpo_u += subtitulo("Declaraciones del Ministerio con inconsistencias internas") + tabla(
            ["RBD", "Nivel", "Detalle"], [(r["rbd"], etiqueta_grado(r["grupo"], r["grado"]), r["detalle"]) for r in inconsist])
    msg_u = construir_correo(
        asunto="Resumen: diferencias con la declaración de cupos del Mineduc (SAE 2026-2027)", destinatarios=destino_u or "sin-destino@invalid",
        titulo="Declaración de cupos del Mineduc: resumen para UATP",
        parrafos=["Cruce de la declaración oficial de cupos (comprobante final SAE 2026-2027) contra la estructura y capacidad 2027 del RGM.",
                  "Se envió un aviso a cada Director/a con sus diferencias. El detalle completo está en los archivos del cruce (02_cruce, 03_alertas, 05_capacidad_distinta)."],
        boton=("Monitoreo del proceso de matrícula", f"{FRONTEND_URL}/proceso-anual/monitoreo"), bloques=[Bloque(_h := (cuerpo_u), _a_texto(_h))])
    with open(os.path.join(carpeta, "uatp_resumen.html"), "w", encoding="utf-8") as fh:
        fh.write(msg_u.get_body(("html",)).get_content())
    if a.apply and destino_u:
        correo_limitador.enviar(msg_u, urgente=False)
        enviados += 1

    print(f"Colegios con aviso: {len(rbds)} | sin correo de Director/a: {sin_destino}")
    print(f"UATP destinatarios: {destino_u}")
    print(f"Vistas previas en {os.path.normpath(carpeta)}")
    print(f"ENVIADOS: {enviados}" if a.apply else "DRY-RUN: no se envio nada.")


if __name__ == "__main__":
    main()
