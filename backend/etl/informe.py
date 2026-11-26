"""Escritura de resultados del ETL: informe legible, CSV por categoría y plan de acciones.

Todo se escribe en etl/salida/<anio>/<rbd>/ (ignorado por git: contiene RUT y nombres reales).
"""
import csv
import json
import time
from collections import Counter
from pathlib import Path

CATEGORIAS_A_REVISAR = (
    "ALTA_SOLO_SIGE", "ALTA_SOLO_PLANILLA", "CURSO_DISPUTA_SIGE_PLANILLA", "CURSO_SIGE_DISTINTO_RGM",
    "CURSO_PLANILLA_DISTINTO_RGM", "RETIRO_SOLO_SIGE", "RETIRO_SOLO_PLANILLA", "DUPLICADO_EN_SIGE",
    "POSIBLE_IPE_RUN", "ENSENANZA_DISTINTA_SIGE_RGM", "DV_INVALIDO",
)

DESCRIPCION = {
    "CUADRADO": "Alumnos que cuadran en todas las fuentes disponibles",
    "ALTA_CONFIRMADA": "En SIGE y planilla, no están en el RGM (se pueden crear)",
    "ALTA_SOLO_SIGE": "Solo en SIGE, no están en el RGM",
    "ALTA_SOLO_PLANILLA": "Solo en la planilla, no están en el RGM",
    "SOLO_EN_RGM": "En el RGM y en ninguna otra fuente (no se retira por ausencia)",
    "FALTA_EN_SIGE_CON_PLANILLA": "En RGM y planilla, pero no en SIGE",
    "FALTA_EN_PLANILLA_CON_SIGE": "En RGM y SIGE, pero no en la planilla",
    "RETIRO_CONFIRMADO": "Retirados en SIGE y planilla, vigentes en el RGM (se aplican)",
    "RETIRO_SOLO_SIGE": "Retirados solo en SIGE (esperar confirmación del colegio)",
    "RETIRO_SOLO_PLANILLA": "Retirados solo en la planilla",
    "CURSO_CONSENSO_DISTINTO_RGM": "SIGE y planilla coinciden en el curso y el RGM difiere (se corrige)",
    "CURSO_DISPUTA_SIGE_PLANILLA": "SIGE y planilla difieren en el curso (decide el colegio)",
    "CURSO_SIGE_DISTINTO_RGM": "Curso de SIGE distinto al RGM (sin planilla que confirme)",
    "CURSO_PLANILLA_DISTINTO_RGM": "Curso de la planilla distinto al RGM (sin SIGE que confirme)",
    "ENSENANZA_DISTINTA_SIGE_RGM": "Código de enseñanza distinto entre SIGE y RGM",
    "DUPLICADO_EN_SIGE": "RUN con más de una fila en SIGE (cambio de sección o modalidad)",
    "POSIBLE_IPE_RUN": "Posible mismo alumno con IPE en una fuente y RUN en otra",
    "DV_INVALIDO": "Dígito verificador que no corresponde al RUN",
}


def semaforo(categorias, n_rgm):
    """Verde/amarillo/rojo según la fracción de casos que requieren decisión humana."""
    if not n_rgm:
        return "SIN_RGM", 0.0
    revisar = sum(len(categorias.get(c, [])) for c in CATEGORIAS_A_REVISAR if c != "DV_INVALIDO")
    frac = revisar / max(n_rgm, 1)
    return ("VERDE" if frac < 0.05 else "AMARILLO" if frac < 0.15 else "ROJO"), round(100 * frac, 1)


def abrir_escritura(ruta, **kw):
    """Abre un archivo para escribir. Si está bloqueado (p. ej. abierto en Excel) escribe una copia con la hora en
    el nombre y avisa, en vez de fallar y perder el resto del proceso."""
    ruta = Path(ruta)
    try:
        return open(ruta, "w", **kw)
    except PermissionError:
        alterna = ruta.with_name(f"{ruta.stem}_{time.strftime('%H%M%S')}{ruta.suffix}")
        print(f"  AVISO: {ruta.name} está abierto en otro programa; se guarda como {alterna.name}")
        return open(alterna, "w", **kw)


