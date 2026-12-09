"""Genera la presentación de capacitación y demo de la matrícula 2027 (PowerPoint editable).

Uso (desde la raíz del repo):  python docs/presentacion/generar_presentacion_demo.py
Salida: docs/presentacion/Presentacion_Demo_Matricula_2027.pptx
No toca Presentacion_RGM_Digital_SLEP_Valparaiso.pptx. Cada diapositiva lleva el guion en las notas.
Los pasos salen de los manuales (docs/manual_directores y docs/guia_marcha_blanca).
"""
import os

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
IMG = os.path.join(RAIZ, "frontend-matriculas", "public", "images")
LOGO_BLANCO = os.path.join(IMG, "logo_slep.png")
LOGO_NEGRO = os.path.join(IMG, "logo-slep.negro.png")
SALIDA = os.path.join(AQUI, "Presentacion_Demo_Matricula_2027.pptx")

AZUL = RGBColor(0x25, 0x30, 0x6B)
CELESTE = RGBColor(0x00, 0x6B, 0xB9)
ROJO = RGBColor(0xFF, 0x1D, 0x3D)
GRIS = RGBColor(0x55, 0x5E, 0x6E)
GRIS_CLARO = RGBColor(0xED, 0xF0, 0xF5)
BLANCO = RGBColor(0xFF, 0xFF, 0xFF)
CLARO = RGBColor(0xC9, 0xD8, 0xF0)

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
ANCHO, ALTO = prs.slide_width, prs.slide_height
VACIA = prs.slide_layouts[6]


def franja(s):
    for x, w, c in ((0, ANCHO // 2, CELESTE), (ANCHO // 2, ANCHO - ANCHO // 2, ROJO)):
        r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, 0, w, Inches(0.12))
        r.fill.solid(); r.fill.fore_color.rgb = c; r.line.fill.background()


def texto(s, x, y, w, h, contenido, tam=18, color=GRIS, negrita=False):
    tf = s.shapes.add_textbox(x, y, w, h).text_frame
    tf.word_wrap = True
    for i, linea in enumerate(contenido if isinstance(contenido, list) else [contenido]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        r = p.add_run(); r.text = linea
        r.font.size = Pt(tam); r.font.bold = negrita; r.font.color.rgb = color; r.font.name = "Calibri"
        p.space_after = Pt(6)


def titulo(s, t, sub=None, etiqueta=None):
    franja(s)
    texto(s, Inches(0.6), Inches(0.35), Inches(10.5), Inches(0.8), t, 30, AZUL, True)
    if sub:
        texto(s, Inches(0.6), Inches(1.05), Inches(11.5), Inches(0.5), sub, 15, CELESTE)
    if etiqueta:
        r = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(10.9), Inches(1.1), Inches(1.9), Inches(0.4))
        r.fill.solid(); r.fill.fore_color.rgb = ROJO; r.line.fill.background()
        tf = r.text_frame; tf.paragraphs[0].alignment = PP_ALIGN.CENTER
        run = tf.paragraphs[0].add_run(); run.text = etiqueta
        run.font.size = Pt(14); run.font.bold = True; run.font.color.rgb = BLANCO
    if os.path.exists(LOGO_NEGRO):
        s.shapes.add_picture(LOGO_NEGRO, ANCHO - Inches(2.3), Inches(0.35), width=Inches(1.8))
    texto(s, Inches(0.6), ALTO - Inches(0.45), Inches(12), Inches(0.3),
          "SLEP Valparaíso · Registro General de Matrícula · Capacitación y demo 2027", 10)


def vinetas(s, items, y=Inches(1.7), tam=20, numerar=False):
    tf = s.shapes.add_textbox(Inches(0.6), y, Inches(12.1), Inches(5)).text_frame
    tf.word_wrap = True
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        r0 = p.add_run(); r0.text = f"{i + 1}.  " if numerar else "•  "
        r0.font.size = Pt(tam); r0.font.color.rgb = CELESTE; r0.font.bold = True
        for j, parte in enumerate(it.split("**")):
            r = p.add_run(); r.text = parte
            r.font.size = Pt(tam); r.font.bold = (j % 2 == 1)
            r.font.color.rgb = AZUL if j % 2 == 1 else GRIS
        p.space_after = Pt(10)


def tabla(s, filas, anchos, y=Inches(1.8), tam=15):
    t = s.shapes.add_table(len(filas), len(filas[0]), Inches(0.6), y, sum(anchos), Inches(0.5) * len(filas)).table
    for j, a in enumerate(anchos):
        t.columns[j].width = a
    for i, fila in enumerate(filas):
        for j, val in enumerate(fila):
            c = t.cell(i, j); c.text = val
            for p in c.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(tam); r.font.bold = (i == 0)
                    r.font.color.rgb = BLANCO if i == 0 else GRIS
            c.fill.solid()
            c.fill.fore_color.rgb = AZUL if i == 0 else (GRIS_CLARO if i % 2 == 0 else BLANCO)


def nueva(t, sub, guion, etiqueta=None):
    s = prs.slides.add_slide(VACIA)
    titulo(s, t, sub, etiqueta)
    s.notes_slide.notes_text_frame.text = guion
    return s


# 1. Portada
s = prs.slides.add_slide(VACIA)
f = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, ANCHO, ALTO)
f.fill.solid(); f.fill.fore_color.rgb = AZUL; f.line.fill.background()
franja(s)
if os.path.exists(LOGO_BLANCO):
    s.shapes.add_picture(LOGO_BLANCO, Inches(0.8), Inches(0.8), height=Inches(1.3))
