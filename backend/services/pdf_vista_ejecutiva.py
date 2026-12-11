"""PDF de 1-2 paginas de la vista ejecutiva del proceso de matricula. Solo conteos y nombres de colegios (sin datos personales,
sin codigo de verificacion ni QR)."""
from datetime import datetime
from io import BytesIO

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from services import pdf_institucional as pi

MAX_NOMBRES = 12
Y_MIN = 175  # el pie institucional ocupa hasta y=152


def _lista(refs: list) -> str:
    nombres = [r["nombre"] for r in refs[:MAX_NOMBRES]]
    resto = len(refs) - len(nombres)
    return ", ".join(nombres) + (f" y {resto} más" if resto > 0 else "")


def _pct(v) -> str:
    return "Sin datos" if v is None else f"{v:.1f}%".replace(".", ",")


def generar(datos: dict, emitido: datetime = None) -> BytesIO:
    """`datos` es la respuesta de vista_ejecutiva_service.resumen."""
    emitido = emitido or datetime.now()
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    ancho, alto = letter
    estado = {"y": alto - 110}

    def pagina():
        pi.dibujar_encabezado(c, ancho, alto)
        pi.dibujar_pie(c, ancho)
        estado["y"] = alto - 110

    def linea(texto, fuente="Helvetica", tam=9, sangria=0, espacio=14):
        if estado["y"] < Y_MIN:
            c.showPage()
            pagina()
        c.setFont(fuente, tam)
        c.drawString(55 + sangria, estado["y"], texto)
        estado["y"] -= espacio

    def parrafo(html, sangria=0):
        st = pi.estilo("v", tam=9, interlineado=11)
        if estado["y"] < Y_MIN + 30:
            c.showPage()
            pagina()
        y_abajo = pi.dibujar_parrafo(c, html, 55 + sangria, estado["y"] + 8, ancho - 110 - sangria, st)
        estado["y"] = y_abajo - 8

    def titulo(texto):
        estado["y"] -= 6
        linea(texto, "Helvetica-Bold", 11, espacio=16)

    pagina()
    linea(f"Vista ejecutiva del proceso de matrícula {datos['anio']}", "Helvetica-Bold", 14, espacio=18)
    linea(f"Emitido el {emitido.strftime('%d/%m/%Y %H:%M')}", tam=8.5, espacio=16)
    i = datos["indicadores"]
    titulo("Indicadores")
    linea(f"Proyectados: {i['proyectados']}", sangria=8)
    linea(f"Matriculados: {i['matriculados']} ({_pct(i['pct_avance'])} de avance sobre proyectados)", sangria=8)
    linea(f"Firmadas con Clave Única: {i['firmadas_cu']}", sangria=8)
    linea(f"Firmadas en papel: {i['firmadas_papel']}", sangria=8)
    linea(f"Nuevos SAE sin matricular: {i['nuevos_sae_sin_matricular']}", sangria=8)
    linea(f"Colegios con el proceso activo: {i['colegios_activos']} de {i['colegios_total']}", sangria=8)

    tot = datos.get("totales")
    if tot:
        titulo("Totales del SLEP")
        for clave, rotulo in (("sae", "Colegios con proceso de matrícula (SAE)"), ("no_requiere", "Jardines VTF y escuela especial"),
                              ("total_slep", "Total SLEP (igual al Panel de Control)")):
            g = tot[clave]
            linea(rotulo, "Helvetica-Bold", 9, sangria=8, espacio=12)
            linea(f"{g['colegios_total']} establecimientos | Proyectados {g['proyectados']} | Matriculados {g['matriculados']} "
                  f"({_pct(g['pct_avance'])}) | Por confirmar {g['por_confirmar']}", sangria=16, espacio=12)
    cfg = datos["configuracion"]
    titulo("Estado de la configuración")
    for clave, rotulo in (("no_iniciado", "No han iniciado"), ("en_configuracion", "En configuración"),
                          ("estructura_confirmada_sin_activar", "Estructura confirmada sin activar"),
                          ("con_cursos_sin_capacidad", "Con cursos sin capacidad"), ("activos_sin_firmas", "Activos sin firmas")):
        refs = cfg.get(clave) or []
        linea(f"{rotulo}: {len(refs)}", "Helvetica-Bold", 9, sangria=8, espacio=12)
        if refs:
            parrafo(pi.escape(_lista(refs)), sangria=16)

    rk = datos["ranking"]
    titulo("Colegios con más avance")
    for r in rk["mas_avance"]:
        linea(f"{r['nombre']}: {_pct(r['pct_avance'])} ({r['matriculados']} de {r['proyectados']})", sangria=8, espacio=12)
    titulo("Colegios más atrasados")
    for r in rk["mas_atrasados"]:
        linea(f"{r['nombre']}: {_pct(r['pct_avance'])} ({r['matriculados']} de {r['proyectados']})", sangria=8, espacio=12)

    rojos = [x for x in datos["colegios"] if x.get("semaforo") == "rojo" and x.get("requiere_proceso")]
    titulo(f"Colegios en rojo ({len(rojos)})")
    for x in rojos[:20]:
        parrafo(f"<b>{pi.escape(x['nombre'])}</b>: {pi.escape(x.get('accion_sugerida') or '')}", sangria=8)
    if len(rojos) > 20:
        linea(f"y {len(rojos) - 20} más.", sangria=8)
    c.showPage()
    c.save()
    buf.seek(0)
    return buf