def _csv(ruta: Path, columnas, filas):
    with abrir_escritura(ruta, encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(columnas)
        w.writerows(filas)


def escribir_resultados(destino: Path, ctx: dict):
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "categorias").mkdir(exist_ok=True)
    S, P, R = ctx["S"], ctx["P"], ctx["R"]
    cat = dict(ctx["categorias"])
    if ctx.get("ipe_run"):
        cat["POSIBLE_IPE_RUN"] = sorted(ctx["ipe_run"])

    for nombre, claves in cat.items():
        filas = []
        for k in claves:
            clave = k.split(":")[-1]
            s, p, r = S.get(clave, {}), P.get(clave, {}), R.get(clave, {})
            ref = r or s or p
            filas.append([k, f"{ref.get('nombres','')} {ref.get('apellido_paterno','')} {ref.get('apellido_materno','')}".strip(),
                          s.get("curso", ""), p.get("curso", ""), r.get("curso", ""),
                          s.get("fecha_retiro") or "", r.get("estado", ""), "SI" if p.get("retirado") else ""])
        _csv(destino / "categorias" / f"{nombre}.csv",
             ["clave_rut", "nombre", "sige_curso", "planilla_curso", "rgm_curso", "sige_fecha_retiro", "rgm_estado", "planilla_retira"],
             filas)

    plan = ctx["plan"]
    _csv(destino / "plan_acciones.csv",
         ["clave_rut", "nombre", "accion", "campo", "valor_actual", "valor_propuesto", "fuente", "confianza", "nota"],
         [[a["clave"], a["nombre"], a["accion"], a["campo"], a["valor_actual"], a["valor_propuesto"],
           a["fuente"], a["confianza"], a["nota"]] for a in plan])
    _csv(destino / "calidad_campos.csv",
         ["campo", "universo", "ok_hoy", "completable", "ok_consolidado", "pct_hoy", "pct_consolidado", "fuente"],
         [[f["campo"], f["universo"], f["ok_hoy"], f["completable"], f["ok_consolidado"],
           f["pct_hoy"], f["pct_consolidado"], f["fuente"]] for f in ctx["calidad_filas"]])

    sem, frac = semaforo(cat, len(R))
    resumen = {
        "rbd": ctx["rbd"], "establecimiento": ctx.get("establecimiento"), "anio": ctx["anio"],
        "conteos": {"sige": len(S), "planilla": len(P), "rgm": len(R)},
        "categorias": {k: len(v) for k, v in cat.items()},
        "acciones": dict(Counter(a["accion"] for a in plan)),
        "calidad": ctx["calidad_resumen"], "semaforo": sem, "pct_a_revisar": frac,
        "planilla": ctx["informe_planilla"], "sige": ctx["informe_sige"],
    }
    with abrir_escritura(destino / "resumen.json", encoding="utf-8") as fh:
        json.dump(resumen, fh, ensure_ascii=False, indent=2, default=str)
    _markdown(destino / "informe.md", resumen, ctx)
    return resumen


