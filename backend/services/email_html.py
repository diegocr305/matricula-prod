"""Plantilla de correos institucionales del RGM: multipart/alternative (texto plano + HTML) con el logo del SLEP
incrustado por CID, para que no dependa de URLs externas. Todo valor interpolado se escapa."""
import os
from email.message import EmailMessage
from email.utils import make_msgid
from html import escape

from config import EMAIL_REMITENTE

AZUL = "#25306B"
CELESTE = "#006BB9"
ROJO = "#FF1D3D"
CONTACTO = "tecnologia@slepvalparaiso.cl"
AVISO_AUTOMATICO = "Este es un correo automático, no responda a este mensaje."
RUTA_LOGO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "logo_slep.png")


def _html(titulo, parrafos, boton, cid_logo):
    logo = (f'<img src="cid:{cid_logo[1:-1]}" alt="SLEP Valparaíso" height="48" style="display:block;border:0;height:48px;">'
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
        '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"></head>'
        '<body style="margin:0;padding:0;background:#f3f4f6;font-family:Arial,Helvetica,sans-serif;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;padding:24px 0;"><tr><td align="center">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff;border-radius:8px;overflow:hidden;">'
        f'<tr><td style="background:{AZUL};padding:16px 24px;">{logo}</td></tr>'
        f'<tr><td style="height:4px;background:{ROJO};font-size:0;line-height:0;">&nbsp;</td></tr>'
        f'<tr><td style="padding:28px 24px 8px 24px;"><h1 style="margin:0 0 18px 0;font-size:20px;color:{AZUL};">{escape(str(titulo))}</h1>'
        f'{cuerpo}{btn}</td></tr>'
        f'<tr><td style="background:#f9fafb;padding:16px 24px;border-top:1px solid #e5e7eb;font-size:12px;line-height:1.5;color:#6b7280;">'
        f'Servicio Local de Educación Pública Valparaíso · Sistema RGM<br>Contacto: '
        f'<a href="mailto:{CONTACTO}" style="color:{CELESTE};">{CONTACTO}</a><br>{AVISO_AUTOMATICO}</td></tr>'
        '</table></td></tr></table></body></html>'
    )


def construir_correo(asunto, destinatarios, titulo, parrafos, texto_plano=None, boton=None, adjuntos=None,
                     remitente=None) -> EmailMessage:
    """Arma el mensaje. `destinatarios` es un texto o una lista; `boton` es (etiqueta, url);
    `adjuntos` es una lista de (bytes, nombre_archivo)."""
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = remitente or EMAIL_REMITENTE
    msg["To"] = destinatarios if isinstance(destinatarios, str) else ", ".join(destinatarios)

    if texto_plano is None:
        partes = [str(p) for p in parrafos]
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
    msg.add_alternative(_html(titulo, parrafos, boton, cid), subtype="html")
    if cid and logo_bytes:
        msg.get_payload()[1].add_related(logo_bytes, "image", "png", cid=cid, filename="logo_slep.png")
    for adjunto in (adjuntos or []):
        contenido, nombre = adjunto[0], adjunto[1]
        subtipo = adjunto[2] if len(adjunto) > 2 else "pdf"  # tercer elemento opcional (p. ej. el subtipo de un Excel)
        msg.add_attachment(contenido, maintype="application", subtype=subtipo, filename=nombre)
    return msg
