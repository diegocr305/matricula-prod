import io
import textwrap
from datetime import datetime
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from services import pdf_institucional as inst
from services.pdf_institucional import negrita

VARIANTE_MATRICULA_ANTICIPADA = 'matricula_anticipada'


# --- FUNCIÓN MEJORADA: SOPORTA TEXTOS LARGOS (MULTILÍNEA) ---
def dibujar_seccion_tabla(c, x, y_inicial, width, filas, negritas=()):
    """
    Dibuja una gran caja contenedora donde las filas se ajustan
    automáticamente si el texto es muy largo (como direcciones extensas).
    `negritas` es el conjunto de etiquetas cuyo valor se escribe en negrita.
    """
    ancho_etiqueta = 140
    margen_texto = 8
    # 1. Pre-calcular las alturas de cada fila evaluando el texto largo
    filas_procesadas = []
    altura_total = 0
    for label, value in filas:
        val_str = str(value)
        # Envolvemos el texto según el ancho disponible en la columna de la derecha
        lineas_valor = textwrap.wrap(val_str, width=65) if len(val_str) > 50 else [val_str]
        if not lineas_valor:
            lineas_valor = [""]
        # Cada línea ocupa 12 puntos de alto; aseguramos un mínimo de 18 por fila
        alto_fila = max(18, len(lineas_valor) * 12 + 6)
        filas_procesadas.append((label, lineas_valor, alto_fila))
        altura_total += alto_fila
    y_final = y_inicial - altura_total
    c.saveState()
    c.setStrokeColorRGB(0.6, 0.6, 0.6)  # Color del borde exterior
    c.setLineWidth(0.75)
    # 2. Dibujar el recuadro exterior grande de la sección
    c.rect(x, y_final, width, altura_total)
    # 3. Dibujar las celdas, textos y líneas divisorias
    y_actual = y_inicial
    for label, lineas_valor, alto_fila in filas_procesadas:
        y_actual -= alto_fila
        # Línea horizontal interna
        c.line(x, y_actual, x + width, y_actual)
        # Línea divisoria vertical (separa etiqueta y valor)
        c.line(x + ancho_etiqueta, y_actual, x + ancho_etiqueta, y_actual + alto_fila)
        # Escribir la Etiqueta centrada verticalmente en la celda
        c.setFont("Helvetica-Bold", 8.5)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawString(x + margen_texto, y_actual + (alto_fila / 2.5), label)
        # Escribir el Valor (soporta múltiples líneas si la dirección es muy larga)
        c.setFont("Helvetica-Bold" if label in negritas else "Helvetica", 8.5)
        c.setFillColorRGB(0, 0, 0)
        y_texto = y_actual + alto_fila - 11  # Posición inicial para la primera línea
        for linea in lineas_valor:
            c.drawString(x + ancho_etiqueta + margen_texto, y_texto, linea)
            y_texto -= 11  # Espaciado vertical entre líneas del mismo párrafo
    c.restoreState()
    return y_final


def _titulo_seccion(c, x, y, texto):
    c.setFont("Helvetica-Bold", 10.5)
    c.setFillColorRGB(*inst.AZUL)
    c.drawString(x, y, texto)
    c.setStrokeColorRGB(*inst.CELESTE)
    c.setLineWidth(1.2)
    c.line(x, y - 3, x + 28, y - 3)


def _dibujar_ficha(c, x, y_sup, ancho, alto, celdas):
    """Recuadro suave con celdas etiqueta/valor en una fila."""
    c.saveState()
    c.setFillColorRGB(0.95, 0.97, 1)
    c.setStrokeColorRGB(*inst.CELESTE)
    c.setLineWidth(0.8)
    c.roundRect(x, y_sup - alto, ancho, alto, 5, stroke=1, fill=1)
    pesos = [0.2, 0.18, 0.62]
    cx = x + 12
    for (etiqueta, valor), peso in zip(celdas, pesos):
        c.setFont("Helvetica-Bold", 7)
        c.setFillColorRGB(0.35, 0.35, 0.45)
        c.drawString(cx, y_sup - 16, etiqueta)
        tam = 10
        while tam > 6.5 and c.stringWidth(str(valor), "Helvetica-Bold", tam) > ancho * peso - 14:
            tam -= 0.5
        c.setFont("Helvetica-Bold", tam)
        c.setFillColorRGB(*inst.AZUL)
        c.drawString(cx, y_sup - 32, str(valor))
        cx += ancho * peso
    c.restoreState()


