"""PDF de actas y memorandum (platypus + kit services/pdf_institucional). Sin BD ni red.

Encabezado institucional, folio, cuerpo por tipo, sello de firmas (quien, via, fecha y hora), codigo, huella,
QR y leyenda legal. Un documento aun no firmado se genera como VISTA PREVIA (sin codigo ni QR).
"""
import io
import os
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, KeepTogether

import reglas_documental as reglas
from services import pdf_institucional as inst

_AZUL = colors.Color(*inst.AZUL)
_CELESTE = colors.Color(*inst.CELESTE)
_GRIS = colors.Color(0.94, 0.95, 0.97)

_VIA = {"mineduc": "OTP Mineduc", "totp_rgm": "Respaldo RGM (provisoria)"}

MARGEN_INFERIOR = 165  # el pie institucional reserva y < 152
MARGEN_SUPERIOR = 100


def _e(valor) -> str:
    return escape("" if valor is None else str(valor))


def _est(nombre, tam=9, fuente="Helvetica", color=(0, 0, 0), alinear=0, interlineado=None) -> ParagraphStyle:
    return inst.estilo(nombre, fuente=fuente, tam=tam, interlineado=interlineado or tam + 3.2, color=color, alinear=alinear)


def _p(texto, st) -> Paragraph:
    return Paragraph(_e(texto).replace("\n", "<br/>"), st)


def _nombre(item) -> str:
    if isinstance(item, dict):
        partes = [str(item.get("nombre") or "").strip()]
        extra = " - ".join(str(item[k]).strip() for k in ("cargo", "calidad", "rut") if item.get(k))
        if extra:
            partes.append(f"({extra})")
        return " ".join(p for p in partes if p)
    return str(item or "").strip()


def _fmt_fecha_hora(valor) -> str:
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y %H:%M:%S")
    return str(valor or "-")


def _tabla_datos(filas, st_k, st_v, ancho=512):
    data = [[_p(k, st_k), _p(v, st_v)] for k, v in filas if v not in (None, "")]
    if not data:
        return None
    t = Table(data, colWidths=[110, ancho - 110])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), _GRIS),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.Color(0.75, 0.78, 0.85)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def _cuerpo_acta(c: dict, st: dict) -> list:
    flow = []
    filas = [("Fecha", c.get("fecha")), ("Hora", " a ".join(x for x in (c.get("hora_inicio"), c.get("hora_termino")) if x)),
             ("Lugar", c.get("lugar"))]
    t = _tabla_datos(filas, st["k"], st["v"])
    if t:
        flow += [t, Spacer(1, 8)]
    asistentes = [_nombre(a) for a in (c.get("asistentes") or []) if _nombre(a)]
    if asistentes:
        flow.append(Paragraph("Asistentes", st["h"]))
        data = [[_p(f"{i}.", st["v"]), _p(n, st["v"])] for i, n in enumerate(asistentes, start=1)]
        tt = Table(data, colWidths=[22, 490])
        tt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.Color(0.8, 0.82, 0.88)), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        flow += [tt, Spacer(1, 8)]
    temas = c.get("temas") or []
    if temas:
        flow.append(Paragraph("Temas tratados", st["h"]))
        for i, tema in enumerate(temas, start=1):
            if isinstance(tema, dict):
                flow.append(_p(f"{i}. {tema.get('titulo', '')}", st["vb"]))
                if tema.get("desarrollo"):
                    flow.append(_p(tema["desarrollo"], st["v"]))
            else:
                flow.append(_p(f"{i}. {tema}", st["v"]))
            flow.append(Spacer(1, 3))
    acuerdos = c.get("acuerdos") or []
    if acuerdos:
        flow += [Spacer(1, 5), Paragraph("Acuerdos y compromisos", st["h"])]
        data = [[_p("N", st["k"]), _p("Acuerdo", st["k"]), _p("Responsable", st["k"]), _p("Plazo", st["k"])]]
        for i, a in enumerate(acuerdos, start=1):
            a = a if isinstance(a, dict) else {"descripcion": str(a)}
            data.append([_p(i, st["v"]), _p(a.get("descripcion"), st["v"]), _p(a.get("responsable") or "-", st["v"]),
                         _p(a.get("plazo") or "-", st["v"])])
        ta = Table(data, colWidths=[22, 280, 130, 80], repeatRows=1)
        ta.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), _GRIS),
                                ("GRID", (0, 0), (-1, -1), 0.4, colors.Color(0.75, 0.78, 0.85)),
                                ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        flow.append(ta)
    if c.get("observaciones"):
        flow += [Spacer(1, 8), Paragraph("Observaciones", st["h"]), _p(c["observaciones"], st["v"])]
    return flow


def _cuerpo_memorandum(c: dict, st: dict) -> list:
    def lista(v):
        return ", ".join(_nombre(x) for x in (v or []) if _nombre(x))
    filas = [("De", c.get("remitente")), ("Para", lista(c.get("destinatarios"))), ("CC", lista(c.get("copias"))),
             ("Fecha", c.get("fecha")), ("Materia", c.get("materia"))]
    flow = []
    t = _tabla_datos(filas, st["k"], st["v"])
    if t:
        flow += [t, Spacer(1, 10)]
    flow.append(_p(c.get("cuerpo"), st["v"]))
    return flow


