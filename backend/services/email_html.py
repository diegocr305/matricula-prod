"""Plantilla de correos institucionales del RGM: multipart/alternative (texto plano + HTML) con el logo del SLEP
incrustado por CID, para que no dependa de URLs externas. Todo valor interpolado se escapa.

Ademas de `construir_correo` ofrece bloques reutilizables (cifra principal, tarjetas de cifras, tablas, semaforo con etiqueta,
lista de verificacion). Cada bloque devuelve un `Bloque(html, texto)`: HTML con tablas y estilos en linea (compatible con
clientes de correo; sin CSS, scripts ni fuentes externas) y su equivalente en texto plano."""
import os
import re
from email.message import EmailMessage
from email.utils import make_msgid
from html import escape, unescape
from typing import NamedTuple
from config import EMAIL_REMITENTE
AZUL = "#25306B"
CELESTE = "#006BB9"
ROJO = "#FF1D3D"
CONTACTO = "tecnologia@slepvalparaiso.cl"
AVISO_AUTOMATICO = "Este es un correo automático, no responda a este mensaje."
RUTA_LOGO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "logo_slep.png")
FUENTE = "font-family:Arial,Helvetica,sans-serif;"


class Bloque(NamedTuple):
    """Fragmento de correo: HTML (ya escapado) y su version en texto plano."""
    html: str
    texto: str


class Html(str):
    """Marca un texto como HTML ya escapado dentro de las celdas de `tabla`. `texto` es su equivalente en texto plano."""
    texto = None


# ------------------------------------------------------------------ formato de numeros (es-CL)
def num(v) -> str:
    """Entero con punto de miles (13.379)."""
    return f"{int(v or 0):,}".replace(",", ".")


def pct(v, decimales: int = 1) -> str:
    """Porcentaje con coma decimal (41,2 %); 'sin dato' si no hay valor."""
    if v is None:
        return "sin dato"
    return f"{float(v):.{decimales}f}".replace(".", ",") + " %"


def pp(v) -> str:
    """Variacion en puntos porcentuales con signo (+2,3 pp)."""
    return f"{float(v):+.1f}".replace(".", ",") + " pp"


# ------------------------------------------------------------------ bloques
SEMAFOROS = {"verde": ("#15803d", "Verde"), "amarillo": ("#b45309", "Amarillo"), "rojo": ("#b91c1c", "Rojo")}


def semaforo(nivel, etiqueta=None) -> Html:
    """Punto de color MAS la palabra (nunca solo color): '● Rojo'. `etiqueta` reemplaza la palabra por defecto."""
    color, palabra = SEMAFOROS.get(str(nivel or "").lower(), ("#6b7280", "Sin dato"))
    texto = str(etiqueta or palabra)
    h = Html(f'<span style="color:{color};font-weight:bold;white-space:nowrap;">&#9679; {escape(texto)}</span>')
    h.texto = f"[{texto}]"
    return h


def _a_texto(h) -> str:
    """Texto visible de un fragmento HTML sencillo."""
    return unescape(re.sub(r"<[^>]+>", "", str(h))).strip()


def parrafo(texto, tamano: int = 15, color: str = "#1f2937", negrita: bool = False) -> Bloque:
    peso = "font-weight:bold;" if negrita else ""
    return Bloque(f'<p style="margin:0 0 14px 0;font-size:{tamano}px;line-height:1.5;color:{color};{peso}">{escape(str(texto))}</p>',
                  str(texto))


def subtitulo(texto) -> Bloque:
    return Bloque(f'<h2 style="margin:22px 0 10px 0;font-size:16px;color:{AZUL};border-bottom:2px solid {CELESTE};'
                  f'padding-bottom:4px;">{escape(str(texto))}</h2>', f"{texto}\n{'-' * min(len(str(texto)), 60)}")


def cifra_principal(titulo, valor, variacion_pp=None, nota=None) -> Bloque:
    """Cifra grande del encabezado (p. ej. % de avance) con flecha de variacion semanal y una nota (fecha de corte).
    Sin `variacion_pp` (None, sin historial) la flecha se omite."""
    flecha_html = flecha_txt = ""
    if variacion_pp is not None:
        v = round(float(variacion_pp), 1)
        if v > 0:
            simbolo, color, simbolo_txt, frase = "&#9650;", "#15803d", "▲", f"{pp(v)} respecto de la semana anterior"
        elif v < 0:
            simbolo, color, simbolo_txt, frase = "&#9660;", "#b91c1c", "▼", f"{pp(v)} respecto de la semana anterior"
        else:
            simbolo, color, simbolo_txt, frase = "&#9644;", "#4b5563", "=", "sin variación respecto de la semana anterior"
        flecha_txt = f"{simbolo_txt} {frase}"
        flecha_html = f'<div style="font-size:15px;font-weight:bold;color:{color};margin-top:4px;">{simbolo} {escape(frase)}</div>'
    nota_html = f'<div style="font-size:13px;color:#4b5563;margin-top:6px;">{escape(str(nota))}</div>' if nota else ""
    html = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 18px 0;background:#eef4fb;'
            f'border-left:4px solid {CELESTE};"><tr><td style="padding:14px 16px;{FUENTE}">'
            f'<div style="font-size:13px;color:{AZUL};font-weight:bold;text-transform:uppercase;">{escape(str(titulo))}</div>'
            f'<div style="font-size:40px;line-height:1.1;font-weight:bold;color:{AZUL};">{escape(str(valor))}</div>'
            f'{flecha_html}{nota_html}</td></tr></table>')
    texto = f"{titulo}: {valor}" + (f"\n{flecha_txt}" if flecha_txt else "") + (f"\n{nota}" if nota else "")
    return Bloque(html, texto)