def generar_certificado_pdf(datos: dict, tipo_documento: str, codigo_verificacion: str = None):
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter

    # Extracción de variables
    anio_escolar = datos.get('anio', datetime.now().year)
    nombre_colegio_crudo = str(datos.get('nombre_colegio', 'ESTABLECIMIENTO')).split('(')[0].strip()
    nombre_colegio = nombre_colegio_crudo.upper()
    nombre_alumno = datos.get('nombre_completo', '').upper()
    rut_alumno = datos.get('rut', '').upper()
    curso = datos.get('curso', '').upper()
    domicilio = str(datos.get('domicilio', '')).upper()
    nombre_apoderado = datos.get('nombre_apoderado', '').upper()
    rut_apoderado = datos.get('rut_apoderado', '').upper()
    fecha_nacimiento = datos.get('fecha_nacimiento', '')
    telefono_apoderado = datos.get('telefono_apoderado', '')
    correo_apoderado = datos.get('correo_apoderado', '')
    rbd_colegio = datos.get('rbd_colegio', '')
    colegio_rbd = inst.con_rbd(nombre_colegio, rbd_colegio)
    anticipado = datos.get('certificado_variante') == VARIANTE_MATRICULA_ANTICIPADA
    hoy = datetime.now()
    fecha_str = hoy.strftime('%d/%m/%Y a las %H:%M:%S hrs.')
    fecha_matricula_str = str(datos.get('fecha_matricula', hoy.strftime('%Y-%m-%d')))
    usuario_ejecutor = str(datos.get('usuario_ejecutor', 'Sistema RGM')).upper()

    inst.dibujar_encabezado(c, width, height)

    if tipo_documento == 'COMPROBANTE_INGRESO':
        titulo_pdf = f"COMPROBANTE MATRÍCULA PARA EL AÑO ESCOLAR {anio_escolar}"
        espacio_inicio = 135
        espacio_fin = width - 60
        centro_ajustado = espacio_inicio + ((espacio_fin - espacio_inicio) / 2.0)
        c.setFont("Helvetica-Bold", 15)
        c.setFillColorRGB(0, 0, 0)
        c.drawCentredString(centro_ajustado, height - 62, titulo_pdf)
        c.setFont("Helvetica-Bold", 12.5)
        c.setFillColorRGB(*inst.AZUL)
        c.drawCentredString(centro_ajustado, height - 80, colegio_rbd)

        y_pos = height - 118
        margen_izq = 60
        ancho_tabla = width - 120

        # --- BLOQUE 1: DATOS DEL ESTUDIANTE ---
        _titulo_seccion(c, margen_izq, y_pos, "DATOS DEL ESTUDIANTE")
        y_pos -= 16
        filas_estudiante = [
            ("Nombre completo", nombre_alumno),
            ("RUN/IPE", rut_alumno),
            ("Fecha de nacimiento", fecha_nacimiento),
            (f"Curso {anio_escolar}", curso),
            ("Domicilio", domicilio),
        ]
        y_pos = dibujar_seccion_tabla(c, margen_izq, y_pos, ancho_tabla, filas_estudiante,
                                      negritas={"Nombre completo", "RUN/IPE", f"Curso {anio_escolar}"})
        y_pos -= 16

        # --- BLOQUE 2: DATOS DEL APODERADO ---
        _titulo_seccion(c, margen_izq, y_pos, "DATOS DEL APODERADO")
        y_pos -= 16
        filas_apoderado = [
            ("Nombre completo", nombre_apoderado),
            ("RUN/IPA", rut_apoderado),
            ("Teléfono", telefono_apoderado),
            ("Email", correo_apoderado),
        ]
        y_pos = dibujar_seccion_tabla(c, margen_izq, y_pos, ancho_tabla, filas_apoderado,
                                      negritas={"Nombre completo", "RUN/IPA"})
        y_pos -= 10

        c.setFont("Helvetica-Oblique", 8.5)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        texto_apoderado = "El apoderado(a) ha declarado recibir, conocer y aceptar el proyecto educativo, reglamentos, protocolos y otros documentos oficiales del establecimiento."
        for linea in textwrap.wrap(texto_apoderado, width=110):
            c.drawString(margen_izq, y_pos, linea)
            y_pos -= 11
        y_pos -= 12

        # --- BLOQUE 3: DATOS DEL ESTABLECIMIENTO EDUCATIVO ---
        _titulo_seccion(c, margen_izq, y_pos, "DATOS DEL ESTABLECIMIENTO EDUCATIVO")
        y_pos -= 16
        filas_establecimiento = [
            ("Nombre", nombre_colegio),
            ("RBD", rbd_colegio),
            ("Fecha de matrícula", fecha_matricula_str),
            ("Matriculado por", usuario_ejecutor),
        ]
        y_pos = dibujar_seccion_tabla(c, margen_izq, y_pos, ancho_tabla, filas_establecimiento,
                                      negritas={"Nombre", "RBD", "Fecha de matrícula"})
        y_pos -= 14

        c.setFont("Helvetica", 8.5)
        c.setFillColorRGB(0.3, 0.3, 0.3)
        texto_legal = "Este comprobante es de uso interno y se entrega en conformidad de lo establecido en el artículo 53 inciso 1 del Decreto Exento N° 152 año 2016, del Ministerio de Educación y acredita la matrícula del estudiante individualizado."
        for linea in textwrap.wrap(texto_legal, width=110):
            c.drawString(margen_izq, y_pos, linea)
            y_pos -= 12
        if codigo_verificacion:
            tam_sello = min(inst.TAMANO_SELLO, y_pos - 10 - 162)
            if tam_sello >= 60:
                inst.dibujar_sello_circular(c, width / 2.0, 162, tam_sello)
    else:
        # --- DISEÑO DE CARTA FORMAL (certificado de matrícula, retiros y traslados) ---
        if tipo_documento == 'RETIRO':
            titulo_pdf = "CERTIFICADO DE RETIRO ESCOLAR"
        elif tipo_documento == 'CAMBIO_CURSO':
            titulo_pdf = "COMPROBANTE DE TRASLADO DE CURSO"
        else:
            titulo_pdf = "CERTIFICADO DE MATRÍCULA"

        c.setFont("Helvetica-Bold", 17)
        c.setFillColorRGB(0, 0, 0)
        c.drawCentredString(width / 2.0, height - 124, titulo_pdf)
        c.setFont("Helvetica-Bold", 11.5)
        c.setFillColorRGB(*inst.AZUL)
        c.drawCentredString(width / 2.0, height - 144, colegio_rbd)
        c.setStrokeColorRGB(*inst.ROJO)
        c.setLineWidth(1.5)
        c.line(width / 2.0 - 30, height - 153, width / 2.0 + 30, height - 153)

        alumno = f"{negrita(nombre_alumno)}, RUN {negrita(rut_alumno)}"
        if tipo_documento == 'RETIRO':
            principal = (f"Certifico que el niño (a) / alumno (a): {alumno}, domiciliado en {escape_(domicilio)}, ha sido "
                         f"<b>RETIRADO (A)</b> del curso {negrita(curso)} para el año {negrita(anio_escolar)} del "
                         f"{negrita(colegio_rbd)}; dependiente del Servicio Local de Educación Pública Valparaíso.")
        elif tipo_documento == 'CAMBIO_CURSO':
            principal = (f"Certifico que el niño (a) / alumno (a): {alumno}, domiciliado en {escape_(domicilio)}, ha sido "
                         f"<b>TRASLADADO (A)</b> de curso exitosamente hacia el {negrita(curso)} para el año {negrita(anio_escolar)} del "
                         f"{negrita(colegio_rbd)}; dependiente del Servicio Local de Educación Pública Valparaíso.")
        else:
            if anticipado:
                principal = (f"Certifico que el niño (a) / alumno (a): {alumno}, domiciliado en {escape_(domicilio)}, se encuentra "
                             f"<b>matriculado (a) para el año escolar {escape_(anio_escolar)}</b> en el curso {negrita(curso)} del "
                             f"{negrita(colegio_rbd)}; dependiente del Servicio Local de Educación Pública Valparaíso.")
            else:
                principal = (f"Certifico que el niño (a) / alumno (a): {alumno}, domiciliado en {escape_(domicilio)}, es "
                             f"<b>Alumno (a) Regular</b> matriculado para el año {negrita(anio_escolar)} en el curso {negrita(curso)} del "
                             f"{negrita(colegio_rbd)}; dependiente del Servicio Local de Educación Pública Valparaíso.")

        secundario = (f"Se extiende el presente certificado a petición de la parte interesada, dejando constancia oficial de que el "
                      f"registro se encuentra activo y validado en el sistema del establecimiento a fecha {negrita(fecha_str)}, "
                      f"trámite validado junto al Apoderado (a) titular: {negrita(nombre_apoderado)}, RUN {negrita(rut_apoderado)}, "
                      f"para los fines que estime conveniente.")
        if anticipado and datos.get('alumno_regular_desde'):
            secundario += (f" El certificado de Alumno Regular podrá emitirse desde el inicio del año escolar "
                           f"({escape_(datos['alumno_regular_desde'])}).")
        st = inst.estilo("cuerpo", tam=11.5, interlineado=17, alinear=4)
        y_pos = height - 192
        y_pos = inst.dibujar_parrafo(c, principal, 60, y_pos, width - 120, st) - 16
        y_pos = inst.dibujar_parrafo(c, secundario, 60, y_pos, width - 120, st)

        # Ficha resumen (aprovecha el espacio central) si cabe sobre el sello
        alto_ficha = 44
        y_ficha_sup = y_pos - 26
        if y_ficha_sup - alto_ficha > 350:
            _dibujar_ficha(c, 60, y_ficha_sup, width - 120, alto_ficha, [
                ("CURSO", curso), (f"AÑO ESCOLAR", str(anio_escolar)), ("ESTABLECIMIENTO", colegio_rbd)])

        # Firma de la Dirección: sello circular sobre la línea
        y_linea = 244
        inst.dibujar_sello_circular(c, width / 2.0, y_linea - 6)
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(0.8)
        c.line(width / 2.0 - 110, y_linea, width / 2.0 + 110, y_linea)
        c.setFont("Helvetica-Bold", 10)
        c.setFillColorRGB(0, 0, 0)
        c.drawCentredString(width / 2.0, y_linea - 15, "Dirección")
        tam = 9
        while tam > 6.5 and c.stringWidth(colegio_rbd, "Helvetica-Bold", tam) > width - 140:
            tam -= 0.5
        c.setFont("Helvetica-Bold", tam)
        c.setFillColorRGB(*inst.AZUL)
        c.drawCentredString(width / 2.0, y_linea - 28, colegio_rbd)

    # Pie institucional: logo E02, leyenda legal y, con código, QR + sello de firma electrónica simple
    huella = inst.huella_datos(datos, tipo_documento, codigo_verificacion) if codigo_verificacion else None
    inst.dibujar_pie(c, width, codigo=codigo_verificacion, huella=huella,
                     firmante=f"Dirección - {inst.con_rbd(nombre_colegio_crudo, rbd_colegio)}")
    c.save()
    buffer.seek(0)
    return buffer, titulo_pdf


def escape_(valor) -> str:
    from xml.sax.saxutils import escape
    return escape(str(valor))