texto(s, Inches(0.8), Inches(2.6), Inches(11.5), Inches(1.2), "Matrícula 2027", 54, BLANCO, True)
texto(s, Inches(0.8), Inches(3.7), Inches(11.5), Inches(1), "Capacitación y demo: matrícula de continuidad, matrícula nueva y firma con Clave Única", 24, BLANCO)
texto(s, Inches(0.8), Inches(5.0), Inches(11.5), Inches(0.6), "Sistema de Gestión Educativa · Registro General de Matrícula", 16, CLARO)
texto(s, Inches(0.8), Inches(6.5), Inches(11.5), Inches(0.5), "SLEP Valparaíso · Área de Tecnología e Informática · Diciembre 2026", 13, CLARO)
s.notes_slide.notes_text_frame.text = (
    "Bienvenida. Hoy vemos en vivo cómo se matricula en 2027: un alumno que continúa, uno nuevo, y cómo firma el apoderado. "
    "Duración sugerida: 45 a 60 minutos con las tres demos. Tengan a mano el manual de directores y la guía rápida.")

# 2
s = nueva("Qué es el sistema y para qué sirve", "Registro de Matrícula digital del SLEP Valparaíso",
    "El sistema es el Registro General de Matrícula digital que autoriza la Resolución Exenta 0030 de 2021 de la Superintendencia de Educación. "
    "Su idea central: mejorar la calidad del dato en el origen, en el momento de matricular y con el apoderado presente. "
    "Los datos quedan con trazabilidad: cada cambio guarda quién lo hizo y cuándo. No reemplaza a SIGE: mejora la fuente que lo alimenta. "
    "La firma del apoderado se hace con Clave Única, sin papel.")
vinetas(s, [
    "Es el **Registro General de Matrícula digital** (Res. Ex. 0030/2021, Superintendencia de Educación).",
    "Busca **calidad del dato en el origen**: se captura al matricular, con el apoderado presente.",
    "Cada cambio queda con **quién y cuándo** (trazabilidad).",
    "El apoderado firma con **Clave Única**, sin papel.",
    "Alimenta a SIGE: no lo duplica.",
])

# 3
s = nueva("Perfiles: quién hace qué", "Cada persona ve y hace solo lo que le corresponde",
    "Explique los perfiles de colegio. El Director/a confirma la estructura del año, activa el proceso y es quien matricula cuando el curso está lleno. "
    "El Matriculador crea y confirma matrículas. El Profesor jefe trabaja solo con sus cursos. El Visualizador solo consulta. "
    "A nivel central: UATP gestiona los accesos de colegio y carga la lista SAE; Admisión SLEP opera en cualquier colegio; TI administra todo. "
    "Si alguien necesita acceso para su equipo, el Director/a lo pide desde 'Solicitar acceso para mi equipo'.")
tabla(s, [
    ["Perfil", "Qué hace"],
    ["Director/a", "Confirma cursos y cupos, activa el proceso, carga SAE, anula, matricula curso lleno"],
    ["Matriculador", "Crea matrículas y confirma renovaciones; en curso lleno pide al Director/a"],
    ["Profesor jefe", "Trabaja solo con los cursos que se le asignan"],
    ["Visualizador del colegio", "Solo consulta"],
    ["UATP / Admisión SLEP / TI", "Nivel central: accesos, lista SAE y apoyo a los colegios"],
], [Inches(3.4), Inches(8.7)])