def tarjetas(items) -> Bloque:
    """Fila de tarjetas de cifras: items = [(etiqueta, valor)]. Numero grande y etiqueta debajo."""
    ancho = int(100 / max(len(items), 1))
    celdas = "".join(
        f'<td width="{ancho}%" align="center" valign="top" style="padding:3px;">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f6fb;border:1px solid #d6e0ee;">'
        f'<tr><td align="center" style="padding:10px 2px 2px 2px;{FUENTE}font-size:22px;font-weight:bold;color:{AZUL};">{escape(str(v))}</td></tr>'
        f'<tr><td align="center" style="padding:0 2px 10px 2px;{FUENTE}font-size:11px;line-height:1.3;color:#374151;">{escape(str(e))}</td></tr>'
        f'</table></td>' for e, v in items)
    html = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 18px 0;"><tr>{celdas}</tr></table>'
    return Bloque(html, "\n".join(f"- {e}: {v}" for e, v in items))


def tabla(encabezados, filas, alineacion=None) -> Bloque:
    """Tabla simple. `filas` es una lista de listas; una celda `Html` va tal cual y el resto se escapa.
    `alineacion`: lista de 'left'/'right'/'center' por columna."""
    alineacion = alineacion or ["left"] * len(encabezados)
    cab = "".join(f'<th align="{a}" style="padding:6px 8px;background:{AZUL};color:#ffffff;font-size:12px;{FUENTE}">{escape(str(h))}</th>'
                  for h, a in zip(encabezados, alineacion))
    cuerpo = ""
    for i, fila in enumerate(filas):
        fondo = "#ffffff" if i % 2 == 0 else "#f9fafb"
        celdas = "".join(
            f'<td align="{a}" valign="top" style="padding:6px 8px;border-bottom:1px solid #e5e7eb;font-size:13px;color:#1f2937;{FUENTE}'
            f'background:{fondo};">{c if isinstance(c, Html) else escape(str(c))}</td>' for c, a in zip(fila, alineacion))
        cuerpo += f"<tr>{celdas}</tr>"
    html = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 18px 0;border:1px solid #e5e7eb;'
            f'border-collapse:collapse;"><tr>{cab}</tr>{cuerpo}</table>')

    def plano(c):
        if isinstance(c, Html):
            return c.texto if c.texto is not None else _a_texto(c)
        return str(c)
    lineas = [" | ".join(plano(c) for c in fila) for fila in filas]
    return Bloque(html, "\n".join([" | ".join(str(h) for h in encabezados)] + lineas))


ESTILOS_CHECK = {"ok": ("✔", "#15803d", "Listo"), "mal": ("✘", "#b91c1c", "Pendiente"), "aviso": ("⚠", "#b45309", "Revisar")}


def lista_verificacion(items) -> Bloque:
    """Lista con ✔ / ✘ / ⚠: items = [(estado, texto, enlace_o_None, etiqueta_enlace)], estado = 'ok' | 'mal' | 'aviso'.
    El simbolo y su palabra van siempre juntos (no depende del color)."""
    filas_html, lineas = "", []
    for it in items:
        estado, texto = it[0], it[1]
        enlace = it[2] if len(it) > 2 else None
        etiqueta = it[3] if len(it) > 3 and it[3] else "Resolver"
        marca, color, palabra = ESTILOS_CHECK[estado]
        vinculo = (f'<br><a href="{escape(str(enlace), quote=True)}" style="color:{CELESTE};font-size:13px;font-weight:bold;">'
                   f'{escape(str(etiqueta))} &rarr;</a>') if enlace else ""
        filas_html += (f'<tr><td width="34" valign="top" align="center" style="padding:8px 4px;border-bottom:1px solid #e5e7eb;{FUENTE}'
                       f'font-size:18px;font-weight:bold;color:{color};">{marca}</td>'
                       f'<td valign="top" style="padding:8px 6px;border-bottom:1px solid #e5e7eb;{FUENTE}font-size:14px;line-height:1.45;color:#1f2937;">'
                       f'<span style="color:{color};font-weight:bold;">{palabra}:</span> {escape(str(texto))}{vinculo}</td></tr>')
        lineas.append(f"{marca} {palabra}: {texto}" + (f"\n    {etiqueta}: {enlace}" if enlace else ""))
    html = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 18px 0;">{filas_html}</table>'
    return Bloque(html, "\n".join(lineas))


