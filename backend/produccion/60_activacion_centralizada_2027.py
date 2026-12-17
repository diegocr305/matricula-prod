"""Activacion centralizada del proceso de matricula 2027 (decision del dueño, dic 2026).

Para cada colegio con estructura 2027 (filas en oferta_educativa):
  1. Regimen del calendario = semestral (si tenia otro, se reemplaza y se avisa).
  2. Capacidad/cupos = declaracion oficial de cupos del Mineduc (PDF SAE 2026-2027) cuando el numero de cursos del grado
     coincide y no es TP (las especialidades TP se reparten a mano). Si se reemplaza un valor distinto, se avisa.
  3. Paso SAE: 'cargada' si hay lista vigente, si no 'no_aplica' (motivo fijo). No pisa un paso ya cumplido.
  4. Estructura confirmada y proceso 'activo' a nombre de TI, con eventos en proceso_anual_evento.
Avisos al Director/a (rol Colegio): campana para todos los colegios con declaracion ("Valide sus cupos") y, si se piso algo
(capacidad o regimen), campana con el detalle + correo HTML (solo si hay SMTP: correr en el servidor con --correos).
DRY-RUN por defecto (escribe el plan en salida/); --apply escribe en una transaccion por colegio y deja respaldo JSON.
"""
import argparse
import csv
import glob
import importlib.util
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from html import escape

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
spec = importlib.util.spec_from_file_location("c44", os.path.join(AQUI, "44_cruce_declaracion_cupos.py"))
c44 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c44)

ANIO = 2027
TI_CORREO = "diego.cabrera@slepvalparaiso.cl"
MOTIVO = "Activación centralizada SLEP: cupos según la declaración oficial del Mineduc (SAE 2026-2027) y régimen semestral."
MOTIVO_SAE = "El establecimiento no participa del Sistema de Admisión Escolar 2027 (sin lista de resultados)."
ENLACE = f"/proceso-anual?paso=cursos&anio={ANIO}"
SALIDA = os.path.join(AQUI, "..", "..", "csv pruebas", "declaracion_cupos_2027", "salida")


def repartir(cupos, letras):
    base, resto = divmod(cupos, len(letras))
    return {l: base + (1 if i < resto else 0) for i, l in enumerate(sorted(letras))}


def declaracion():
    docs, vistos = [], set()
    for ruta in sorted(glob.glob(os.path.join(c44.CARPETA, "*.pdf"))):
        d = c44.parsear_pdf(ruta)
        if d["rbd"] and d["rbd"] not in vistos:
            vistos.add(d["rbd"])
            docs.append(d)
    dec = defaultdict(lambda: {"cupos": 0, "n": 0})
    for d in docs:
        for f in d["filas"]:
            if f["sede"] == "principal":
                x = dec[(d["rbd"], f["grupo"], f["grado"])]
                x["cupos"] += f["cupos"]
                x["n"] += f["n_cursos"]
    return vistos, dec


def etiqueta(grupo, grado):
    g = int(grado)
    return {"parvularia": "Pre-kínder" if g == 4 else "Kínder", "basica": f"{g}° básico", "media_hc": f"{g}° medio HC"}.get(grupo, f"{g}°")