# 4
s = nueva("Proceso anual 2027: cinco pasos antes de matricular", "El Director/a prepara el año; después se matricula",
    "Antes de matricular, el Director/a usa el asistente 'Proceso de matrícula 2027', de 5 pasos. Lo esencial: "
    "1) Confirmar cursos y cupos: el sistema trae la estructura del año anterior, se agregan o quitan cursos y se confirma. "
    "2) Lista SAE: se sube el archivo del Sistema de Admisión Escolar, o se declara que no aplica con un motivo. "
    "3) Régimen del calendario: se registra en Calendario y el asistente vuelve solo; es obligatorio para activar. 4) Reconocimiento oficial: opcional. 5) Revisión y activar el proceso. Los avisos rojos de déficit de cupos no impiden confirmar; solo bloquea un curso con cupos sobre su capacidad. "
    "Los pendientes llegan como avisos en la campana, con un enlace al paso que falta. Cuando el proceso está activo, solo se puede matricular en los cursos confirmados.")
vinetas(s, [
    "**1. Confirmar cursos y cupos:** el sistema precarga el año anterior; el Director/a agrega, quita y confirma.",
    "**2. Lista SAE:** subir el archivo del SAE, o declarar que no aplica con un motivo.",
    "**3. Régimen del calendario** (obligatorio; se guarda en Calendario y vuelve al asistente).",
    "**4. Reconocimiento oficial** (opcional).",
    "**5. Revisión y activar el proceso 2027.**",
    "Los pendientes llegan a la **campana** con enlace al paso que falta.",
    "Con el proceso activo, solo se matricula en **cursos confirmados**.",
], numerar=False)

# 5
s = nueva("Demo 1: matrícula de continuidad", "Confirmar renovación, paso a paso",
    "DEMO EN VIVO. Alumno que ya está en el colegio y tiene pre-matrícula 2027 'Por renovar'. "
    "1) Entrar a Admisión Escolar y elegir año 2027. 2) En la fila del alumno, botón 'Confirmar renovación'. "
    "3) Con el apoderado presente, corregir domicilio del alumno, apoderado titular y apoderado suplente; teléfonos y RUT se validan. "
    "Si la lista SAE dice 'Se va', el sistema bloquea y explica el motivo. "
    "4) Pulsar 'Confirmar y Enviar a Firma': la fila queda 'Pendiente firma' y se abre el QR de SIMPLE. "
    "5) El apoderado firma (siguiente demo) o se usa la firma manual. 6) La fila pasa sola a 'Firmada' y aparece 'Emitir documento'. "
    "Muestre el indicador de avance Domicilio, Apoderado, Firma.", "DEMO 1")
vinetas(s, [
    "Admisión Escolar, año **2027**.",
    "Fila «Por renovar»: botón **Confirmar renovación**.",
    "Con el apoderado presente: **domicilio, titular y suplente**.",
    "Revisar autorizaciones. Si el SAE dice «Se va», el sistema **bloquea**.",
    "**Confirmar y Enviar a Firma**: queda «Pendiente firma» y se abre el QR.",
    "Cuando firma, la fila pasa a **«Firmada»**.",
], numerar=True, tam=19)

# 6
s = nueva("Demo 2: matrícula nueva", "Matricular estudiante: asistente de 5 pasos",
    "DEMO EN VIVO. Alumno que no tiene pre-matrícula. Menú Admisión Escolar, 'Matricular estudiante'. "
    "Paso 1: buscar por RUN, IPE o nombre en todo el RGM; al buscar, el sistema consulta la lista SAE y avisa si no corresponde matricular (no postuló o se va). "
    "Paso 2: situación del alumno; si viene de otro colegio, el traslado es automático. "
    "Paso 3: colegio, plan, AÑO ESCOLAR y curso. El año propuesto es 2027; si alguien elige 2026 aparece un modal de alerta. "
    "Si el curso está lleno, el Matriculador no avanza (aviso rojo): lo debe hacer el Director/a. "
    "Paso 4: respaldos; si es sobrecupo, resolución en PDF. "
    "Paso 5: elegir 'Envío digital (Clave Única)' y pulsar 'Registrar y enviar a firma': se muestra el QR de SIMPLE y el RUT del alumno.", "DEMO 2")