def _tabla_firmas(firmantes: list, st: dict, anchos=None):
    data = [[_p("Firmante", st["k"]), _p("Rol", st["k"]), _p("Vía de firma", st["k"]), _p("Fecha y hora", st["k"]),
             _p("Estado", st["k"])]]
    for f in firmantes:
        estado = {"firmado": "Firmado", "rechazado": "Rechazado"}.get(f.get("estado"), "Pendiente")
        data.append([_p(f.get("nombre") or f.get("correo") or "", st["v"]), _p(f.get("rol_firma") or "", st["v"]),
                     _p(_VIA.get(f.get("via"), "-"), st["v"]), _p(_fmt_fecha_hora(f.get("firmado_en")) if f.get("firmado_en") else "-", st["v"]),
                     _p(estado, st["v"])])
    t = Table(data, colWidths=anchos or [130, 90, 100, 110, 82], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), _GRIS),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.Color(0.75, 0.78, 0.85)),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def generar_pdf_documento(doc: dict, firmantes: list, codigo: str = None, origen: dict = None) -> bytes:
    """Devuelve los bytes del PDF.

    doc: tipo, contenido, folio_texto, anio, nombre_establecimiento, rbd, estado, huella_contenido, es_adenda.
    firmantes: dicts con nombre, rol_firma, via, firmado_en (datetime), estado.
    codigo: codigo publico RGM-...; sin codigo se imprime como vista previa y sin QR.
    origen: para una adenda, dict con folio_texto, codigo_verificacion y huella_contenido del original.
    """
    st = {
        "titulo": _est("titulo", 14, "Helvetica-Bold", inst.AZUL, 1, 18),
        "sub": _est("sub", 9, "Helvetica", (0.25, 0.25, 0.25), 1),
        "h": _est("h", 10.5, "Helvetica-Bold", inst.AZUL, 0, 14),
        "k": _est("k", 8.5, "Helvetica-Bold"),
        "v": _est("v", 9),
        "vb": _est("vb", 9, "Helvetica-Bold"),
        "aviso": _est("aviso", 8, "Helvetica-Bold", inst.ROJO, 1),
    }
    huella = doc.get("huella_contenido") or reglas.huella_contenido(doc.get("contenido") or {})
    buf = io.BytesIO()
    es_vista_previa = not codigo

    def _pagina(c, d):
        inst.dibujar_encabezado(c, letter[0], letter[1])
        inst.dibujar_pie(c, letter[0], codigo=codigo, huella=huella if codigo else None,
                         id_establecimiento=doc.get("id_establecimiento"))
        if es_vista_previa:
            c.saveState()
            c.setFont("Helvetica-Bold", 8)
            c.setFillColorRGB(*inst.ROJO)
            c.drawString(50, 140, "VISTA PREVIA: documento aún sin firmar, sin valor oficial.")
            c.restoreState()

    plantilla = SimpleDocTemplate(buf, pagesize=letter, leftMargin=50, rightMargin=50, topMargin=MARGEN_SUPERIOR,
                                  bottomMargin=MARGEN_INFERIOR, title=reglas.etiqueta_tipo(doc.get("tipo")),
                                  author="SLEP Valparaíso - RGM")
    flow = [
        Paragraph(_e(inst.con_rbd(doc.get("nombre_establecimiento") or "Establecimiento", doc.get("rbd"))), st["sub"]),
        Spacer(1, 3),
        Paragraph(_e(reglas.etiqueta_tipo(doc.get("tipo")).upper() + (" - ADENDA" if doc.get("es_adenda") else "")), st["titulo"]),
        Paragraph(f"Folio <b>{_e(doc.get('folio_texto') or 'sin asignar')}</b> &nbsp;|&nbsp; Año {_e(doc.get('anio'))}", st["sub"]),
        Spacer(1, 10),
    ]
    if doc.get("es_adenda") and origen:
        flow += [_tabla_datos([
            ("Corrige el documento", origen.get("folio_texto")),
            ("Código del original", origen.get("codigo_verificacion")),
            ("Huella del original", origen.get("huella_contenido")),
            ("Motivo de la adenda", (doc.get("contenido") or {}).get("adenda_motivo")),
        ], st["k"], _est("vm", 8)), Spacer(1, 10)]
    contenido = doc.get("contenido") or {}
    flow += _cuerpo_acta(contenido, st) if reglas.familia(doc.get("tipo")) == "acta" else _cuerpo_memorandum(contenido, st)
    if codigo and os.path.exists(inst.RUTA_SELLO_FIRMA):
        # Sello circular de firma electrónica simple a la derecha de la tabla (igual criterio que en los certificados)
        sello = Image(inst.RUTA_SELLO_FIRMA, width=inst.TAMANO_SELLO, height=inst.TAMANO_SELLO)
        leyenda = inst.con_rbd(doc.get("nombre_establecimiento") or "Establecimiento", doc.get("rbd"), " · ")
        celda = [sello, Paragraph(_e(leyenda), _est("sello_ley", 6.5, "Helvetica-Bold", inst.AZUL, 1, 8))]
        envoltura = Table([[_tabla_firmas(firmantes, st, [92, 58, 76, 100, 54]), celda]], colWidths=[380, 132])
        envoltura.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "CENTER"),
                                       ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                       ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        bloque_firmas = [Paragraph("Firmas", st["h"]), envoltura]
    else:
        bloque_firmas = [Paragraph("Firmas", st["h"]), _tabla_firmas(firmantes, st)]
    flow += [Spacer(1, 14), KeepTogether(bloque_firmas)]
    plantilla.build(flow, onFirstPage=_pagina, onLaterPages=_pagina)
    return buf.getvalue()
