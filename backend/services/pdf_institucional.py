"""Kit institucional para los PDF del RGM: encabezado, pie con logo, QR de verificación, sello de firma
electrónica simple y leyenda legal. Lo usan los certificados, el libro de matrícula y (más adelante) las
actas y memorándums. No toca la base de datos ni la red."""
import hashlib
import json
import os
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph

from config import FRONTEND_URL

AZUL = (0x25 / 255, 0x30 / 255, 0x6B / 255)       # #25306B
CELESTE = (0x00, 0x6B / 255, 0xB9 / 255)          # #006BB9
ROJO = (1.0, 0x1D / 255, 0x3D / 255)              # #FF1D3D

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA_LOGO_E02 = os.path.join(BASE_DIR, "static", "logo-valparaiso-linea-negro.png")
RUTA_LOGO_MINEDUC = os.path.join(BASE_DIR, "static", "mineduc.monocromo.png")
RUTA_SELLO_FIRMA = os.path.join(BASE_DIR, "static", "sello-firma-electronica-simple.png")
TAMANO_SELLO = 94  # pt (aprox. 3,3 cm)

# Leyenda breve. Norma técnica: Decreto 10 de 2023 (SEGPRES), igual a reglas_documental.NORMA_TECNICA.
LEYENDA_LEGAL = (
    "Documento emitido electrónicamente en el marco de la Ley N° 21.180 de Transformación Digital del Estado, "
    "la Ley N° 19.799 sobre documentos electrónicos y firma electrónica (firma electrónica simple), la Ley N° 19.880 "
    "y el Decreto N° 10 de 2023 (SEGPRES), norma técnica de documentos y expedientes electrónicos. "
    "Su autenticidad puede verificarse con el código o el QR de este documento."
)


def logo_establecimiento(id_establecimiento):
    """Punto de extensión: ruta del logo propio de un colegio. Hoy devuelve None (se usa el logo genérico del SLEP)."""
    return None


def url_verificacion(codigo: str) -> str:
    return f"{FRONTEND_URL}/verificar?c={codigo}"