def _markdown(ruta: Path, r: dict, ctx: dict):
    L = []
    a = L.append
    a(f"# Consolidación RBD {r['rbd']} · {r.get('establecimiento') or ''} · {r['anio']}\n")
    a(f"**Semáforo: {r['semaforo']}** ({r['pct_a_revisar']}% de los alumnos requieren decisión humana)\n")
    a(f"Alumnos: SIGE {r['conteos']['sige']} · planilla {r['conteos']['planilla']} · RGM {r['conteos']['rgm']}\n")
    ip, isg = r["planilla"], r["sige"]
    a("## Calidad de los archivos\n")
    a(f"**Planilla**: {'utilizable' if ip.get('utilizable') else 'NO utilizable'}"
      + (f" — {ip['motivo']}" if ip.get("motivo") else ""))
    if ip.get("hoja"):
        a(f"- Hoja `{ip['hoja']}`, encabezados en la fila {ip['fila_encabezado']}, filas con RUT: {ip['filas_con_run']}")
        por_metodo = Counter(v["metodo"] for v in ip["columnas"].values())
        a(f"- Columnas reconocidas: {len(ip['columnas'])} ({dict(por_metodo)})")
        for d in ip.get("desalineados", []):
            a(f"- **Datos corridos** en la hoja `{d['hoja']}`, bloque {'apoderado titular' if d['bloque'] == 'apt' else 'apoderado suplente'}: "
              f"los datos están {d['desplazamiento']:+d} columna(s) respecto del encabezado (se corrigió al leer)")
        if ip["faltantes_criticos"]:
            a(f"- **Faltan columnas críticas**: {', '.join(ip['faltantes_criticos'])}")
        if ip["faltantes_opcionales"]:
            a(f"- Columnas esperadas que no están: {', '.join(ip['faltantes_opcionales'])}")
        if ip["no_reconocidas"]:
            a(f"- Columnas no reconocidas (ignoradas): {len(ip['no_reconocidas'])}")
        for etiqueta, clave in (("RUT duplicados", "duplicados"), ("DV inválidos", "dv_invalidos"),
                                ("RUN implausibles", "run_implausibles")):
            if ip.get(clave):
                a(f"- {etiqueta}: {len(ip[clave])}")
        if ip.get("filas_sin_run_con_datos"):
            a(f"- Filas con datos pero sin RUT (omitidas): {ip['filas_sin_run_con_datos']}")
        if ip.get("fechas_invalidas"):
            a(f"- Fechas inválidas o corruptas (ignoradas): {ip['fechas_invalidas']}")
    a(f"\n**SIGE**: {'utilizable' if isg.get('utilizable') else 'NO utilizable'}"
      + (f" — {isg['motivo']}" if isg.get("motivo") else "") + f" · filas {isg.get('filas', 0)}")
    for arch in isg.get("archivos", []):
        estado = "usado" if arch.get("usado") else f"NO usado ({arch.get('motivo') or 'sin datos'})"
        a(f"- `{arch['archivo']}`: {arch.get('filas', 0)} filas, enseñanza {arch.get('codigos')} · {estado}")
    a("")
    a("## Cruce de fuentes\n")
    a("| Categoría | Alumnos | Qué significa |\n|---|---:|---|")
    for k, n in sorted(r["categorias"].items(), key=lambda x: -x[1]):
        a(f"| {k} | {n} | {DESCRIPCION.get(k, '')} |")
    a("\n## Calidad de datos (RGM hoy vs. consolidado)\n")
    a("| Campo | Universo | OK hoy | Completable | % hoy | % consolidado |\n|---|---:|---:|---:|---:|---:|")
    for f in ctx["calidad_filas"]:
        a(f"| {f['campo']} | {f['universo']} | {f['ok_hoy']} | {f['completable']} | {f['pct_hoy']} | {f['pct_consolidado']} |")
    c = r["calidad"]
    a(f"\nCalidad promedio: **{c['pct_hoy']}% hoy → {c['pct_consolidado']}% consolidado**\n")
    a("## Plan de acciones propuesto (no se aplicó nada)\n")
    a("| Acción | Cantidad |\n|---|---:|")
    for k, n in sorted(r["acciones"].items(), key=lambda x: -x[1]):
        a(f"| {k} | {n} |")
    a("\nDetalle por alumno en `plan_acciones.csv` y `categorias/*.csv` (contienen datos personales: no subir a git).\n")
    with abrir_escritura(ruta, encoding="utf-8") as fh:
        fh.write("\n".join(L))