def correo_director(nombre, cambios, regimen_previo):
    filas = "".join(f'<tr><td style="padding:6px 8px;border-bottom:1px solid #e5e7eb;">{escape(c["curso"])}</td>'
                    f'<td style="padding:6px 8px;border-bottom:1px solid #e5e7eb;">{c["antes"] if c["antes"] is not None else "sin dato"}</td>'
                    f'<td style="padding:6px 8px;border-bottom:1px solid #e5e7eb;"><strong>{c["despues"]}</strong></td></tr>' for c in cambios)
    html = ""
    if cambios:
        html += ('<h2 style="margin:18px 0 8px 0;font-size:16px;color:#25306B;">Capacidad actualizada</h2>'
                 '<table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="border-collapse:collapse;font-size:13px;">'
                 '<tr><th style="text-align:left;padding:6px 8px;background:#25306B;color:#fff;">Curso</th>'
                 '<th style="text-align:left;padding:6px 8px;background:#25306B;color:#fff;">Antes</th>'
                 '<th style="text-align:left;padding:6px 8px;background:#25306B;color:#fff;">Ahora (Mineduc)</th></tr>' + filas + '</table>')
    if regimen_previo:
        html += (f'<p style="font-size:14px;color:#1f2937;">Régimen del calendario: <strong>{escape(regimen_previo)}</strong> → '
                 '<strong>semestral</strong>.</p>')
    return html


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--correos", action="store_true", help="enviar correos (requiere SMTP; correr en el servidor)")
    ap.add_argument("--rbd", default="")
    a = ap.parse_args()
    filtro = {x.strip() for x in a.rbd.split(",") if x.strip()}
    con_pdf, dec = declaracion()

    from dotenv import load_dotenv
    load_dotenv(os.path.join(AQUI, "..", ".env"))
    import psycopg2
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = con.cursor()
    cur.execute("SELECT id_usuario FROM matriculas.usuario WHERE lower(email_institucional)=%s", (TI_CORREO,))
    id_ti = cur.fetchone()[0]
    cur.execute("SELECT DISTINCT o.id_establecimiento, e.rbd, e.nombre FROM matriculas.oferta_educativa o "
                "JOIN matriculas.establecimiento e USING(id_establecimiento) WHERE o.anio=%s ORDER BY e.rbd", (ANIO,))
    colegios = [(i, str(r), n) for i, r, n in cur.fetchall() if not filtro or str(r) in filtro]
    con.rollback()

    plan, respaldo = [], []
    for ide, rbd, nombre in colegios:
        cur.execute("SELECT regimen FROM matriculas.colegio_regimen WHERE id_establecimiento=%s AND anio=%s FOR UPDATE", (ide, ANIO))
        r = cur.fetchone()
        regimen_previo = r[0] if r and r[0] != "semestral" else None
        falta_regimen = r is None
        cur.execute("SELECT estado, estructura_confirmada_en, sae_estado, sae_motivo_no_aplica FROM matriculas.proceso_anual "
                    "WHERE id_establecimiento=%s AND anio=%s FOR UPDATE", (ide, ANIO))
        pa = cur.fetchone()
        cur.execute("SELECT count(*) FROM matriculas.sae_carga WHERE id_establecimiento=%s AND anio=%s AND estado='vigente'", (ide, ANIO))
        con_lista = cur.fetchone()[0] > 0
        cur.execute("SELECT id, cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta, capacidad_autorizada, cupos_ofrecidos FROM matriculas.oferta_educativa "
                    "WHERE id_establecimiento=%s AND anio=%s FOR UPDATE", (ide, ANIO))
        grupos = defaultdict(list)
        for f in cur.fetchall():
            grupos[(c44.grupo_sistema(f[1]), f[2])].append(f)
        cambios = []
        if rbd in con_pdf:
            for (g, gr), filas in grupos.items():
                x = dec.get((rbd, g, gr))
                if not x or g in ("media_tp", "otro") or len(filas) != x["n"] or len({f[3] for f in filas}) != len(filas):
                    continue
                prop = repartir(x["cupos"], [f[3] for f in filas])
                for f in filas:
                    if f[5] != prop[f[3]] or f[6] != prop[f[3]]:
                        cambios.append({"id": f[0], "curso": f[4] or f"{etiqueta(g, gr)} {f[3]}", "antes": f[5], "cupos_antes": f[6],
                                        "despues": prop[f[3]], "pisa": f[5] is not None and f[5] != prop[f[3]]})
        estado = pa[0] if pa else "no_iniciado"
        activar = estado not in ("activo", "cerrado")
        sae_nuevo = None
        if not pa or (pa[2] or "pendiente") == "pendiente":
            sae_nuevo = "cargada" if con_lista else "no_aplica"
        item = {"rbd": rbd, "colegio": nombre, "id": ide, "regimen_previo": regimen_previo, "falta_regimen": falta_regimen,
                "estado": estado, "activar": activar, "sae_nuevo": sae_nuevo, "con_pdf": rbd in con_pdf,
                "cambios": len(cambios), "pisados": sum(1 for c in cambios if c["pisa"])}
        plan.append(item)
        if not a.apply:
            con.rollback()
            continue
        respaldo.append({"rbd": rbd, "regimen": r[0] if r else None, "proceso": pa, "oferta": [(c["id"], c["antes"], c["cupos_antes"]) for c in cambios]})
        try:
            if falta_regimen:
                cur.execute("INSERT INTO matriculas.colegio_regimen (id_establecimiento, anio, regimen, con_jec, epja, receso_invierno_trimestral, actualizado_por, actualizado_en) "
                            "VALUES (%s,%s,'semestral',false,false,false,%s,now())", (ide, ANIO, id_ti))
            elif regimen_previo:
                cur.execute("UPDATE matriculas.colegio_regimen SET regimen='semestral', receso_invierno_trimestral=false, actualizado_por=%s, actualizado_en=now() "
                            "WHERE id_establecimiento=%s AND anio=%s", (id_ti, ide, ANIO))
            for c in cambios:
                cur.execute("UPDATE matriculas.oferta_educativa SET capacidad_autorizada=%s, cupos_ofrecidos=%s, actualizado_por=%s, actualizado_en=now() WHERE id=%s",
                            (c["despues"], c["despues"], id_ti, c["id"]))
            if not pa:
                cur.execute("INSERT INTO matriculas.proceso_anual (id_establecimiento, anio, estado) VALUES (%s,%s,'no_iniciado')", (ide, ANIO))
            if sae_nuevo:
                cur.execute("UPDATE matriculas.proceso_anual SET sae_estado=%s, sae_motivo_no_aplica=%s, actualizado_en=now() WHERE id_establecimiento=%s AND anio=%s",
                            (sae_nuevo, None if sae_nuevo == "cargada" else MOTIVO_SAE, ide, ANIO))
            if activar:
                cur.execute("UPDATE matriculas.proceso_anual SET estado='activo', estructura_confirmada_en=COALESCE(estructura_confirmada_en, now()), "
                            "estructura_confirmada_por=COALESCE(estructura_confirmada_por, %s), activado_en=now(), activado_por=%s, actualizado_en=now() "
                            "WHERE id_establecimiento=%s AND anio=%s", (id_ti, id_ti, ide, ANIO))
            detalle = json.dumps({"motivo": MOTIVO, "capacidades_actualizadas": len(cambios), "regimen_previo": regimen_previo}, ensure_ascii=False)
            for tipo in (["estructura_confirmada", "activado"] if activar else []) + (["estructura_modificada"] if cambios and not activar else []):
                cur.execute("INSERT INTO matriculas.proceso_anual_evento (id_establecimiento, anio, tipo, id_usuario, detalle) VALUES (%s,%s,%s,%s,%s::jsonb)",
                            (ide, ANIO, tipo, id_ti, detalle))
            # Avisos al Director/a (rol Colegio del colegio, por acceso_establecimiento o usuario).
            cur.execute("SELECT DISTINCT u.id_usuario, u.email_institucional FROM matriculas.usuario u LEFT JOIN matriculas.acceso_establecimiento a "
                        "ON lower(a.correo)=lower(u.email_institucional) AND a.id_establecimiento=%s AND a.activo "
                        "WHERE u.activo AND lower(COALESCE(a.rol, CASE WHEN u.id_establecimiento=%s THEN u.rol END)) IN ('colegio','director') ", (ide, ide))
            directores = cur.fetchall()
            item["directores"] = len(directores)
            pisados = [c for c in cambios if c["pisa"]]
            for id_u, _correo in directores:
                if item["con_pdf"]:
                    cur.execute("INSERT INTO matriculas.aviso_usuario (id_usuario, tipo, titulo, mensaje, enlace) VALUES (%s,'cupos_mineduc',%s,%s,%s)",
                                (id_u, "Valide sus cupos 2027",
                                 "Los cupos 2027 de su establecimiento se cargaron según la declaración oficial del Mineduc (SAE). "
                                 "Revíselos en Proceso de matrícula > Cursos y cupos.", ENLACE))
                if pisados or regimen_previo:
                    txt = "; ".join(f"{c['curso']}: {c['antes']} -> {c['despues']}" for c in pisados)
                    msg = ("Se actualizaron datos según la declaración del Mineduc. " + (f"Capacidad: {txt}. " if txt else "")
                           + (f"Régimen: {regimen_previo} -> semestral." if regimen_previo else ""))
                    cur.execute("INSERT INTO matriculas.aviso_usuario (id_usuario, tipo, titulo, mensaje, enlace) VALUES (%s,'cupos_mineduc_cambio',%s,%s,%s)",
                                (id_u, "Cupos 2027 actualizados según Mineduc", msg[:1900], ENLACE))
            con.commit()
            item["correo_html"] = correo_director(nombre, pisados, regimen_previo) if (pisados or regimen_previo) else ""
            item["correos_directores"] = [c for _, c in directores if c]
        except Exception as ex:
            con.rollback()
            item["error"] = str(ex)[:200]
            print("ERROR", rbd, ex)

    os.makedirs(SALIDA, exist_ok=True)
    with open(os.path.join(SALIDA, "07_plan_activacion_2027.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        cols = ["rbd", "colegio", "estado", "activar", "sae_nuevo", "falta_regimen", "regimen_previo", "con_pdf", "cambios", "pisados", "directores", "error"]
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(plan)
    print(f"Colegios con estructura: {len(plan)} | a activar: {sum(p['activar'] for p in plan)} | régimen nuevo: "
          f"{sum(p['falta_regimen'] for p in plan)} | régimen reemplazado: {sum(1 for p in plan if p['regimen_previo'])}")
    print(f"Capacidades a actualizar: {sum(p['cambios'] for p in plan)} (pisan un valor distinto: {sum(p['pisados'] for p in plan)}) "
          f"en {sum(1 for p in plan if p['cambios'])} colegios")
    print("Plan: salida/07_plan_activacion_2027.csv")
    if not a.apply:
        print("DRY-RUN: no se escribio nada. Use --apply.")
        return
    json.dump(respaldo, open(os.path.join(AQUI, f"respaldo_activacion_2027_{datetime.now():%Y%m%d_%H%M%S}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, default=str)
    pendientes = [p for p in plan if p.get("correo_html") and p.get("correos_directores")]
    json.dump([{k: p[k] for k in ("rbd", "colegio", "correo_html", "correos_directores")} for p in pendientes],
              open(os.path.join(SALIDA, "08_correos_activacion_pendientes.json"), "w", encoding="utf-8"), ensure_ascii=False)
    if not a.correos:
        print(f"Correos NO enviados ({len(pendientes)} colegios). Quedan en salida/08_correos_activacion_pendientes.json; "
              "enviarlos desde el servidor con 61_enviar_correos_activacion.py")
        return


if __name__ == "__main__":
    main()