def huella_datos(datos: dict, tipo_documento: str, codigo: str) -> str:
    """SHA-256 de los datos clave del documento (JSON canónico)."""
    clave = {k: str(datos.get(k, "")) for k in (
        "nombre_completo", "rut", "curso", "anio", "nombre_colegio", "rbd_colegio", "fecha_matricula")}
    if datos.get("certificado_variante"):
        clave["variante"] = str(datos["certificado_variante"])
    clave["tipo"] = tipo_documento
    clave["codigo"] = codigo or ""
    canon = json.dumps(clave, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def estilo(nombre="p", fuente="Helvetica", tam=8.5, interlineado=None, color=(0, 0, 0), alinear=0) -> ParagraphStyle:
    from reportlab.lib.colors import Color
    return ParagraphStyle(nombre, fontName=fuente, fontSize=tam, leading=interlineado or tam * 1.35,
                          textColor=Color(*color), alignment=alinear)


def negrita(texto) -> str:
    """Fragmento <b>...</b> con el valor escapado, para usar dentro de un párrafo."""
    return f"<b>{escape(str(texto))}</b>"


def dibujar_parrafo(c, html: str, x: float, y_top: float, ancho: float, st: ParagraphStyle) -> float:
    """Dibuja un párrafo con marcado <b> y devuelve la coordenada y bajo él."""
    p = Paragraph(html, st)
    _, alto = p.wrap(ancho, 10000)
    p.drawOn(c, x, y_top - alto)
    return y_top - alto


def texto_rbd(rbd) -> str:
    """'RBD 1520' o cadena vacía si no hay dato."""
    rbd = str(rbd or "").strip()
    return f"RBD {rbd}" if rbd else ""


def con_rbd(nombre, rbd, separador=" · ") -> str:
    """'LICEO X · RBD 1520' (solo el nombre si no hay RBD)."""
    t = texto_rbd(rbd)
    return f"{nombre}{separador}{t}" if t else str(nombre)


def dibujar_encabezado(c, width, height):
    """Logo Mineduc a la izquierda y logo E02 del SLEP a la derecha, centrados en la misma altura."""
    centro_y = height - 55
    if os.path.exists(RUTA_LOGO_MINEDUC):
        ancho, alto = 56, 56 * 1133 / 1242
        c.drawImage(RUTA_LOGO_MINEDUC, 60, centro_y - alto / 2.0, width=ancho, height=alto, mask="auto")
    logo = RUTA_LOGO_E02
    if os.path.exists(logo):
        ancho = 158
        alto = ancho * 1223 / 3862
        c.drawImage(logo, width - 60 - ancho, centro_y - alto / 2.0, width=ancho, height=alto,
                    mask="auto", preserveAspectRatio=True)


def dibujar_sello_circular(c, cx, y_base, tamano=TAMANO_SELLO):
    """Sello circular de firma electrónica simple (PNG con fondo transparente), centrado en cx con su borde
    inferior en y_base. Devuelve la coordenada y del borde superior, o y_base si falta el archivo."""
    if not os.path.exists(RUTA_SELLO_FIRMA):
        return y_base
    c.drawImage(RUTA_SELLO_FIRMA, cx - tamano / 2.0, y_base, width=tamano, height=tamano, mask="auto")
    return y_base + tamano


def dibujar_qr(c, x, y, tamano, url):
    widget = QrCodeWidget(url)
    x0, y0, x1, y1 = widget.getBounds()
    d = Drawing(tamano, tamano, transform=[tamano / (x1 - x0), 0, 0, tamano / (y1 - y0), 0, 0])
    d.add(widget)
    renderPDF.draw(d, c, x, y)


def sello_firma_simple(c, x, y, ancho, alto, fecha_hora, codigo, huella, firmante=None):
    """Sello 'Firma electrónica simple' con fecha/hora, código y huella. (x, y) es la esquina inferior izquierda."""
    c.saveState()
    c.setStrokeColorRGB(*CELESTE)
    c.setFillColorRGB(0.95, 0.97, 1)
    c.setLineWidth(1.2)
    c.roundRect(x, y, ancho, alto, 5, stroke=1, fill=1)
    c.setFillColorRGB(*AZUL)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(x + 8, y + alto - 14, "FIRMA ELECTRÓNICA SIMPLE")
    c.setFont("Helvetica", 7)
    c.setFillColorRGB(0, 0, 0)
    linea = y + alto - 25
    if firmante:
        c.drawString(x + 8, linea, firmante)
        linea -= 9
    c.drawString(x + 8, linea, f"Fecha y hora: {fecha_hora}")
    linea -= 9
    c.drawString(x + 8, linea, f"Código: {codigo}")
    linea -= 9
    c.setFont("Helvetica", 6)
    c.drawString(x + 8, linea, f"Huella SHA-256: {huella[:32]}")
    linea -= 7.5
    c.drawString(x + 8, linea, huella[32:])
    c.restoreState()


def dibujar_pie(c, width, codigo=None, huella=None, firmante=None, id_establecimiento=None):
    """Pie institucional: leyenda legal siempre; QR y sello de firma solo si hay código de verificación.
    El logo E02 ya no va aquí: está en el encabezado (dibujar_encabezado)."""
    c.saveState()
    c.setStrokeColorRGB(0.6, 0.6, 0.6)
    c.setLineWidth(0.8)
    c.line(50, 152, width - 50, 152)
    if codigo:
        dibujar_qr(c, 50, 86, 64, url_verificacion(codigo))
        c.setFont("Helvetica", 6)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawCentredString(82, 78, "Escanee para verificar")
        sello_firma_simple(c, 135, 84, width - 135 - 50, 65,
                           datetime.now().strftime("%d/%m/%Y %H:%M:%S"), codigo, huella or "", firmante)
        c.setFont("Helvetica", 6.5)
        c.drawString(135, 78, f"Verifique en: {FRONTEND_URL}/verificar")
    st = estilo("ley", tam=6.2, color=(0.3, 0.3, 0.3), alinear=4)
    p = Paragraph(escape(LEYENDA_LEGAL), st)
    _, alto = p.wrap(width - 100, 100)
    p.drawOn(c, 50, 64 - alto)
    c.restoreState()