vinetas(s, [
    "**1. Buscar** por RUN, IPE o nombre. El sistema **evalúa el SAE** al buscar.",
    "**2. Situación:** ficha y procedencia; el traslado es automático.",
    "**3. Datos y curso:** año **2027**, curso del selector, avisos de oferta. Curso lleno: lo hace el Director/a.",
    "**4. Respaldos:** documentos; resolución en PDF si hay sobrecupo.",
    "**5. Confirmar:** «Envío digital (Clave Única)» → «Registrar y enviar a firma» → **QR**.",
], tam=19)

# 7
s = nueva("Demo 3: firma del apoderado con Clave Única", "En SIMPLE, trámite 59, desde el celular",
    "DEMO EN VIVO con un celular. El apoderado escanea el QR (o abre el enlace). Entra con su Clave Única. "
    "En el formulario escribe el RUT del estudiante y el año, a mano: SIMPLE no los precarga. "
    "SIMPLE reconoce si quien firma es el titular o el suplente. Responde religión, aceptación del Reglamento Interno y acta de compromiso, entrevistas y uso de imagen, y firma. "
    "SIMPLE le envía copia por correo y la matrícula pasa sola a 'Firmada'; refresque la grilla para mostrarlo. "
    "Si se cerró la ventana del QR: menú de la fila, 'Ver QR / enlace de firma', o reenviar la invitación al correo. "
    "ADVERTENCIA PARA EL PRESENTADOR: en una matrícula NUEVA con firma digital el estado queda 'Pendiente Firma' y puede que el botón 'Emitir documento' no aparezca tras firmar "
    "(solo se muestra con estado Activa). Para la demo del certificado use una matrícula de continuidad firmada, o una firma manual, hasta que se corrija.", "DEMO 3")
vinetas(s, [
    "El apoderado **escanea el QR** con su celular.",
    "Entra con su **Clave Única**.",
    "Escribe el **RUT del estudiante y el año**.",
    "Responde religión, Reglamento Interno y acta, entrevistas e imagen, y **firma**.",
    "Recibe copia por correo y la matrícula pasa sola a **«Firmada»**.",
    "¿Se cerró el QR? Menú de la fila → **Ver QR / enlace de firma**.",
], numerar=True, tam=19)

# 8
s = nueva("Plan B: firma manual en papel", "Si la Clave Única se bloquea, SIMPLE cae o no hay Clave Única",
    "Use este plan cuando el apoderado no puede firmar en SIMPLE. Botón 'Firma manual (papel)' en el menú de la fila o en la ventana 'Falta la firma'. "
    "1) Descargar la ficha para firmar (PDF con las 4 autorizaciones y líneas de firma). "
    "2) El apoderado marca las casillas y firma delante del funcionario; se escanea (PDF, JPG o PNG, máximo 5 MB). "
    "3) 'Ya tengo la ficha firmada'. 4) Transcribir religión, Reglamento Interno y acta, entrevistas e imagen. "
    "5) Subir el escaneo y marcar la declaración 'el apoderado estuvo presente y firmó en mi presencia'. "
    "6) 'Registrar firma manual': queda 'Firmada (papel)' con enlace para ver el escaneo, y una matrícula nueva en Pendiente Firma pasa a Activa. "
    "Nunca a distancia: el apoderado debe estar presente.")
vinetas(s, [
    "Botón **Firma manual (papel)** en el menú de la fila.",
    "**Descargar ficha** para firmar y firmar delante del funcionario.",
    "Escanear la ficha (PDF, JPG o PNG, **máximo 5 MB**).",
    "Transcribir las 4 respuestas, subir el escaneo y marcar la **declaración**.",
    "Queda **«Firmada (papel)»** y la matrícula pasa a «Activa».",
    "Solo con el apoderado **presente**, nunca a distancia.",
], tam=19)

# 9
s = nueva("Emitir el certificado y verificarlo por QR", "Documento con código RGM-XXXX-XXXX-XXXX",
    "DEMO EN VIVO. 1) 'Emitir documento' en la fila; solo aparece con la matrícula Activa y sin renovación pendiente. "
    "2) Lea el recuadro de color: verde, 'Alumno Regular'; amarillo, 'Certificado de matrícula' sin la condición de regular (antes del inicio de clases); rojo, emisión bloqueada. "
    "3) 'Ver PDF' o 'Descargar PDF'. 4) Envío por correo: al apoderado titular y/o a otro correo, máximo 3 destinatarios. "
    "5) El PDF lleva sello de firma electrónica simple, RBD, código y QR. Escanee el QR o entre a /verificar sin iniciar sesión: muestra tipo, colegio, fecha y si está vigente o anulado. "
    "Una matrícula anulada deja sus certificados como anulados.")
