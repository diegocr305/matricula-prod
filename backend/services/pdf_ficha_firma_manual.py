"""Ficha imprimible para la firma manual (papel) de la matricula. Estilo institucional (services/pdf_institucional.py).
No toca la BD ni la red: recibe un diccionario con los datos de la matricula."""
import io
from datetime import datetime

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from services import pdf_institucional as inst
import adultos_sin_apoderado as adultos

TEXTO_INTRO = (
    "El/la apoderado/a declara haber sido informado/a y marca con una X, de su puño y letra, una opción en cada "
    "una de las siguientes autorizaciones. Esta ficha firmada se escanea y queda registrada en el sistema como "
    "respaldo de la matrícula."
)

# (titulo, texto, opciones)
TEXTO_INTRO_ESTUDIANTE = (
    "El/la estudiante declara haber sido informado/a y marca con una X, de su puño y letra, una opción en cada "
    "una de las siguientes autorizaciones. Esta ficha firmada se escanea y queda registrada en el sistema como "
    "respaldo de la matrícula."
)
SECCIONES = [
    ("1. Clases de religión",
     "Opción de religión para el estudiante durante el año escolar.",
     ["Católica", "Evangélica", "Otra", "No opta por clases de religión"]),
    ("2. Reglamento Interno y Acta de compromiso",
     "Declaro conocer y aceptar el Reglamento Interno del establecimiento y el acta de compromiso del apoderado.",
     ["Acepto", "No acepto"]),
    ("3. Autorización de entrevistas",
     "Autorizo que el estudiante sea entrevistado por los profesionales del establecimiento cuando sea necesario.",
     ["Autorizo", "No autorizo"]),
    ("4. Autorización de uso de imagen",
     "Autorizo el uso de imágenes del estudiante en actividades y comunicaciones institucionales del establecimiento.",
     ["Autorizo", "No autorizo"]),
]


def _linea_datos(c, x, y, etiqueta, valor, ancho):
    c.setFont("Helvetica-Bold", 8.5)
    c.setFillColorRGB(0.2, 0.2, 0.2)
    c.drawString(x, y, f"{etiqueta}:")
    c.setFont("Helvetica", 9)
    c.setFillColorRGB(0, 0, 0)
    texto = str(valor or "—")
    while c.stringWidth(texto, "Helvetica", 9) > ancho - 95 and len(texto) > 4:
        texto = texto[:-2]
    c.drawString(x + 95, y, texto)


def _casilla(c, x, y, tam=10):
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.9)
    c.rect(x, y - 2, tam, tam)


def generar_ficha_firma_manual_pdf(datos: dict) -> io.BytesIO:
    """datos: nombre_alumno, rut_alumno, curso, anio, nombre_colegio, rbd, nombre_apoderado, rut_apoderado, id_matricula."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    margen = 50
    ancho = width - 2 * margen

    inst.dibujar_encabezado(c, width, height)
    # Educacion de adultos sin apoderado: firma el propio estudiante (misma persona que el apoderado titular).
    adulto = adultos.es_rbd_sin_apoderado(datos.get("rbd"))
    colegio = inst.con_rbd(str(datos.get("nombre_colegio") or "ESTABLECIMIENTO").split("(")[0].strip().upper(), datos.get("rbd"))

    y = height - 105
    c.setFont("Helvetica-Bold", 13)
    c.setFillColorRGB(*inst.AZUL)
    c.drawCentredString(width / 2, y, "FICHA DE MATRÍCULA PARA FIRMA MANUAL")
    y -= 15
    c.setFont("Helvetica-Bold", 9.5)
    c.drawCentredString(width / 2, y, colegio)
    y -= 12
    c.setFont("Helvetica", 8)
    c.setFillColorRGB(0.3, 0.3, 0.3)
    c.drawCentredString(width / 2, y, f"Año escolar {datos.get('anio', '')} · Matrícula N° {datos.get('id_matricula', '')}")

    # Datos de la matrícula
    y -= 12
    c.setStrokeColorRGB(*inst.CELESTE)
    c.setLineWidth(0.8)
    c.line(margen, y, width - margen, y)
    y -= 15
    for etiqueta, valor in (
        ("Estudiante", str(datos.get("nombre_alumno") or "").upper()),
        ("RUN / IPE estudiante", datos.get("rut_alumno")),
        ("Curso", datos.get("curso")),
        ("Establecimiento", colegio),
    ) + (() if adulto else (
        ("Apoderado/a titular", str(datos.get("nombre_apoderado") or "").upper()),
        ("RUN apoderado/a", datos.get("rut_apoderado")),
    )):
        _linea_datos(c, margen, y, etiqueta, valor, ancho)
        y -= 14

    # Introducción
    y -= 4
    y = inst.dibujar_parrafo(c, TEXTO_INTRO_ESTUDIANTE if adulto else TEXTO_INTRO, margen, y, ancho, inst.estilo("intro", tam=8.5, alinear=4)) - 8

    # Autorizaciones con casillas
    for titulo, texto, opciones in SECCIONES:
        if adulto:
            texto = texto.replace("acta de compromiso del apoderado", "acta de compromiso del estudiante")
        c.setFont("Helvetica-Bold", 9.5)
        c.setFillColorRGB(*inst.AZUL)
        c.drawString(margen, y, titulo)
        y -= 3
        y = inst.dibujar_parrafo(c, texto, margen, y, ancho, inst.estilo("sec", tam=8.5)) - 6
        x = margen + 6
        for opcion in opciones:
            ancho_texto = c.stringWidth(opcion, "Helvetica", 9)
            if x + 16 + ancho_texto > width - margen:
                x = margen + 6
                y -= 15
            _casilla(c, x, y)
            c.setFont("Helvetica", 9)
            c.setFillColorRGB(0, 0, 0)
            c.drawString(x + 15, y, opcion)
            x += 15 + ancho_texto + 22
        y -= 22

    # Firma
    y -= 14
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.line(margen, y, margen + 200, y)
    c.line(width - margen - 200, y, width - margen, y)
    c.setFont("Helvetica", 8.5)
    c.setFillColorRGB(0, 0, 0)
    c.drawString(margen, y - 11, "Firma del/la estudiante" if adulto else "Firma del apoderado/a")
    c.drawString(width - margen - 200, y - 11, "RUN del/la estudiante" if adulto else "RUN del apoderado/a")
    y -= 40
    c.line(margen, y, margen + 200, y)
    c.line(width - margen - 200, y, width - margen, y)
    c.drawString(margen, y - 11, "Fecha de la firma (día / mes / año)")
    c.drawString(width - margen - 200, y - 11, "Nombre y firma del funcionario/a que recibe")

    # Pie
    c.setFont("Helvetica", 6.5)
    c.setFillColorRGB(0.3, 0.3, 0.3)
    c.drawCentredString(width / 2, 60,
                        "Ficha emitida por el Registro General de Matrícula (RGM) del SLEP Valparaíso. "
                        f"Impresa el {datetime.now().strftime('%d/%m/%Y %H:%M')}. "
                        "Conserve la ficha firmada y escanéela para registrarla en el sistema.")
    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer
