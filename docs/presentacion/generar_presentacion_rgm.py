"""Genera la presentación ejecutiva del RGM Digital (PowerPoint editable).

Uso (desde la raíz del repo):  python docs/presentacion/generar_presentacion_rgm.py
Salida: docs/presentacion/Presentacion_RGM_Digital_SLEP_Valparaiso.pptx
Requiere python-pptx (solo para generar; no es dependencia del sistema).
Los datos citados salen de los steering (.kiro/steering) y del informe del exportador EDE; actualizar aquí si cambian.
"""
import os

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
IMG = os.path.join(RAIZ, "frontend-matriculas", "public", "images")
LOGO_BLANCO = os.path.join(IMG, "logo_slep.png")
LOGO_NEGRO = os.path.join(IMG, "logo-slep.negro.png")
SALIDA = os.path.join(AQUI, "Presentacion_RGM_Digital_SLEP_Valparaiso.pptx")

AZUL = RGBColor(0x25, 0x30, 0x6B)
CELESTE = RGBColor(0x00, 0x6B, 0xB9)
ROJO = RGBColor(0xFF, 0x1D, 0x3D)
GRIS = RGBColor(0x55, 0x5E, 0x6E)
GRIS_CLARO = RGBColor(0xED, 0xF0, 0xF5)
BLANCO = RGBColor(0xFF, 0xFF, 0xFF)
VERDE = RGBColor(0x1E, 0x8E, 0x3E)
AMARILLO = RGBColor(0xB7, 0x79, 0x1F)

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
ANCHO, ALTO = prs.slide_width, prs.slide_height
VACIA = prs.slide_layouts[6]


def franja(s):
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, ANCHO // 2, Inches(0.12))
    r.fill.solid(); r.fill.fore_color.rgb = CELESTE; r.line.fill.background()
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, ANCHO // 2, 0, ANCHO - ANCHO // 2, Inches(0.12))
    r.fill.solid(); r.fill.fore_color.rgb = ROJO; r.line.fill.background()


def texto(s, x, y, w, h, contenido, tam=18, color=GRIS, negrita=False, alinear=PP_ALIGN.LEFT):
    caja = s.shapes.add_textbox(x, y, w, h)
    tf = caja.text_frame
    tf.word_wrap = True
    lineas = contenido if isinstance(contenido, list) else [contenido]
    for i, linea in enumerate(lineas):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = alinear
        partes = linea if isinstance(linea, list) else [(linea, negrita)]
        for t, b in partes:
            run = p.add_run()
            run.text = t
            run.font.size = Pt(tam)
            run.font.bold = b
            run.font.color.rgb = color
            run.font.name = "Calibri"
        p.space_after = Pt(6)
    return caja


def titulo(s, t, sub=None):
    franja(s)
    texto(s, Inches(0.6), Inches(0.35), Inches(11), Inches(0.8), t, 30, AZUL, True)
    if sub:
        texto(s, Inches(0.6), Inches(1.05), Inches(11.5), Inches(0.5), sub, 15, CELESTE)
    if os.path.exists(LOGO_NEGRO):
        s.shapes.add_picture(LOGO_NEGRO, ANCHO - Inches(2.3), Inches(0.35), width=Inches(1.8))
    pie = s.shapes.add_textbox(Inches(0.6), ALTO - Inches(0.45), Inches(12), Inches(0.3))
    p = pie.text_frame.paragraphs[0]
    r = p.add_run(); r.text = "SLEP Valparaíso · Registro General de Matrícula (RGM) Digital · Área de Tecnología e Informática"
    r.font.size = Pt(10); r.font.color.rgb = GRIS


def vinetas(s, items, x=Inches(0.6), y=Inches(1.7), w=Inches(12.1), h=Inches(5), tam=18):
    caja = s.shapes.add_textbox(x, y, w, h)
    tf = caja.text_frame; tf.word_wrap = True
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        nivel = 1 if it.startswith("  ") else 0
        it = it.strip()
        p.level = nivel
        partes = it.split("**")
        r0 = p.add_run(); r0.text = ("•  " if nivel == 0 else "–  "); r0.font.size = Pt(tam - 2 * nivel); r0.font.color.rgb = CELESTE
        for j, parte in enumerate(partes):
            r = p.add_run(); r.text = parte
            r.font.size = Pt(tam - 2 * nivel); r.font.bold = (j % 2 == 1)
            r.font.color.rgb = AZUL if j % 2 == 1 else GRIS
        p.space_after = Pt(8)
    return caja


def tabla(s, filas, x, y, w, anchos, tam=13, alto_fila=Inches(0.42)):
    n_f, n_c = len(filas), len(filas[0])
    t = s.shapes.add_table(n_f, n_c, x, y, w, alto_fila * n_f).table
    for j, a in enumerate(anchos):
        t.columns[j].width = a
    for i, fila in enumerate(filas):
        for j, val in enumerate(fila):
            c = t.cell(i, j)
            c.text = str(val)
            for p in c.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(tam)
                    r.font.bold = (i == 0)
                    r.font.color.rgb = BLANCO if i == 0 else GRIS
            c.fill.solid()
            c.fill.fore_color.rgb = AZUL if i == 0 else (GRIS_CLARO if i % 2 == 0 else BLANCO)
    return t


def tarjeta(s, x, y, w, h, titulo_t, cuerpo, color=CELESTE):
    r = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    r.fill.solid(); r.fill.fore_color.rgb = GRIS_CLARO; r.line.color.rgb = color; r.line.width = Pt(1.5)
    texto(s, x + Inches(0.15), y + Inches(0.1), w - Inches(0.3), Inches(0.5), titulo_t, 16, color, True)
    texto(s, x + Inches(0.15), y + Inches(0.55), w - Inches(0.3), h - Inches(0.6), cuerpo, 12, GRIS)


# 1. Portada
s = prs.slides.add_slide(VACIA)
fondo = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, ANCHO, ALTO)
fondo.fill.solid(); fondo.fill.fore_color.rgb = AZUL; fondo.line.fill.background()
franja(s)
if os.path.exists(LOGO_BLANCO):
    s.shapes.add_picture(LOGO_BLANCO, Inches(0.8), Inches(0.8), height=Inches(1.3))
texto(s, Inches(0.8), Inches(2.6), Inches(11.5), Inches(1.2), "RGM Digital", 54, BLANCO, True)
texto(s, Inches(0.8), Inches(3.7), Inches(11.5), Inches(1), "Registro General de Matrícula y núcleo de gestión escolar del SLEP Valparaíso", 24, BLANCO)
texto(s, Inches(0.8), Inches(4.7), Inches(11.5), Inches(1.2),
      ["Cumplimiento normativo · Estándar de Datos para la Educación (CEDS) · Interoperabilidad con SIGE",
       "Marcha blanca: Liceo Bicentenario Marítimo de Valparaíso (RBD 1520)"], 16, RGBColor(0xC9, 0xD8, 0xF0))
texto(s, Inches(0.8), Inches(6.5), Inches(11.5), Inches(0.5), "Área de Tecnología e Informática · Diciembre 2026", 13, RGBColor(0xC9, 0xD8, 0xF0))

# 2. El problema
s = prs.slides.add_slide(VACIA)
titulo(s, "El problema que resolvemos", "El dato nace en el colegio, pero hoy no hay control de su calidad ni trazabilidad")
vinetas(s, [
    "La matrícula se registra en **SIGE**, pero no existe un registro único, trazable y firmado en el SLEP.",
    "Los datos de domicilio, apoderados y contacto llegan **incompletos o desactualizados**.",
    "Los colegios duplican trabajo: planillas, papel y digitación en SIGE.",
    "La normativa exige un **Registro de Matrícula** con contenido mínimo, correlativo y auditoría de cada cambio.",
    "**Nuestra tesis:** mejorar la calidad del dato en el origen, en el acto de matrícula y con el apoderado presente; sin duplicar SIGE, alimentándolo.",
])

# 3. Marco normativo
s = prs.slides.add_slide(VACIA)
titulo(s, "Marco normativo en que se enmarca el sistema", "El sistema se rige por estas normas; la validación jurídica final corresponde al área jurídica del SLEP")
tabla(s, [
    ["Norma", "Qué exige / habilita", "Cómo lo aborda el RGM"],
    ["DS 315/2010 Mineduc y Res. Ex. 0030/2021 Supereduc (mod. Res. Ex. 0432/2023)", "Registro de matrícula, digital permitido, contenido mínimo, correlativo, trazabilidad", "Libro de Matrícula digital, correlativo por nivel, auditoría inmutable"],
    ["Ord. N° 1355/2023 Supereduc", "Especificaciones de registros formales en formato digital", "Registros con metadatos, respaldo y exportación"],
    ["Res. Ex. 3.335/2020 (mod. Res. Ex. 917/2021) Subsecretaría", "Estándar de Datos para la Educación (EDE, basado en CEDS)", "Exportador EDE validado con el contenedor oficial"],
    ["Ley 21.180 Transformación Digital del Estado", "Procedimientos y expedientes electrónicos", "Trámite digital con SIMPLE y Clave Única; gestión documental"],
    ["Ley 19.799 y Decreto 10/2023 SEGPRES", "Documento y firma electrónica; norma técnica de documentos y expedientes", "Firma electrónica simple, folio, huella, verificador público con QR"],
    ["Ley 19.880", "Bases del procedimiento administrativo", "Actas y memorándum con flujo, estados y bitácora"],
    ["Ley 19.628 y Ley 21.719", "Protección de datos personales (datos de menores)", "Aviso de privacidad, mínimo necesario, control de acceso por colegio y curso"],
], Inches(0.6), Inches(1.65), Inches(12.1), [Inches(3.9), Inches(4.0), Inches(4.2)], tam=11, alto_fila=Inches(0.6))

# 4. Estándares técnicos
s = prs.slides.add_slide(VACIA)
titulo(s, "Estándares técnicos del Ministerio", "Datos interoperables desde el diseño")
tarjeta(s, Inches(0.6), Inches(1.7), Inches(3.9), Inches(4.6), "EDE / CEDS",
        ["Exportador al Estándar de Datos para la Educación (modelo CEDS).",
         "Validado con el contenedor oficial del Ministerio (DockerEdeCode).",
         "Piloto RBD 1520, año 2026: 72 reglas aprobadas, 14 rechazadas y 13 sin datos.",
         "Las rechazadas corresponden a datos que aún no captura el colegio (p. ej. comuna del apoderado, documentos de alumnos nuevos); el sistema ya los pide."])
tarjeta(s, Inches(4.7), Inches(1.7), Inches(3.9), Inches(4.6), "Interoperabilidad SIGE",
        ["Cliente del web service SIGE listo (especificación Mineduc 2017).",
         "Operaciones: autenticación (semilla), validación de alumnos, tipos de enseñanza, cursos y asistencia diaria.",
         "Probado con respuestas simuladas; se activa al recibir las credenciales del convenio."], CELESTE)
tarjeta(s, Inches(8.8), Inches(1.7), Inches(3.9), Inches(4.6), "Plataformas del Estado",
        ["SIMPLE + Clave Única para la firma del apoderado.",
         "Verificador OTP del Mineduc para la firma docente.",
         "Catálogos oficiales SIGE: tipos de enseñanza, grados y 9.504 asignaturas.",
         "Calendario escolar regional (REX SEREMI 2026 y 2027)."], ROJO)

# 5. Qué es un sistema de gestión escolar: módulos
s = prs.slides.add_slide(VACIA)
titulo(s, "Módulos del sistema", "Un sistema de gestión escolar, con el foco en matrícula")
tabla(s, [
    ["Módulo", "Contenido", "Estado"],
    ["Admisión Escolar (matrícula)", "Pre-matrícula y renovación, alumno nuevo, traslados, retiros, anulación, sobrecupo, Libro de Matrícula", "Marcha blanca 1520"],
    ["Estudiantes", "Ficha EDE, apoderados, padre y madre, salud, domicilio georreferenciable, calificaciones históricas", "Operativo"],
    ["Firma del apoderado", "SIMPLE + Clave Única: religión, Reglamento Interno, entrevistas, uso de imagen", "Operativo"],
    ["Libro de clases", "Calendario escolar, cursos, asistencia diaria con firma OTP, grilla mensual formato SIGE", "Operativo"],
    ["Gestión documental", "Actas, memorándum, firma electrónica simple, verificador público con QR", "Operativo"],
    ["Oferta educativa", "Reconocimiento oficial, capacidad, cupos y vacantes por curso", "Operativo"],
    ["Panel y asistencia", "Indicadores, semáforo de calidad del dato, asistencia y riesgo", "Operativo"],
    ["Usuarios y perfiles", "Perfiles por colegio y curso, UATP, Planificación, auditoría completa", "Operativo"],
    ["Integración SIGE", "Web service de interoperabilidad", "Listo, espera convenio"],
], Inches(0.6), Inches(1.65), Inches(12.1), [Inches(2.9), Inches(7.0), Inches(2.2)], tam=12, alto_fila=Inches(0.48))

# 6. Flujo de matrícula
s = prs.slides.add_slide(VACIA)
titulo(s, "Flujo de matrícula 2027", "Del funcionario al apoderado, con firma electrónica")
pasos = [("1", "Pre-matrícula", "El sistema crea la renovación 2027 de cada alumno vigente (promoción calculada)."),
         ("2", "Confirmar", "El funcionario revisa con el apoderado domicilio, contactos y apoderados."),
         ("3", "Invitación", "El apoderado recibe el enlace y QR al trámite SIMPLE (correo institucional)."),
         ("4", "Firma", "Ingresa con Clave Única y firma: religión, Reglamento Interno, entrevistas e imagen."),
         ("5", "Firmada", "El estado cambia solo; queda el comprobante con código y QR verificable.")]
x = Inches(0.5)
for n, t, d in pasos:
    c = s.shapes.add_shape(MSO_SHAPE.OVAL, x + Inches(0.85), Inches(1.9), Inches(0.8), Inches(0.8))
    c.fill.solid(); c.fill.fore_color.rgb = AZUL; c.line.fill.background()
    tf = c.text_frame; tf.paragraphs[0].alignment = PP_ALIGN.CENTER
    r = tf.paragraphs[0].add_run(); r.text = n; r.font.size = Pt(24); r.font.bold = True; r.font.color.rgb = BLANCO
    texto(s, x, Inches(2.9), Inches(2.5), Inches(0.5), t, 18, AZUL, True, PP_ALIGN.CENTER)
    texto(s, x, Inches(3.45), Inches(2.5), Inches(2), d, 13, GRIS, False, PP_ALIGN.CENTER)
    x += Inches(2.5)
texto(s, Inches(0.6), Inches(5.6), Inches(12), Inches(1),
      [[("Alumno nuevo: ", True), ("wizard «Matricular estudiante» con validación de RUN, ficha EDE, documentos por caso y verificación de cupos y reconocimiento oficial.", False)],
       [("Sin Clave Única: ", True), ("alternativa de firma en papel con respaldo escaneado (en definición con jurídica).", False)]], 14, GRIS)

# 7. Seguridad y protección de datos
s = prs.slides.add_slide(VACIA)
titulo(s, "Seguridad y protección de datos", "Datos de menores: mínimo necesario y acceso acotado")
vinetas(s, [
    "Ingreso con **cuenta Google institucional** (@slepvalparaiso.cl) y aviso de privacidad con registro de aceptación.",
    "**Perfiles por colegio y por curso**: cada funcionario ve solo lo que le corresponde; el nivel central ve en lectura.",
    "**Auditoría inmutable**: cada creación, cambio o borrado queda con usuario, fecha, IP y origen.",
    "Firma docente con **OTP del Mineduc**; firma del apoderado con **Clave Única** (SIMPLE).",
    "Documentos con **folio, huella SHA-256 y verificador público** que no expone datos personales.",
    "Documentos sensibles visibles solo para su cadena de distribución; nada se borra, se anula con motivo.",
])

# 8. Plan de pruebas SIGE
s = prs.slides.add_slide(VACIA)
titulo(s, "Interoperabilidad SIGE: listos para la aprobación técnica", "Convenio en trámite en SECREDUC; tras formalizarlo hay 5 días hábiles de pruebas")
tabla(s, [
    ["#", "Ítem exigido por Mineduc", "Estado en el RGM"],
    ["1", "Autenticación (semilla con Cliente ID, Convenio ID y Token)", "Cliente listo; renovación automática de semilla"],
    ["2", "Validación de alumnos (ValidaAlumnoSige)", "Listo; validación en lote con informe de diferencias"],
    ["3", "Ingreso de tipos de enseñanza", "Listo; requiere N° y fecha de resolución del colegio"],
    ["4", "Ingreso de cursos", "Listo; requiere jornada y RUN del profesor jefe por curso"],
    ["5", "Ingreso de asistencia diaria y reporte de envío", "Listo; envía la asistencia registrada y firmada en el sistema"],
], Inches(0.6), Inches(1.7), Inches(12.1), [Inches(0.6), Inches(6.0), Inches(5.5)], tam=14, alto_fila=Inches(0.55))
texto(s, Inches(0.6), Inches(5.3), Inches(12), Inches(1.2),
      [[("Preparación pendiente: ", True), ("solicitar a interoperabilidad@mineduc.cl el WSDL vigente; completar jornada y profesor jefe de los cursos del colegio piloto; tener a mano las resoluciones de tipos de enseñanza.", False)]], 14, GRIS)

# 9. Marcha blanca
s = prs.slides.add_slide(VACIA)
titulo(s, "Marcha blanca: Liceo Bicentenario Marítimo (RBD 1520)", "Foco en el módulo de matrícula")
vinetas(s, [
    "**469 pre-matrículas 2027** generadas («Por renovar») y 139 egresados.",
    "Accesos: Director/a y equipo de matriculadores del establecimiento.",
    "Firma del apoderado en SIMPLE (trámite 59), probada de punta a punta con Clave Única.",
    "Ayuda dentro del sistema: guía rápida, manuales y presentación.",
    "Soporte: **tecnologia@slepvalparaiso.cl**; seguimiento diario los primeros días.",
    "Siguiente: escalar por fases al resto de los establecimientos.",
])

# 10. Demo
s = prs.slides.add_slide(VACIA)
titulo(s, "Demostración", "Dos casos reales del proceso")
tarjeta(s, Inches(0.6), Inches(1.8), Inches(5.9), Inches(4.4), "Caso 1: continuidad (renovación)",
        ["Admisión Escolar 2027 > alumno «Por renovar».",
         "Confirmar renovación con el apoderado: domicilio, apoderados, contacto.",
         "Enviar a firma: QR y correo con el enlace al trámite SIMPLE.",
         "El apoderado firma con Clave Única; el estado pasa a «Firmada».",
         "Certificado con código y QR, validado en /verificar."])
tarjeta(s, Inches(6.8), Inches(1.8), Inches(5.9), Inches(4.4), "Caso 2: alumno nuevo",
        ["«Matricular estudiante»: búsqueda por RUN.",
         "Ficha del estudiante y apoderados (validación de RUN y teléfono).",
         "Curso con verificación de cupos y reconocimiento oficial.",
         "Respaldos: documentos según el caso (sobrecupo, traslado, IPE).",
         "Confirmación y firma; aviso al colegio de origen si había matrícula vigente."], ROJO)

# 11. Próximos pasos
s = prs.slides.add_slide(VACIA)
titulo(s, "Próximos pasos")
vinetas(s, [
    "Formalizar el **convenio de interoperabilidad** y ejecutar las pruebas SIGE en 5 días hábiles.",
    "Revisión del **área jurídica**: texto de privacidad y validez de la firma electrónica simple por tipo de documento.",
    "Escalar la matrícula a los demás establecimientos con capacitación de directores y UATP.",
    "Expediente electrónico del estudiante (norma técnica de expedientes).",
    "Caracterización del establecimiento: equipo directivo, docentes, asistentes e infraestructura.",
    "Portal para apoderados (asistencia, notas, certificados).",
])

prs.save(SALIDA)
print(SALIDA)