vinetas(s, [
    "**Emitir documento** en la fila (matrícula «Activa», sin renovación pendiente).",
    "Verde: **Alumno Regular**. Amarillo: **certificado de matrícula**. Rojo: **bloqueado**.",
    "**Ver o descargar PDF**; enviar por correo (**máximo 3 destinatarios**).",
    "El PDF lleva **sello, RBD, código y QR**.",
    "Verificación pública, sin sesión: **/verificar**.",
])

# 10
s = nueva("Errores frecuentes y cómo evitarlos", "Cuatro situaciones que ya ocurrieron",
    "Repase cada fila. Año: el wizard propone 2027; si se elige 2026 aparece el modal '¿Matricular en 2026?' con 'Cambiar a 2027' o 'Sí, matricular en 2026'; confirmar 2026 cierra como traslado la matrícula del colegio de origen. "
    "Curso: use el curso que muestra el selector y verifique antes de guardar; si el curso no está en la estructura confirmada, el servidor lo rechaza. "
    "SAE: si el alumno figura 'Se va' o no postuló, el sistema bloquea y el mensaje sirve para explicar al apoderado; el Director/a puede autorizar una excepción con motivo, y el Matriculador la solicita. "
    "Curso lleno: el Matriculador no avanza; lo resuelve el Director/a.")
tabla(s, [
    ["Situación", "Cómo evitarla"],
    ["Matrícula en año 2026 en vez de 2027", "Revisar el año en el paso 3; si aparece el modal, elegir «Cambiar a 2027»"],
    ["Curso equivocado", "Confirmar el curso que muestra el selector antes de guardar"],
    ["Alumno «se va» o no postuló en el SAE", "Explicar el motivo al apoderado; excepción solo vía Director/a"],
    ["Curso lleno", "El Matriculador avisa al Director/a; él matricula sobre capacidad con resolución"],
], [Inches(4.6), Inches(7.5)], tam=16)

# 11
s = nueva("Dónde pedir ayuda", "Material y soporte a un clic",
    "Muestre /ayuda: allí están los manuales en PDF (directores, UATP y guía rápida) y el glosario. "
    "En pantalla, los términos con ayuda contextual muestran una explicación al pasar el cursor o tocar. "
    "Para problemas que no se resuelven con el manual, escribir a tecnologia@slepvalparaiso.cl indicando colegio, RUN del alumno afectado por un canal seguro y una captura de pantalla.")
vinetas(s, [
    "**Ayuda y manuales:** `/ayuda` (manual de directores, UATP, guía rápida).",
    "**Glosario:** `/ayuda/glosario`, con búsqueda; ayuda contextual en pantalla.",
    "**Soporte:** tecnologia@slepvalparaiso.cl",
    "Incluir colegio, curso y una captura de pantalla.",
])

# 12 cierre
s = prs.slides.add_slide(VACIA)
f = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, ANCHO, ALTO)
f.fill.solid(); f.fill.fore_color.rgb = AZUL; f.line.fill.background()
franja(s)
if os.path.exists(LOGO_BLANCO):
    s.shapes.add_picture(LOGO_BLANCO, Inches(0.8), Inches(0.8), height=Inches(1.3))
texto(s, Inches(0.8), Inches(2.6), Inches(11.5), Inches(1.2), "Gracias", 54, BLANCO, True)
texto(s, Inches(0.8), Inches(3.8), Inches(11.5), Inches(1.6),
      ["Continuidad, matrícula nueva y firma con Clave Única", "Preguntas y práctica con casos reales"], 24, BLANCO)
texto(s, Inches(0.8), Inches(6.3), Inches(11.5), Inches(0.5), "tecnologia@slepvalparaiso.cl · /ayuda", 14, CLARO)
s.notes_slide.notes_text_frame.text = (
    "Cierre. Recuerde los cinco pasos del Director/a (cursos y cupos, SAE, régimen del calendario, reconocimiento opcional, revisión y activar), el plan B en papel y dónde pedir ayuda. "
    "Abra la ronda de preguntas y deje que cada colegio practique con un caso real.")

prs.save(SALIDA)
print("Generado:", SALIDA)