# ------------------------------------------------------------------ correo
def _html(titulo, parrafos, boton, cid_logo, bloques_html=""):
    logo = (f'<img src="cid:{cid_logo[1:-1]}" alt="SLEP Valparaíso" height="48" '
            f'style="display:block;border:0;height:48px;color:#ffffff;font-size:18px;font-weight:bold;">'
            if cid_logo else '<span style="color:#ffffff;font-weight:bold;font-size:18px;">SLEP Valparaíso</span>')
    cuerpo = "".join(
        f'<p style="margin:0 0 14px 0;font-size:15px;line-height:1.5;color:#1f2937;">{escape(str(p))}</p>' for p in parrafos)
    btn = ""
    if boton:
        etiqueta, url = boton
        btn = (f'<p style="margin:20px 0;"><a href="{escape(str(url), quote=True)}" '
               f'style="background:{CELESTE};color:#ffffff;text-decoration:none;padding:12px 22px;border-radius:6px;'
               f'font-weight:bold;font-size:15px;display:inline-block;">{escape(str(etiqueta))}</a></p>')
    return (
        '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"></head>'
        '<body style="margin:0;padding:0;background:#f3f4f6;font-family:Arial,Helvetica,sans-serif;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;padding:24px 0;"><tr><td align="center">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff;border-radius:8px;overflow:hidden;">'
        f'<tr><td style="background:{AZUL};padding:16px 24px;">{logo}</td></tr>'
        f'<tr><td style="height:4px;background:{ROJO};font-size:0;line-height:0;">&nbsp;</td></tr>'
        f'<tr><td style="padding:28px 24px 8px 24px;"><h1 style="margin:0 0 18px 0;font-size:20px;color:{AZUL};">{escape(str(titulo))}</h1>'
        f'{cuerpo}{bloques_html}{btn}</td></tr>'
        f'<tr><td style="background:#f9fafb;padding:16px 24px;border-top:1px solid #e5e7eb;font-size:12px;line-height:1.5;color:#6b7280;">'
        f'Servicio Local de Educación Pública Valparaíso · Sistema RGM<br>Contacto: '
        f'<a href="mailto:{CONTACTO}" style="color:{CELESTE};">{CONTACTO}</a><br>{AVISO_AUTOMATICO}</td></tr>'
        '</table></td></tr></table></body></html>'
    )


def construir_correo(asunto, destinatarios, titulo, parrafos, texto_plano=None, boton=None, adjuntos=None,
                     remitente=None, bloques=None) -> EmailMessage:
    """Arma el mensaje. `destinatarios` es un texto o una lista; `boton` es (etiqueta, url);
    `adjuntos` es una lista de (bytes, nombre_archivo); `bloques` es una lista opcional de `Bloque` (tarjetas, tablas, listas...)
    que se agregan despues de los parrafos y antes del boton, cada uno con su equivalente en texto plano."""
    bloques = list(bloques or [])
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = remitente or EMAIL_REMITENTE
    msg["To"] = destinatarios if isinstance(destinatarios, str) else ", ".join(destinatarios)
    if texto_plano is None:
        partes = [str(p) for p in parrafos] + [b.texto for b in bloques]
        if boton:
            partes.append(f"{boton[0]}: {boton[1]}")
        texto_plano = "\n\n".join(partes)
    texto_plano = f"{texto_plano}\n\n--\nSLEP Valparaíso · Sistema RGM\nContacto: {CONTACTO}\n{AVISO_AUTOMATICO}"
    msg.set_content(texto_plano)
    cid = None
    logo_bytes = None
    try:
        if os.path.exists(RUTA_LOGO):
            with open(RUTA_LOGO, "rb") as fh:
                logo_bytes = fh.read()
            cid = make_msgid(domain="slepvalparaiso.cl")
    except OSError:
        logo_bytes = None
        cid = None
    msg.add_alternative(_html(titulo, parrafos, boton, cid, "".join(b.html for b in bloques)), subtype="html")
    if cid and logo_bytes:
        msg.get_payload()[1].add_related(logo_bytes, "image", "png", cid=cid, filename="logo_slep.png")
    for adjunto in (adjuntos or []):
        contenido, nombre = adjunto[0], adjunto[1]
        subtipo = adjunto[2] if len(adjunto) > 2 else "pdf"  # tercer elemento opcional (p. ej. el subtipo de un Excel)
        msg.add_attachment(contenido, maintype="application", subtype=subtipo, filename=nombre)
    return msg
