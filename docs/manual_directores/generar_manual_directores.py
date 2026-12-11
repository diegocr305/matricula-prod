"""Genera el PDF «Manual para Directores/as y Profesores jefes: Libro de clases».

Uso (desde la raíz del repo):  python docs/manual_directores/generar_manual_directores.py
Salida: docs/manual_directores/Manual_Directores_Libro_de_Clases_RGM.pdf
El contenido describe las pantallas tal como están implementadas (ver .kiro/steering/21-nucleo-academico.md
y 20-usuarios-y-alcance.md; frontend features/academico, CalificacionesAlumno.tsx, PanelReducido.tsx;
backend reglas_asistencia.py y calendario_escolar.py). Si cambia una pantalla o regla, actualizar aquí.
Nota: Helvetica no tiene los glifos «⋯» ni «→»; usar «…» y «>». No usar puntos suspensivos medios ni flechas en los textos nuevos.
Capítulos 7 y 8: ver steering 21 (suspensión de clases en trámite) y 23 (oferta educativa).
"""
import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
LOGO = os.path.join(RAIZ, "frontend-matriculas", "public", "images", "logo-slep.negro.png")
SALIDA = os.path.join(AQUI, "Manual_Directores_Libro_de_Clases_RGM.pdf")

AZUL, CELESTE, ROJO, GRIS = colors.HexColor("#25306B"), colors.HexColor("#006BB9"), colors.HexColor("#FF1D3D"), colors.HexColor("#EDF0F5")

base = getSampleStyleSheet()
E = {
    "titulo": ParagraphStyle("t", parent=base["Title"], textColor=AZUL, fontSize=22, leading=27),
    "sub": ParagraphStyle("s", parent=base["Normal"], textColor=CELESTE, fontSize=13, alignment=TA_CENTER, leading=17),
    "h1": ParagraphStyle("h1", parent=base["Heading1"], textColor=AZUL, fontSize=15, spaceBefore=10, spaceAfter=6),
    "h2": ParagraphStyle("h2", parent=base["Heading2"], keepWithNext=1, textColor=CELESTE, fontSize=12, spaceBefore=8, spaceAfter=4),
    "p": ParagraphStyle("p", parent=base["Normal"], fontSize=10, leading=14, spaceAfter=5),
    "celda": ParagraphStyle("c", parent=base["Normal"], fontSize=9, leading=12),
    "celda_b": ParagraphStyle("cb", parent=base["Normal"], fontSize=9, leading=12, fontName="Helvetica-Bold"),
    "celda_c": ParagraphStyle("cc", parent=base["Normal"], fontSize=9, leading=12, fontName="Helvetica-Bold", alignment=TA_CENTER),
    "nota": ParagraphStyle("n", parent=base["Normal"], fontSize=9.5, leading=13, textColor=colors.HexColor("#7A4B00"),
                           backColor=colors.HexColor("#FFF7E0"), borderColor=colors.HexColor("#E8C766"),
                           borderWidth=0.6, borderPadding=6, spaceBefore=4, spaceAfter=8),
    "pie": ParagraphStyle("pie", parent=base["Normal"], fontSize=8, textColor=colors.grey),
}


def P(t, e="p"):
    return Paragraph(t, E[e])


def pasos(items):
    return ListFlowable([ListItem(P(i), leftIndent=12) for i in items], bulletType="1", leftIndent=16, bulletFontSize=10)


def vinetas(items):
    return ListFlowable([ListItem(P(i), leftIndent=12) for i in items], bulletType="bullet", start="•", leftIndent=16)


def tabla(filas, anchos, cabecera=True, extra=None):
    datos = [[P(c, "celda_b" if (cabecera and i == 0) else "celda") for c in f] for i, f in enumerate(filas)]
    t = Table(datos, colWidths=anchos, repeatRows=1 if cabecera else 0)
    estilo = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C8CFDB")),
              ("VALIGN", (0, 0), (-1, -1), "TOP"),
              ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
    if cabecera:
        estilo += [("BACKGROUND", (0, 0), (-1, 0), GRIS)]
    t.setStyle(TableStyle(estilo + (extra or [])))
    return t


def nota(t):
    return P(t, "nota")


def pie_pagina(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(CELESTE)
    canvas.rect(0, letter[1] - 6, letter[0] / 2, 6, stroke=0, fill=1)
    canvas.setFillColor(ROJO)
    canvas.rect(letter[0] / 2, letter[1] - 6, letter[0] / 2, 6, stroke=0, fill=1)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(2 * cm, 1.2 * cm, "SLEP Valparaíso · RGM 2027 · Manual Directores/as y Profesores jefes: Libro de clases")
    canvas.drawRightString(letter[0] - 2 * cm, 1.2 * cm, f"Página {doc.page}")
    canvas.restoreState()


def contenido():
    h = []
    if os.path.exists(LOGO):
        img = Image(LOGO)
        img.drawWidth, img.drawHeight = 6 * cm, 6 * cm * img.imageHeight / img.imageWidth
        h += [img, Spacer(1, 0.6 * cm)]
    h += [
        P("Manual del Libro de clases", "titulo"),
        P("Para Directores/as y Profesores jefes<br/>Registro General de Matrícula (RGM 2027)", "sub"),
        Spacer(1, 0.8 * cm),
        tabla([
            ["Dirigido a", "Directores/as y Profesores jefes de los establecimientos del SLEP Valparaíso"],
            ["Sistema", "https://matricula.slepvalparaiso.gob.cl · menú «Libro de clases»"],
            ["Soporte", "Área de Tecnología e Informática · tecnologia@slepvalparaiso.cl"],
        ], [3.5 * cm, 12.5 * cm], cabecera=False),
        Spacer(1, 0.6 * cm),
        P("Contenido", "h2"),
        *(P(x) for x in ["1. Qué es el Libro de clases y quién lo usa",
                         "2. Responsabilidad del Director/a: régimen y calendario del colegio",
                         "3. Tomar la asistencia del día, paso a paso",
                         "4. Grilla mensual de asistencia y exportación para SIGE",
                         "5. Calificaciones históricas en la ficha del alumno",
                         "6. Panel de Control reducido (Matriculador y Profesor jefe)",
                         "7. Registrar una suspensión de clases en trámite y completarla con la REX",
                         "8. Registrar la oferta educativa del colegio",
                         "9. Cómo pedir accesos para su personal",
                         "10. Firmar la asistencia con código OTP (firma docente)",
                         "11. Mi cuenta / Seguridad: cambiar o recuperar su PIN",
                         "12. Gestión documental: actas y memorándum",
                         "13. Anular una matrícula por error y solicitudes de anulación",
                         "14. Alertas, avisos, comuna, sobrecupo, correo al apoderado y Términos y privacidad",
                         "15. Lista SAE: cargar resultados, bloqueos y excepciones",
                         "16. Proceso de matrícula 2027: confirmar cursos y cupos, y seguir la proyección",
                         "17. Asistente del proceso de matrícula 2027: paso a paso",
                         "18. Solicitar acceso para mi equipo",
                         "19. Matricular en el año correcto (2026 o 2027)",
                         "20. Los flujos de matrícula, paso a paso: continuidad, nueva y firma con Clave Única",
                         "21. Firma manual (papel) cuando no hay Clave Única",
                         "22. Emitir documento: certificado de matrícula o de alumno regular",
                         "23. Ayuda dentro del sistema: glosario y editor de actas",
                         "24. Novedades: Pre-kínder en la estructura, restricciones de personas y educación de adultos",
                         "25. Preguntas frecuentes y soporte"]),
        PageBreak(),
    ]

    # 1 ---------------------------------------------------------------------------------------------
    h += [P("1. Qué es el Libro de clases y quién lo usa", "h1"),
          P("El <b>Libro de clases</b> es el módulo del RGM donde el establecimiento registra, día a día, la "
            "<b>asistencia de cada curso</b> y mantiene su <b>calendario escolar</b>. Además, la ficha de cada "
            "estudiante muestra sus <b>calificaciones finales históricas</b> (cargadas desde SIGE). "
            "Todo queda con registro de quién hizo cada cambio."),
          P("En el menú lateral aparece el grupo <b>Libro de clases</b> con tres pantallas:"),
          tabla([
              ["Pantalla", "Para qué sirve"],
              ["Asistencia del día", "Marcar presentes y ausentes de un curso en una fecha."],
              ["Grilla de asistencia", "Ver el mes completo del curso (alumnos por días) y exportarlo a Excel o CSV."],
              ["Calendario y cursos", "Ver el calendario del colegio; el Director/a registra el régimen, las modificaciones "
                                      "autorizadas por REX y la jornada de cada curso."],
          ], [4.5 * cm, 11.5 * cm]),
          Spacer(1, 6),
          P("Qué puede hacer cada perfil", "h2"),
          tabla([
              ["Perfil", "Ver el Libro de clases", "Tomar asistencia", "Configurar calendario"],
              ["Director/a", "Todo su establecimiento", "Sí", "Sí"],
              ["Matriculador", "Sus cursos; si no tiene cursos asignados, todo el establecimiento", "Sí (sus cursos)", "No (solo lectura)"],
              ["Profesor jefe", "Solo los cursos que se le asignaron", "Sí (sus cursos)", "No (solo lectura)"],
              ["Visualizador colegio", "Todo su establecimiento", "No (solo lectura)", "No (solo lectura)"],
          ], [3.4 * cm, 6 * cm, 3.4 * cm, 3.2 * cm]),
          Spacer(1, 4),
          P("El personal del nivel central (UATP y Visualizador SLEP) solo consulta. TI también puede configurar el "
            "calendario de un colegio, pero no toma asistencia."),
          nota("<b>Siempre acotado a su colegio:</b> ningún perfil de colegio ve datos de otro establecimiento. Un "
               "Profesor jefe o Matriculador con cursos asignados tampoco ve los demás cursos de su colegio, ni escribiendo "
               "la dirección a mano en el navegador."),
          PageBreak()]

    # 2 ---------------------------------------------------------------------------------------------
    h += [P("2. Responsabilidad del Director/a: régimen y calendario del colegio", "h1"),
          P("El calendario regional (Resolución Exenta regional) ya viene <b>cargado en el sistema para 2026 y 2027</b>: "
            "inicio y fin de clases, feriados, vacaciones, recesos y días sin clases. El establecimiento no necesita "
            "digitarlo. Lo que sí debe mantener el Director/a es lo propio del colegio:"),
          vinetas(["El <b>régimen</b> del establecimiento (al inicio de cada año).",
                   "Las <b>modificaciones</b> al calendario durante el año (siempre con número de REX u oficio).",
                   "La <b>jornada</b> y el <b>Profesor jefe</b> de cada curso (datos informativos)."]),
          nota("<b>Los días no lectivos bloquean la toma de asistencia.</b> Si un día es feriado, vacaciones, fin de semana, "
               "o fue declarado no trabajado, la pantalla Asistencia del día no deja registrar ese día."),
          P("2.1 Registrar el régimen al inicio del año", "h2"),
          P("Pantalla <b>Libro de clases > Calendario y cursos</b>. Arriba a la derecha elija el <b>Año</b> (2026, 2027 o 2028). "
            "En la sección <b>Régimen del colegio</b>:"),
          pasos(["En <b>Régimen</b> elija <b>Semestral</b> o <b>Trimestral</b>.",
                 "Si el colegio tiene un calendario propio aprobado, escriba el <b>N° de REX</b>.",
                 "Marque <b>Jornada Escolar Completa</b> si corresponde (con JEC el fin de clases es el 3 de diciembre).",
                 "Marque <b>Educación de Personas Jóvenes y Adultas</b> si corresponde (fin de clases el 19 de noviembre).",
                 "Solo si el régimen es trimestral aparece la casilla <b>Optó por recesos trimestrales (sin vacaciones de "
                 "invierno)</b>. Márquela si el colegio hace recesos entre trimestres en vez de vacaciones de invierno.",
                 "Presione <b>Guardar régimen</b>. Debe aparecer el aviso verde «Régimen guardado.»"]),
          P("Mientras el colegio no registre su régimen, la pantalla muestra un aviso amarillo y usa el valor por defecto "
            "(<b>semestral, con JEC</b>). Un régimen o una JEC mal marcados cambian qué días se consideran lectivos, "
            "por eso conviene hacerlo antes de empezar las clases."),
          tabla([
              ["Opción del régimen", "Efecto en el calendario del colegio"],
              ["Semestral / Trimestral", "Aplica las fechas del calendario regional que corresponden a ese régimen."],
              ["Con JEC / sin JEC", "Cambia la fecha de fin de clases (cada una tiene la suya en el calendario regional)."],
              ["EPJA", "Usa el fin de clases de la educación de personas jóvenes y adultas."],
              ["Trimestral con receso trimestral", "Los días de receso son no lectivos y no hay vacaciones de invierno."],
              ["Trimestral sin receso trimestral", "Se aplican las vacaciones de invierno regionales; los recesos trimestrales no se descuentan."],
          ], [5 * cm, 11 * cm]),
          P("2.2 Revisar los días trabajados", "h2"),
          P("Bajo el régimen, <b>Días trabajados por mes</b> muestra el total del año y, en cada mes, la cantidad de días "
            "lectivos con sus feriados y días sin clases. Revíselo después de guardar el régimen: debe coincidir con el "
            "calendario que usa el colegio."),
          PageBreak()]

    h += [P("2.3 Modificaciones del calendario (emergencia, lluvia, corte de suministro, recuperaciones)", "h2"),
          P("Cuando un día de clases no se pudo trabajar (suspensión por emergencia, lluvia, corte de luz o agua u otra "
            "causa), o cuando se recupera un día en una fecha que normalmente no es lectiva, el Director/a lo registra en "
            "<b>Modificaciones autorizadas por REX u oficio</b>. Equivale a la «rectificación de días trabajados» de SIGE."),
          pasos(["Abra <b>Calendario y cursos</b>, elija el <b>Año</b> y baje a <b>Modificaciones autorizadas por REX u oficio</b>.",
                 "En <b>Agregar una modificación</b> elija el <b>Día</b> (debe estar dentro del año elegido).",
                 "En <b>Tipo de modificación</b> elija <b>Día NO trabajado</b> (la clase se suspendió) o <b>Día trabajado</b> "
                 "(se hizo clase un día que el calendario marca sin clases).",
                 "Escriba el <b>N° de REX u oficio</b>. Es <b>obligatorio</b>. Si falta algo, el sistema muestra en rojo, "
                 "bajo el formulario, qué hay que corregir; el botón Agregar siempre está activo.",
                 "En <b>¿A quién se aplica?</b> elija <b>Todo el colegio</b> o <b>Un curso</b>. Con «Un curso» aparece una lista "
                 "con los cursos reales de su colegio para ese año (por ejemplo «1° Medio A»): ya no se escriben códigos.",
                 "Si lo tiene, complete la <b>fecha de la REX</b> y el <b>motivo</b> (ej. «Suspensión por sistema frontal»).",
                 "Presione <b>Agregar modificación</b>. Aparece en la tabla con el aviso «Modificación registrada.»"]),
          P("<b>Ejemplos.</b> <b>Día NO trabajado:</b> la REX autoriza suspender el 15 de junio por un corte de agua; el colegio "
            "no hizo clases aunque el calendario regional diga que sí. <b>Día trabajado:</b> un sábado de recuperación "
            "autorizado por REX; el colegio hizo clases un día que normalmente no es lectivo."),
          tabla([
              ["Situación", "Qué registrar"],
              ["Se suspendieron las clases por lluvia, emergencia o corte de suministro",
               "Día NO trabajado, con el N° de REX u oficio que lo autoriza."],
              ["Se recupera una clase en un día que normalmente no es lectivo (ej. un sábado)",
               "Día trabajado, con el N° de REX u oficio."],
              ["Me equivoqué en una modificación",
               "No se edita. Elimínela con el ícono de papelera de su fila y vuelva a ingresarla."],
          ], [7.5 * cm, 8.5 * cm]),
          Spacer(1, 4),
          nota("Una modificación <b>pisa cualquier otra regla</b> del calendario (feriados, vacaciones, fines de semana): "
               "si dice «Día trabajado», ese día se podrá tomar asistencia. Registre solo lo que esté respaldado por una "
               "REX u oficio. Cada alta y eliminación queda en la bitácora de auditoría."),
          P("2.4 Jornada y Profesor jefe de cada curso", "h2"),
          P("En la sección <b>Cursos</b> (al final de la misma pantalla) el Director/a puede elegir la <b>jornada</b> de cada "
            "curso (Mañana, Tarde, Mañana y tarde o Vespertina) y escribir el RUN y nombre del Profesor jefe. Se guarda con "
            "el ícono de disquete de cada fila, que se habilita al cambiar un dato. Son datos informativos: "
            "<b>no dan acceso al sistema</b> (ver sección 9) y la jornada no entra en ningún cálculo."),
          P("2.5 Consistencia con SIGE", "h2"),
          nota("El artículo 5° de la REX N° 2427 (calendario escolar 2027) establece que la <b>dirección del establecimiento "
               "es responsable de cautelar la consistencia</b> entre los registros de actividades y asistencia y lo "
               "declarado en SIGE u otras plataformas ministeriales, y de mantener SIGE actualizado dentro de los plazos "
               "oficiales. Lo que registre en el Libro de clases debe coincidir con lo que declare en SIGE."),
          PageBreak()]

    # 3 ---------------------------------------------------------------------------------------------
    h += [P("3. Tomar la asistencia del día, paso a paso", "h1"),
          P("Pantalla <b>Libro de clases > Asistencia del día</b>. La asistencia se toma <b>una vez al día por curso</b> "
            "(día completo)."),
          pasos(["Elija el <b>Curso</b>. La lista muestra solo los cursos de su colegio y año que su perfil puede ver.",
                 "Elija la <b>Fecha</b>. Por defecto es hoy; no se pueden elegir fechas futuras.",
                 "El sistema muestra la lista del curso con <b>todos marcados como Presente</b>. Es una propuesta.",
                 "Marque <b>Ausente</b> en quienes faltaron. Si se equivoca, vuelva a marcar <b>Presente</b>. "
                 "El botón <b>Todos presentes</b> restablece la lista completa.",
                 "Revise el resumen sobre la lista («N alumnos · X presentes · Y ausentes»).",
                 "Presione <b>Guardar asistencia</b>. Recién ahí queda registrado, y aparece un aviso verde de confirmación."]),
          nota("<b>Importante:</b> mientras no presione «Guardar asistencia» <b>no se guarda nada</b>, aunque la pantalla "
               "muestre a todos como presentes. Un día sin guardar se ve como «Sin asistencia» en la grilla (SA) y baja el "
               "porcentaje de los alumnos (ver sección 4)."),
          P("Avisos que puede ver en la pantalla", "h2"),
          tabla([
              ["Aviso", "Significado"],
              ["Amarillo: «Asistencia aún no registrada para este día…»",
               "Nadie ha guardado ese día. Lo que ve es la propuesta de presentes."],
              ["Gris: «Día no lectivo para este curso (motivo)…»",
               "Feriado, vacaciones, fin de semana, fuera del período de clases o modificación del colegio. No se registra."],
              ["Azul: «Solo lectura…» seguido del motivo",
               "Su perfil no puede editar esa fecha (por ejemplo, fuera de la ventana de edición, o perfil Visualizador)."],
              ["«Puede editar hoy y los 3 días lectivos anteriores…»",
               "Aparece cuando la fecha es editable por su perfil. Los cambios quedan en la bitácora de auditoría."],
              ["«No hay cursos disponibles para su perfil en 2027»",
               "No tiene cursos asignados ese año, o el curso aún no está cargado. Ver sección 11."],
              ["«El curso no tiene alumnos matriculados ese día»", "No hay matrículas vigentes en la fecha elegida."],
          ], [6 * cm, 10 * cm]),
          PageBreak(),
          P("Qué fechas puede editar cada perfil", "h2"),
          tabla([
              ["Perfil", "Puede registrar o corregir…"],
              ["Profesor jefe y Matriculador",
               "<b>Hoy y los 3 días lectivos anteriores</b>. Se cuentan días lectivos: los fines de semana, feriados y "
               "días no trabajados no consumen la ventana."],
              ["Director/a", "<b>Cualquier día lectivo pasado</b> del año escolar en curso, y hoy."],
              ["Visualizador colegio", "Ninguna: solo consulta."],
              ["Todos", "<b>Nunca</b> fechas futuras ni días no lectivos."],
          ], [5 * cm, 11 * cm]),
          Spacer(1, 4),
          P("Si un Profesor jefe o Matriculador necesita corregir un día anterior a su ventana, la pantalla indica "
            "«Fuera de la ventana de edición… Pida a Dirección que lo corrija.» El Director/a puede entonces abrir esa "
            "fecha, corregir y guardar."),
          P("Qué alumnos aparecen", "h2"),
          P("La lista incluye a quienes estaban <b>matriculados en el curso ese día</b>. Un alumno que ingresó después, o que "
            "se retiró antes de la fecha, no aparece en esa fecha. Si guarda una lista con alumnos que no pertenecen al "
            "curso en esa fecha, el sistema la rechaza.")]

    # 4 ---------------------------------------------------------------------------------------------
    h += [PageBreak(),
          P("4. Grilla mensual de asistencia y exportación para SIGE", "h1"),
          P("Pantalla <b>Libro de clases > Grilla de asistencia</b>. Muestra el mes completo de un curso: una fila por "
            "alumno y una columna por día, como la planilla de SIGE."),
          pasos(["Elija <b>Curso</b>, <b>Año</b> y <b>Mes</b>.",
                 "La barra superior indica el curso, el mes y los <b>días trabajados</b> del mes.",
                 "Al final de cada fila verá <b>Días trab.</b>, <b>Asist.</b> (días presente) y <b>%</b> de asistencia. "
                 "El porcentaje se pinta en rojo cuando es menor a 85%."]),
          P("Significado de las celdas", "h2"),
          tabla([
              ["Celda", "Significado", "¿Cuenta en el %?"],
              ["P", "Presente (verde).", "Sí, como asistencia."],
              ["A", "Ausente (rojo).", "Sí, como día trabajado sin asistencia."],
              ["SA", "Día lectivo pasado sin asistencia guardada (amarillo).",
               "<b>Sí</b>: cuenta como día trabajado sin asistencia. Guarde la asistencia faltante para corregirlo."],
              ["NL", "Día no lectivo: fin de semana, feriado, vacaciones o día no trabajado (gris claro, sin texto).", "No."],
              ["NM", "Alumno no matriculado ese día: antes de su ingreso al curso o después de su retiro (gris oscuro, sin texto).", "<b>No</b>: queda fuera del denominador."],
              ["(vacía)", "Día lectivo que aún no ocurre.", "No."],
          ], [2 * cm, 10 * cm, 4 * cm],
              extra=[("BACKGROUND", (0, 1), (0, 1), colors.HexColor("#DCFCE7")), ("BACKGROUND", (0, 2), (0, 2), colors.HexColor("#FECACA")),
                     ("BACKGROUND", (0, 3), (0, 3), colors.HexColor("#FEF9C3")), ("BACKGROUND", (0, 4), (0, 4), colors.HexColor("#F3F4F6")),
                     ("BACKGROUND", (0, 5), (0, 5), colors.HexColor("#D1D5DB"))]),
          Spacer(1, 4),
          P("<b>Porcentaje de asistencia</b> = días presente ÷ días trabajados en que el alumno estuvo matriculado. "
            "Los días NL, NM y futuros no entran; los SA sí entran. Un alumno sin días trabajados muestra «—»."),
          nota("Un alumno que ingresa o se retira a mitad de mes no se perjudica: los días en que no estaba matriculado "
               "aparecen como NM y no cuentan."),
          P("Exportar a Excel o CSV", "h2"),
          P("Con la grilla en pantalla, use los botones <b>Excel</b> o <b>CSV</b> (arriba a la derecha). El archivo trae el "
            "título con curso, mes y año, los días trabajados del mes y la leyenda de códigos, y una fila por alumno con "
            "las columnas: <b>N°, RUN, Nombre, un día por columna, Días trabajados, Asistentes y % asistencia</b>."),
          vinetas(["<b>Excel (.xlsx):</b> las celdas A, NL, NM y SA van con color.",
                   "<b>CSV:</b> separador punto y coma, codificación UTF-8; abre directo en Excel en español."]),
          nota("<b>Traspaso a SIGE:</b> la carga de la asistencia a SIGE se hace <b>a fin de mes</b> y hoy es un paso "
               "manual: use el archivo exportado como respaldo para registrar el mes en SIGE. El envío automático desde el RGM "
               "todavía no está disponible. Antes de traspasar, revise que no queden celdas SA (días sin guardar) y que los "
               "días trabajados coincidan con el calendario. Cada exportación queda registrada en la auditoría; un Profesor "
               "jefe o Matriculador exporta solo sus cursos."),
          PageBreak()]

    # 5 ---------------------------------------------------------------------------------------------
    h += [P("5. Calificaciones históricas en la ficha del alumno", "h1"),
          P("En <b>Estudiantes</b>, al abrir la ficha de un alumno, bajo el Historial RGM aparece la sección "
            "<b>Calificaciones</b> («Notas finales por año (SIGE)»)."),
          pasos(["Abra la ficha del alumno desde <b>Estudiantes</b>.",
                 "En <b>Calificaciones</b>, elija el <b>año</b> en la lista de arriba a la derecha (solo aparecen los años con notas).",
                 "Se muestra el curso de ese año y una tabla con <b>Asignatura, Nota, Concepto y Eximido</b>.",
                 "Al pie, el <b>Promedio</b> calculado solo con las notas numéricas."]),
          tabla([
              ["Columna", "Qué muestra"],
              ["Nota", "Nota final anual con un decimal. Se pinta en rojo bajo 4,0. Si no hay nota numérica, «—»."],
              ["Concepto", "Nota conceptual: <b>MB</b> (muy bueno), <b>B</b> (bueno), <b>S</b> (suficiente) o <b>I</b> (insuficiente). Se usa en las asignaturas evaluadas con concepto (en esos casos la nota numérica queda vacía)."],
              ["Eximido", "«Sí» si el alumno estuvo eximido de la asignatura."],
              ["Promedio", "Promedio de las notas numéricas. Los conceptos y eximidos no entran."],
          ], [3 * cm, 13 * cm]),
          Spacer(1, 4),
          vinetas(["Los datos <b>vienen de SIGE</b> (nóminas de calificaciones que carga Informática). <b>No se digitan ni se "
                   "corrigen en el RGM</b>: si una nota está mal, debe corregirse en SIGE y solicitar la recarga.",
                   "Hoy hay notas <b>históricas</b> (años cerrados). Las notas del año en curso no se registran en el RGM.",
                   "Un colegio solo ve notas obtenidas en su establecimiento. Un Profesor jefe o Matriculador con cursos "
                   "asignados solo ve a los alumnos de sus cursos.",
                   "«Calificaciones no disponibles aún» significa que el módulo todavía no está activo en el sistema; "
                   "«Sin calificaciones registradas» significa que el alumno no tiene notas cargadas."]),
          PageBreak()]

    # 6 ---------------------------------------------------------------------------------------------
    h += [P("6. Panel de Control reducido (Matriculador y Profesor jefe)", "h1"),
          P("Los perfiles <b>Matriculador</b> y <b>Profesor jefe</b> ven en <b>Panel de Control</b> una versión reducida, con "
            "solo lo que necesitan para el proceso de renovación de matrícula. Los datos se filtran siempre por sus cursos "
            "(un Matriculador sin cursos asignados ve todo su colegio). Elija el <b>Año Escolar</b> arriba a la derecha."),
          P("Proceso de Renovación de Matrícula", "h2"),
          P("Muestra el <b>avance de firmas</b> de los apoderados (barra con el porcentaje y «N de M matrículas firmadas por "
            "el apoderado») y cuatro contadores:"),
          tabla([
              ["Contador", "Significado"],
              ["Por renovar", "Alumnos cuya renovación aún no se inicia."],
              ["Pendiente firma", "Renovación ingresada, a la espera de la firma del apoderado en SIMPLE."],
              ["Firmada", "El apoderado ya firmó."],
              ["Egresa / No renueva", "Alumnos que egresan o que no continúan."],
          ], [4.5 * cm, 11.5 * cm]),
          P("Si no hay proceso de renovación para el año y sus cursos, se muestra «Sin proceso de renovación para este año "
            "en sus cursos»."),
          P("Semáforo de Calidad del Dato", "h2"),
          P("Para un Profesor jefe se mide <b>por curso</b>, no por colegio. La tabla muestra, para cada curso, el número de "
            "<b>alumnos</b> y el porcentaje con <b>dirección geolocalizable</b> y con <b>apoderado registrado</b>. "
            "Sirve para saber cómo van los datos recopilados."),
          tabla([
              ["Color de la barra", "Porcentaje"],
              ["Verde", "80% o más"],
              ["Amarillo", "Entre 40% y 79%"],
              ["Rojo", "Menos de 40%"],
          ], [5 * cm, 11 * cm]),
          Spacer(1, 4),
          nota("Estos perfiles <b>no ven</b> la estructura académica, la comparativa anual, el mapa, los indicadores "
               "generales ni la pestaña Asistencia (análisis). Aunque abran esas direcciones a mano, el servidor las rechaza. "
               "El <b>Director/a</b> y el <b>Visualizador colegio</b> ven el Panel de Control completo y la pestaña Asistencia."),
          PageBreak()]

    # 7 y 8 -----------------------------------------------------------------------------------------
    h += [P("7. Registrar una suspensión de clases en trámite y completarla con la REX", "h1"),
          P("Cuando se suspenden las clases por una emergencia (lluvia, sistema frontal, corte de suministro) el colegio "
            "informa a la SECREDUC mediante un <b>oficio</b> y la <b>REX regional</b> que autoriza la suspensión se emite "
            "después. Para no esperar la REX, el Director/a registra la <b>suspensión en trámite</b> con el número y la fecha "
            "del oficio y, cuando llegue la REX, la completa. Solo el Director/a registra suspensiones."),
          P("7.1 Registrar la suspensión", "h2"),
          pasos(["Abra <b>Libro de clases > Calendario y cursos</b> y elija el <b>Año</b>.",
                 "Baje a la sección <b>Suspensión de clases en trámite</b>.",
                 "Indique el <b>día suspendido</b> (dentro del año elegido) y el <b>motivo</b> (obligatorio).",
                 "Escriba el <b>N° de oficio o solicitud</b> y la <b>fecha del oficio</b> (ambos obligatorios).",
                 "En <b>¿A quién se aplica?</b> elija <b>Todo el colegio</b> o <b>Un curso</b> (con una lista de los cursos "
                 "reales de su colegio). Ya no hay códigos numéricos.",
                 "Presione <b>Registrar suspensión</b>. Si falta o está mal algún dato, el sistema lo muestra en rojo bajo "
                 "el formulario. La suspensión queda en estado <b>En trámite</b>."]),
          P("<b>Qué hacer después:</b> cuando llegue la resolución, presione <b>Completar con REX</b> (el día queda autorizado) o "
            "<b>Registrar rechazo</b> (el día vuelve a ser lectivo). Si se acuerda recuperar la clase, agregue el "
            "<b>día de recuperación</b> para llevar el registro."),
          nota("<b>Desde que queda en trámite, ese día es no lectivo</b>: la pantalla Asistencia del día no permite tomar "
               "asistencia y la grilla lo muestra como NL con la etiqueta de la suspensión. Si ya había guardado asistencia "
               "ese día, el sistema igual registra la suspensión y la asistencia previa queda como estaba: corríjala o "
               "consúltela con UATP."),
          P("7.2 Estados de una suspensión", "h2"),
          tabla([
              ["Estado", "Qué significa", "El día es"],
              ["En trámite", "Hay oficio, falta la REX. Es el estado inicial.", "No lectivo"],
              ["Autorizada", "Se completó con el N° y la fecha de la REX.", "No lectivo"],
              ["Rechazada", "La SECREDUC no autorizó la suspensión. Queda el motivo del rechazo.", "Vuelve a ser lectivo"],
          ], [3.2 * cm, 9.3 * cm, 3.5 * cm]),
          Spacer(1, 4),
          P("7.3 Completar con la REX o registrar el rechazo", "h2"),
          pasos(["En la tarjeta de la suspensión presione <b>Completar con REX</b>.",
                 "Escriba el <b>N° de REX</b> (obligatorio) y su fecha. La suspensión pasa a <b>Autorizada</b>.",
                 "Si la SECREDUC no la autoriza, presione <b>Registrar rechazo</b> y escriba el <b>motivo</b> (obligatorio). "
                 "El día vuelve a ser lectivo y se podrá tomar asistencia."]),
          vinetas(["Solo una suspensión <b>En trámite</b> puede completarse o rechazarse. Una Autorizada o Rechazada ya no cambia.",
                   "Si registró una suspensión por error, puede eliminarla mientras esté En trámite y no tenga días de recuperación.",
                   "No puede haber dos suspensiones vigentes para la misma fecha y alcance."]),
          P("7.4 Plazos", "h2"),
          tabla([
              ["Plazo", "Qué indica el sistema"],
              ["5 días hábiles", "Es el plazo para solicitar la REX desde el día suspendido. Si el oficio se registró después, la tarjeta muestra «fuera de plazo de solicitud». Es solo un aviso: se registra igual."],
              ["15 días corridos", "Una suspensión sin REX a los 15 días de la fecha del oficio se marca como <b>atrasada</b>. La UATP y Planificación SLEP ven esta lista y pueden consultarle."],
          ], [3.5 * cm, 12.5 * cm]),
          Spacer(1, 4),
          P("7.5 Días de recuperación", "h2"),
          P("En la tarjeta de la suspensión presione <b>Agregar día de recuperación</b>, elija la fecha y una observación, y "
            "márquelo como <b>realizado</b> cuando se haya hecho. Es solo un registro informativo para el seguimiento del SLEP."),
          nota("Agregar un día de recuperación <b>no lo vuelve lectivo</b>. Si la fecha de recuperación normalmente no es lectiva "
               "(por ejemplo, un sábado), debe además registrar una modificación «Día trabajado» con su REX u oficio "
               "(sección 2.3)."),
          P("8. Registrar la oferta educativa del colegio", "h1"),
          P("La <b>oferta educativa</b> es, por cada curso y año, si el curso tiene <b>reconocimiento oficial</b>, su "
            "<b>capacidad autorizada</b> (el máximo de estudiantes de la sala). El Director/a es el dueño de este dato; el SLEP lo "
            "consulta para monitorear el reconocimiento oficial y la capacidad de cada colegio."),
          pasos(["Abra <b>Oferta educativa</b> en el menú y elija el <b>Año</b>. La tabla lista los cursos del colegio.",
                 "Para cada curso indique si tiene <b>Reconocimiento oficial</b> (Sí o No). Si marca Sí, escriba el "
                 "<b>N° de la resolución</b> (obligatorio) y su fecha.",
                 "Escriba <b>solo la capacidad autorizada</b> (número de 0 en adelante). Indique solo la capacidad autorizada de cada sala (máximo de estudiantes). El sistema descuenta automáticamente a los estudiantes que continúan y a los nuevos asignados por el SAE para calcular las vacantes. No reste usted esos alumnos.",
                 "Presione <b>Guardar</b>. Un curso sin ningún dato no se guarda y sigue «sin datos»."]),
          P("El sistema calcula solo estas columnas:", "p"),
          tabla([
              ["Columna", "Cómo se calcula"],
              ["Matriculados", "Matrículas del curso en el año con estado Activa o Pendiente Retiro, sin fecha de retiro. No incluye las pre-matrículas."],
              ["En proceso", "Pre-matrículas de renovación (Por renovar o Pendiente firma). No descuentan vacantes."],
              ["Continúan (por confirmar)", "Pre-matrículas de renovación (Por renovar o Pendiente firma) que aún no confirman. Se descuentan de las vacantes."],
              ["Nuevos SAE", "Estudiantes que el SAE asignó al grado y que aún no tienen matrícula del año."],
              ["Vacantes", "Capacidad autorizada menos matriculados, menos los que continúan por confirmar, menos los nuevos SAE. Puede ser negativa si el curso está sobre su capacidad."],
              ["Vacantes hoy", "Capacidad autorizada menos los ya matriculados."],
          ], [3.5 * cm, 12.5 * cm]),
          Spacer(1, 4),
          tabla([
              ["Semáforo", "Cuándo aparece"],
              ["Gris: sin datos", "El curso no tiene nada registrado."],
              ["Rojo: sin reconocimiento", "Reconocimiento oficial en No, o sin registrar pero con otros datos cargados."],
              ["Rojo: sobre capacidad", "Hay más matriculados que la capacidad autorizada."],
              ["Amarillo: en capacidad", "Los matriculados igualan la capacidad autorizada."],
              ["Verde: ok", "Con reconocimiento y dentro de la capacidad."],
          ], [5 * cm, 11 * cm]),
          Spacer(1, 4),
          P("Copiar del año anterior", "h2"),
          P("El botón <b>Copiar del año anterior</b> agrega los cursos que aún no tienen registro en el año elegido, con el "
            "reconocimiento, la capacidad y los cupos del año anterior. <b>No sobrescribe</b> lo que ya registró y nunca se "
            "copia solo: revise los valores copiados, porque pueden haber cambiado."),
          P("Aviso al matricular", "h2"),
          P("En el paso 3 de Nueva matrícula, al elegir el curso, el sistema consulta la oferta y puede mostrar un aviso:"),
          tabla([
              ["Aviso", "Color", "Cuándo"],
              ["El curso no tiene reconocimiento oficial registrado", "Rojo", "Reconocimiento en No, o sin registrar con otros datos cargados."],
              ["El curso está en su capacidad autorizada", "Amarillo", "Matriculados más en proceso igualan la capacidad."],
              ["El curso supera su capacidad autorizada (N matriculados de M)", "Rojo", "Matriculados más en proceso superan la capacidad."],
          ], [7 * cm, 2 * cm, 7 * cm]),
          Spacer(1, 4),
          nota("<b>El aviso nunca impide matricular</b> ni pide justificación: un dato que el colegio aún no registró no "
               "debe dejar a un niño sin matrícula. Si el curso no tiene datos de oferta, no aparece aviso. El procedimiento "
               "de sobrecupo con resolución sigue como siempre. El Visualizador colegio ve la oferta en solo lectura; el "
               "Matriculador y el Profesor jefe no ven esta pantalla."),
          PageBreak()]

    # 9 ---------------------------------------------------------------------------------------------
    h += [P("9. Cómo pedir accesos para su personal", "h1"),
          P("<b>El Director/a no crea ni modifica accesos.</b> Los administra la UATP del SLEP. Para que un Profesor jefe, un "
            "Matriculador o un Visualizador pueda usar el Libro de clases, envíe la solicitud a UATP desde "
            "<b>Solicitar acceso para mi equipo</b> (sección 18) o, si prefiere, por correo con:"),
          tabla([
              ["Dato", "Detalle"],
              ["Correo institucional", "Debe terminar en <b>@slepvalparaiso.cl</b>. El ingreso es con la cuenta Google institucional; correos personales no sirven. Si la persona no lo tiene, pídalo antes a tecnologia@slepvalparaiso.cl."],
              ["Establecimiento", "RBD y nombre del colegio."],
              ["Perfil", "Matriculador, Profesor jefe o Visualizador colegio (Director/a lo gestiona el SLEP)."],
              ["Cursos y año", "Obligatorio para el Profesor jefe (al menos un curso). Opcional para el Matriculador: sin cursos ve todo el colegio. Ejemplo: «1° Medio A, 2027»."],
          ], [4 * cm, 12 * cm]),
          Spacer(1, 4),
          vinetas(["Los cursos se asignan <b>por año</b>. Al cambiar de año hay que pedir de nuevo los cursos del año nuevo; "
                   "no se copian solos (un 8° Básico pasa a 1° Medio, no hay equivalencia 1 a 1).",
                   "Un curso solo puede asignarse si ya existe en el sistema para ese colegio y año.",
                   "Registrar a un docente como Profesor jefe en <b>Calendario y cursos</b> (sección 2.4) no le da acceso: "
                   "el acceso se pide a UATP.",
                   "Cuando una persona deja el cargo o cambia de colegio, avise a UATP para desactivar el acceso.",
                   "Los cambios de perfil o de cursos rigen en menos de un minuto, sin que la persona cierre sesión."]),
          PageBreak()]

    # 10 --------------------------------------------------------------------------------------------
    h += [P("10. Firmar la asistencia con código OTP (firma docente)", "h1"),
          P("Además de guardar la asistencia, quien la toma puede <b>firmarla</b>. La firma deja constancia de "
            "<b>quién</b> tomó la asistencia de ese curso y ese día, y desde cuándo. Se firma con un código de 6 dígitos "
            "del <b>verificador OTP del Mineduc</b>, la misma inscripción que usa el sistema de interoperabilidad con SIGE."),
          P("Quién firma", "h2"),
          tabla([
              ["Perfil", "¿Firma?"],
              ["Profesor jefe", "Sí, los cursos que tiene asignados."],
              ["Director/a", "Sí, cualquier curso de su colegio."],
              ["Matriculador", "Sí, como respaldo del Profesor jefe."],
              ["Visualizador colegio, UATP, Visualizador SLEP, Planificación SLEP", "No: solo consultan."],
          ], [8 * cm, 8 * cm]),
          P("Antes de la primera vez", "h2"),
          pasos(["Inscríbase en el <b>verificador OTP del Mineduc</b> con su RUN y active su aplicación de códigos "
                 "(si todavía no lo hizo).",
                 "En el sistema, entre a <b>Mi firma</b> (enlace al pie de «Asistencia del día») y registre su <b>RUN</b> con "
                 "dígito verificador. Se registra una sola vez y debe ser el mismo con que se inscribió en el Mineduc. "
                 "Si necesita corregirlo, lo hace el área de Tecnología.",
                 "Firme su primera asistencia con el código de Mineduc. Esa verificación comprueba que el RUN es suyo y "
                 "es requisito para el paso siguiente.",
                 "Opcional: active el <b>código de respaldo</b> en «Mi firma» (solo disponible después de haber firmado "
                 "una vez con Mineduc). Escanee el QR con Google Authenticator y escriba el primer código de 6 dígitos "
                 "para confirmar."]),
          nota("<b>El código de Mineduc es la vía obligatoria.</b> Quien no tiene celular puede importar el QR del Mineduc "
               "en un autenticador de escritorio o extensión del navegador, así que todos pueden firmar con Mineduc. "
               "Un RUN solo puede estar registrado por un usuario: si el sistema dice que ya está en uso y el RUN es suyo, avise al área "
               "de Tecnología. TI verifica su identidad con su jefatura, corrige el RUN del registro equivocado y usted lo registra "
               "de nuevo en «Mi firma»."),
          nota("<b>Código de respaldo en un computador:</b> la extensión Authenticator-Extension del navegador puede "
               "generar los códigos, pero úsela <b>solo en un computador institucional que no sea compartido</b>. En un "
               "equipo de uso común cualquier persona podría ver sus códigos. Nunca comparta su código ni el QR."),
          PageBreak(),
          P("Cómo firmar y guardar", "h2"),
          pasos(["En <b>Asistencia del día</b> marque a los ausentes, como siempre.",
                 "Presione <b>Firmar y guardar</b>. Se abre una ventana para el código.",
                 "Deje seleccionado <b>Verificador Mineduc</b> y escriba el código de 6 dígitos que muestra su aplicación.",
                 "Presione <b>Firmar y guardar</b>. Si el código es correcto, la asistencia queda guardada y firmada, y arriba "
                 "de la lista aparece «Firmado por (su nombre)» con la fecha y hora."]),
          P("Si en su colegio la firma aún no es obligatoria, también existe el botón <b>Guardar sin firmar</b>. El día "
            "queda guardado y se ve como «Sin firmar». Una asistencia guardada sin firmar <b>no se firma después</b>: "
            "para firmarla debe guardarla de nuevo con «Firmar y guardar»."),
          P("En la grilla mensual", "h2"),
          P("En la cabecera de cada día tomado, un <b>escudo verde</b> indica que el día está firmado (al pasar el "
            "cursor aparece quién firmó) y <b>s/f</b> indica que fue tomado sin firmar. <b>prov.</b> indica una firma provisoria, hecha con el código de respaldo y pendiente de ratificar. Las celdas P, A, NL, NM y SA y la "
            "exportación no cambian."),
          P("Situaciones frecuentes", "h2"),
          tabla([
              ["Situación", "Qué ocurre y qué hacer"],
              ["Editar una asistencia ya firmada",
               "Exige <b>firmar de nuevo</b>, siempre. La firma anterior se conserva en el historial como reemplazada."],
              ["El verificador de Mineduc no responde",
               "El sistema lo avisa y habilita <b>Código RGM (respaldo)</b>, si lo activó en «Mi firma». El respaldo solo "
               "se acepta durante unos 10 minutos después de esa falla (también si Mineduc responde con límite de "
               "solicitudes o tiempo agotado). La firma queda <b>provisoria</b>. Si no tiene el respaldo activo, espere y "
               "reintente, o guarde sin firmar si su colegio lo permite."],
              ["Firma provisoria (hecha con el respaldo)",
               "Queda marcada <b>«Firma provisoria: pendiente de ratificar»</b> en Asistencia del día y como <b>prov.</b> en "
               "la grilla. Cuando Mineduc vuelva, quien firmó entra a <b>Mi firma</b>, busca la firma en «Firmas "
               "provisorias pendientes de ratificar» y escribe un código de Mineduc. Queda registrada la ratificación. "
               "El Director/a ve en esa lista todas las provisorias de su colegio. Si la asistencia cambió después de "
               "firmarla, no se ratifica: hay que guardarla y firmarla de nuevo con Mineduc."],
              ["«El código no es válido»",
               "Revise que el código no haya vencido (cambia cada 30 segundos) y reintente. Un código inválido de Mineduc "
               "<b>no</b> habilita el respaldo."],
              ["Bloqueo por intentos",
               "Tras <b>5 intentos fallidos seguidos</b> la firma se bloquea <b>15 minutos</b>. Un corte de Mineduc no "
               "cuenta como intento fallido. Pasado el plazo puede volver a intentar."],
              ["«Registre su RUN para firmar»", "Entre a «Mi firma» y registre su RUN (ver arriba)."],
              ["«Firme la asistencia para guardarla»", "Su colegio exige firma: use «Firmar y guardar»."],
          ], [5 * cm, 11 * cm]),
          Spacer(1, 4),
          nota("<b>Privacidad:</b> el sistema <b>nunca guarda su código</b> de 6 dígitos. Solo registra que la verificación "
               "fue correcta, con su RUN, la fecha y una huella de la asistencia firmada. El envío a SIGE no depende de "
               "la firma en esta versión."),
          PageBreak(),]

    # 11 --------------------------------------------------------------------------------------------
    h += [P("11. Mi cuenta / Seguridad: cambiar o recuperar su PIN", "h1"),
          P("El <b>PIN</b> son 6 dígitos que solo usted conoce. Se le pide en cada ingreso, después de entrar con su cuenta "
            "Google institucional. En el menú lateral, el grupo <b>Mi cuenta</b> abre <b>Mi cuenta / Seguridad</b>, donde puede "
            "cambiarlo cuando quiera y entrar a <b>Mi firma</b> (si firma asistencia)."),
          P("Cambiar el PIN (lo recuerda)", "h2"),
          pasos(["Abra <b>Mi cuenta / Seguridad</b> en el menú lateral.",
                 "Escriba su <b>PIN actual</b>, el <b>PIN nuevo</b> y repítalo.",
                 "Presione <b>Cambiar PIN</b>. Verá «PIN actualizado» y lo usará desde su próximo ingreso."]),
          P("Si se equivoca 5 veces con el PIN actual, el PIN se bloquea 15 minutos (igual que al ingresar). El PIN nuevo no "
            "puede ser fácil de adivinar (111111, 123456) ni igual al actual."),
          P("Recuperar el PIN (lo olvidó)", "h2"),
          pasos(["Ingrese con su cuenta Google. En la pantalla del PIN, presione <b>¿Olvidó su PIN?</b>.",
                 "Presione <b>Enviar código a mi correo</b>. El sistema envía un <b>código de 6 dígitos</b> a su correo "
                 "institucional (@slepvalparaiso.cl). Siempre se envía al correo con que ingresó.",
                 "Escriba el código, elija un PIN nuevo y repítalo. Presione <b>Guardar PIN e ingresar</b>."]),
          tabla([
              ["Regla", "Detalle"],
              ["Vigencia", "El código vence a los <b>10 minutos</b>."],
              ["Un solo uso", "Sirve una vez. Si pide otro código, el anterior deja de valer."],
              ["Intentos", "Máximo <b>5 intentos</b> por código; luego hay que pedir uno nuevo."],
              ["Envíos", "Máximo <b>3 códigos por hora</b>, con una espera de 1 minuto entre uno y otro."],
              ["Seguridad", "El sistema no guarda el código, solo una huella. Nunca comparta el código: TI jamás se lo pedirá."],
          ], [4 * cm, 12 * cm]),
          Spacer(1, 4),
          nota("Si el correo no llega (revise «Correo no deseado») o el sistema dice que la recuperación no está disponible, "
               "escriba a tecnologia@slepvalparaiso.cl: TI puede reiniciar el PIN y usted crea uno nuevo en su próximo ingreso."),
          PageBreak()]
    h += [P("12. Gestión documental: actas y memorándum", "h1"),
          P("El menú <b>Documentos</b> permite redactar actas (entrevista con apoderado, consejo de profesores, reunión de "
            "apoderados, Consejo Escolar, acta de compromiso) y memorándum, firmarlos con su código OTP y verificar su autenticidad. "
            "Cada documento pertenece a su colegio: solo lo ven los funcionarios de su establecimiento (más lo que usted decida compartir)."),
          P("Crear y firmar un acta o memorándum", "h2"),
          pasos(["Entre a <b>Documentos</b> y elija <b>Nueva acta</b> o <b>Nuevo memorándum</b>. Cualquier funcionario con acceso de escritura puede redactar.",
                 "Complete fecha, lugar, asistentes, temas y acuerdos (con responsable y plazo). En el memorándum indique materia, cuerpo y destinatarios (internos o correos externos).",
                 "Si el contenido es reservado, marque <b>Documento sensible</b>. Solo lo verán el redactor, los firmantes, los destinatarios internos y el Director/a.",
                 "Guarde el borrador. Un borrador solo lo ve quien lo redactó y no consume folio.",
                 "Pulse <b>Enviar a firma</b>. El sistema asigna el folio (ej. ACT-ENT-1520-2027-0001) y bloquea el contenido. Firman el redactor y el Director/a; usted puede sumar a otros funcionarios.",
                 "Cada firmante ingresa a <b>Firmar</b> y escribe el código de 6 dígitos de su verificador OTP del Mineduc. Un código incorrecto no cierra la sesión: puede reintentar.",
                 "Al firmar la última persona, el documento queda cerrado con su PDF, un código de verificación RGM-XXXX-XXXX-XXXX y un QR."]),
          nota("Para firmar, cada firmante debe tener su RUN registrado en <b>Mi firma</b> (sección 10). Si falta alguien, el sistema indica quién antes de enviar a firma. "
               "Los asistentes externos (apoderados, etc.) constan como lista de texto: no firman en el sistema."),
          P("Qué pasa después de firmar", "h2"),
          vinetas(["<b>Un documento firmado no se edita.</b> Para corregirlo cree una <b>adenda</b>: un documento nuevo con folio propio (ej. ACT-ENT-1520-2027-0001-A1) que cita al original.",
                   "<b>Anular</b>: solo el Director/a, con un motivo. El documento y su PDF se conservan y el verificador lo muestra como «anulado». Un documento rechazado o anulado no se reabre: se duplica como borrador nuevo.",
                   "<b>Rechazar</b>: cualquier firmante puede rechazar con un motivo mientras el documento está en firma.",
                   "<b>Acuerdos</b>: al cerrar un acta, cada acuerdo pasa a <b>Acuerdos pendientes</b>. El responsable (o el Director/a) lo marca como cumplido.",
                   "<b>Memorándum</b>: una vez firmado, <b>Distribuir</b> lo envía por correo con el PDF adjunto. Un memorándum sensible solo puede ir a destinatarios internos y el correo no adjunta el PDF: avisa que debe ingresar al sistema."]),
          P("Compartir con el nivel central", "h2"),
          P("UATP, Planificación SLEP, Visualizador SLEP y TI <b>no ven ningún documento por defecto</b>. Si el Director/a o un destinatario interno "
            "necesita que lo revisen, usa <b>Compartir</b> y elige la persona o el perfil central. Cada acceso (ver, descargar, compartir, revocar) queda registrado y se puede revocar."),
          P("Verificar la autenticidad de un documento", "h2"),
          P("Cualquier persona (por ejemplo un apoderado) puede verificar un certificado o documento en <b>https://matricula.slepvalparaiso.gob.cl/verificar</b>, "
            "sin iniciar sesión: escanea el QR del PDF o escribe el código RGM-. El verificador muestra solo tipo, colegio, fecha, estado (vigente o anulado) y la huella; "
            "en certificados, las iniciales del alumno. De un documento sensible solo confirma que es auténtico. Si el código no se puede verificar, el mensaje es siempre el mismo."),
          nota("Los certificados (matrícula, retiro, cambio de curso, comprobante) ahora indican «Dirección» y el nombre del establecimiento, llevan el sello "
               "«Firma electrónica simple» y un QR. La validez jurídica de la firma electrónica simple para cada tipo de documento la confirma el área jurídica del SLEP."),
          P("Certificado de alumno regular: desde cuándo se emite y cómo enviarlo", "h2"),
          P("Los certificados y los documentos firmados (actas y memorándum) llevan el <b>sello circular de firma electrónica simple</b> sobre la línea de «Dirección», "
            "el <b>RBD</b> del establecimiento y el logo del Servicio Local en la esquina superior derecha. "
            "El certificado de <b>Alumno Regular</b> solo se emite desde el <b>inicio de clases</b> del año de la matrícula. "
            "Antes de esa fecha (por ejemplo, una matrícula 2027 en enero o febrero de 2027) el sistema emite un <b>Certificado de matrícula</b> "
            "que indica «matriculado para el año escolar 2027», sin la frase «Alumno Regular»."),
          pasos(["Entre a <b>Libro de clases, Calendario y cursos</b> y baje a la sección <b>Certificado de alumno regular</b>.",
                 "Revise la línea azul: indica desde qué fecha se habilita y de dónde sale (inicio de clases del calendario o fecha fijada por su colegio).",
                 "Si lo necesita, fije una <b>fecha de habilitación</b> propia y elija qué hacer antes de esa fecha: emitir el certificado de matrícula o bloquear la emisión.",
                 "Marque <b>Enviar automáticamente al apoderado titular al emitir</b> si quiere que el certificado salga por correo sin pasos extra (viene desactivado). Pulse <b>Guardar</b>."]),
          P("Al emitir un certificado desde Admisión Escolar, el cuadro de emisión ofrece <b>enviar al apoderado titular</b> (correo registrado, marcado por defecto) "
            "y <b>enviar a otro correo</b>. El correo lleva el PDF con QR y código de verificación y no incluye datos de salud. "
            "Cada envío queda registrado (destino, fecha y usuario) y el mismo certificado no se reenvía dos veces al mismo correo el mismo día."),
          nota("Solo el Director/a y TI cambian esta configuración. El envío masivo al inicio de clases no existe: cada certificado se emite y envía de forma individual."),
          PageBreak()]
    h += [P("13. Anular una matrícula por error y solicitudes de anulación", "h1"),
          P("Si una matrícula se registró por error, no se borra: se <b>anula</b> con un motivo. Quien puede anular es el "
            "Director/a de su colegio (y TI). El Matriculador y el Profesor jefe, dentro de sus cursos, "
            "<b>solicitan</b> la anulación y el Director/a la aprueba o la rechaza."),
          pasos(["En <b>Admisión Escolar</b>, abra el menú de la fila de la matrícula y elija <b>Anular matrícula</b> "
                 "(Director/a) o <b>Solicitar anulación</b> (Matriculador o Profesor jefe).",
                 "Escriba el motivo (entre 10 y 500 caracteres) y confirme.",
                 "El Director/a revisa las solicitudes en <b>Solicitudes de anulación</b> y las aprueba o rechaza. "
                 "Quien solicitó recibe un aviso en la campana y un correo."]),
          P("Qué ocurre al anular", "h2"),
          vinetas(["Solo se pueden anular matrículas Activa, Pendiente Firma o Pendiente Retiro. Las demás son resultados históricos.",
                   "La matrícula queda con el estado <b>Anulada</b>, con su motivo visible en la grilla y en el historial del alumno. No se borra nada.",
                   "El cupo del curso se libera.",
                   "Los certificados emitidos para esa matrícula pasan a figurar como anulados en el verificador público.",
                   "El número correlativo del registro <b>no se reutiliza</b>.",
                   "Anular <b>no revierte</b> retiros ni promociones que esa matrícula provocó en otras filas "
                   "(por ejemplo el retiro del colegio de origen por un traslado). Si hace falta, corríjalos aparte."]),
          PageBreak()]
    h += [P("14. Alertas, avisos, comuna, sobrecupo, correo al apoderado y Términos y privacidad", "h1"),
          P("Campana de avisos", "h2"),
          P("En el encabezado aparece una campana con los avisos internos (solicitudes de anulación, anulaciones y alertas). "
            "Cada aviso lleva a Admisión Escolar y se marca como leído."),
          P("Alerta de matrícula en otro establecimiento", "h2"),
          P("Si matricula a un alumno que tenía matrícula del mismo año en otro colegio, el sistema avisa al colegio de origen "
            "con el nombre del alumno, los colegios y el curso (sin RUN). En Admisión Escolar el Director/a ve las alertas de su "
            "colegio y puede marcarlas como <b>gestionadas</b> dejando una nota. El sistema no anula nada por sí solo."),
          P("Comuna", "h2"),
          P("La comuna se elige de una lista con el territorio cercano a Valparaíso (Viña del Mar y otras) o «Otra». "
            "Aplica al estudiante y a los apoderados en la matrícula, en Confirmar renovación y en la ficha."),
          P("Confirmar renovación", "h2"),
          P("Funciona como la matrícula nueva: el teléfono se escribe con el formato +569, el RUT se valida y el botón "
            "<b>Buscar apoderado por RUT</b> completa los datos de una persona ya registrada (sus nombres quedan solo de lectura). "
            "Si el nombre no calza con el RUT registrado, el sistema lo informa sin cerrar su sesión."),
          P("Sobrecupo", "h2"),
          P("Si matricula por sobrecupo, el paso de respaldos exige subir la <b>resolución</b>; no se puede guardar sin el "
            "archivo. En la grilla, una matrícula por sobrecupo sin resolución muestra «Resolución pendiente»."),
          P("<b>Quién puede matricular en un curso lleno.</b> Si el curso ya tiene registrada su capacidad autorizada en Oferta educativa y la "
            "matrícula la superaría (se cuentan matriculados más pre-matrículas en proceso), el <b>Matriculador y el Profesor jefe no pueden "
            "avanzar</b>: el asistente muestra un aviso rojo («el curso no tiene vacantes: la matrícula debe realizarla el Director/a») y el servidor "
            "también la rechaza. La matrícula sobre capacidad la hace el <b>Director/a</b> (o TI y Admisión SLEP), con la resolución de sobrecupo. "
            "Si el curso no tiene capacidad registrada, no hay bloqueo."),
          P("<b>Cupos, «por confirmar» y «No renueva».</b> El curso bloquea solo cuando los <b>matriculados reales</b> llegan a los cupos; las "
            "pre-matrículas «Por renovar» o «Pendiente firma» se muestran como <b>por confirmar</b> y solo generan un aviso amarillo. En el asistente y en "
            "Confirmar renovación verá «Cupos · Matriculados · Por confirmar · Vacantes hoy», y en Admisión Escolar la tabla <b>Ocupación por curso</b>; al elegir un curso en el filtro aparece sobre la lista una barra solo con ese curso (capacidad, matriculados, por confirmar y vacantes). "
            "Si un alumno no volverá, el Director/a usa «No renueva» en el menú de la fila (motivo de 10 a 500 caracteres): la pre-matrícula deja de "
            "contar como por confirmar y libera el cupo. No hay plazo automático de expiración."),
          P("Correo automático al apoderado", "h2"),
          P("Cuando la matrícula queda <b>Firmada</b>, el sistema puede enviar al apoderado titular el certificado con su código de "
            "verificación y QR (si Soporte lo tiene activado). Los botones <b>Emitir documento</b> y reenviar a otro correo siguen "
            "disponibles. Al enviar a firma digital también puede llegar una invitación con el enlace de SIMPLE. "
            "Una matrícula sin correo del apoderado no recibe el envío hasta que se cargue el correo."),
          P("Términos y privacidad", "h2"),
          P("Al ingresar se muestra el texto de <b>términos de uso y política de privacidad</b> en secciones plegables, y todas las "
            "personas deben aceptarlo de nuevo cuando cambia la versión. El enlace <b>Términos y privacidad</b> del pie de página "
            "lo abre en cualquier momento, incluso sin sesión."),
          nota("El texto de términos y privacidad fue revisado y aprobado por el área jurídica del SLEP (diciembre de 2026)."),
          PageBreak()]
    h += [P("15. Lista SAE: cargar resultados, bloqueos y excepciones", "h1"),
          P("El Sistema de Admisión Escolar (SAE) entrega a cada colegio un archivo Excel con el resultado de sus postulantes. "
            "Si lo carga en el RGM, el sistema impide matricular a quien el SAE no asignó a su colegio y le ahorra explicarlo en el mesón."),
          P("Cargar la lista", "h2"),
          pasos(["Entre a <b>Lista SAE</b> (menú, grupo Trabajo diario). Solo el Director/a de su colegio, UATP y TI pueden cargar.",
                 "Pulse <b>Cargar lista</b> y elija el archivo <b>sin cambiarle el nombre</b>: el RBD y el año se leen de él "
                 "(por ejemplo ListaResultadoAdmision1520_Año_2027). Si el RBD no es el de su colegio, el sistema lo rechaza.",
                 "Revise la <b>vista previa</b>: total de alumnos, cuántos son Continúa, Nuevo y Se va, estados no reconocidos y filas inválidas. "
                 "Hasta aquí no se ha guardado nada.",
                 "Pulse <b>Aplicar</b>. Una carga nueva <b>reemplaza</b> la lista anterior del mismo año. Si sube el mismo archivo, el sistema indica «sin cambios»."]),
          P("Qué significa cada estado", "h2"),
          tabla([["Estado", "Significado", "Matricular"],
                 ["Continúa", "El estudiante sigue en su colegio.", "Sí. Si aún no tiene pre-matrícula, el sistema solo avisa."],
                 ["Nuevo", "Postuló y quedó asignado a su colegio.", "Sí."],
                 ["Se va", "Fue asignado a otro colegio.", "<b>No.</b> El sistema bloquea."],
                 ["No figura", "No está en la lista.", "Si no es alumno del colegio, <b>bloquea</b>. Si lo es, permite con aviso."],
                 ["Estado no reconocido", "El archivo trae un texto que el sistema no entiende.", "<b>Bloquea</b> hasta revisarlo."]],
                [3.2 * cm, 6.4 * cm, 6.4 * cm]),
          P("Bloqueos y qué decirle al apoderado", "h2"),
          P("El bloqueo aparece apenas escribe el RUN del estudiante en el asistente de matrícula, antes de llenar el formulario, y también al abrir "
            "<b>Confirmar renovación</b>. El mensaje está pensado para leérselo al apoderado: el sistema de admisión indica que el estudiante no "
            "continúa en este establecimiento, o no figura entre sus resultados, y por eso no corresponde matricularlo aquí. "
            "Si el apoderado no está de acuerdo, debe revisar su resultado en el SAE."),
          P("Excepción con motivo", "h2"),
          vinetas(["El Director/a escribe un motivo (10 a 500 caracteres) y pulsa <b>Autorizar excepción</b>. Vale para un solo uso: al matricular, "
                   "la excepción queda <b>usada</b>, el motivo se agrega a las observaciones y la grilla muestra la insignia <b>Excepción SAE</b>.",
                   "El Matriculador y el Profesor jefe (este solo para alumnos de sus cursos) pulsan <b>Solicitar excepción</b>. "
                   "El Director/a recibe un aviso en la campana y revisa <b>Solicitudes de excepción SAE</b> para aprobar o rechazar (con motivo). "
                   "Quien solicitó recibe el resultado en la campana."]),
          P("Otras acciones", "h2"),
          vinetas(["<b>No renueva (SAE):</b> en la fila de una pre-matrícula de un alumno que figura «Se va», el Director/a puede marcar "
                   "<b>No renueva (SAE)</b>. No borra nada ni cambia el estado de la matrícula.",
                   "<b>Resumen:</b> la pantalla Lista SAE muestra los conteos, los alumnos nuevos pendientes de matricular, los que se van y aún tienen "
                   "pre-matrícula abierta, los que continúan sin pre-matrícula y las pre-matrículas que no están en la lista. Se puede exportar a Excel "
                   "(sin teléfonos ni correos).",
                   "<b>Precarga:</b> al registrar un alumno nuevo de la lista, el sistema sugiere nombres, apellidos, curso, jornada y datos del apoderado. "
                   "Son sugerencias editables y los apellidos pueden venir mal separados: revíselos. El RUT del apoderado se escribe siempre a mano."]),
          nota("Los teléfonos y correos que trae el SAE se borran del sistema al matricular al estudiante o al recargar la lista. "
               "Las reglas no se aplican al cambio de curso. Si no cargó la lista, el sistema funciona como siempre."),
          PageBreak()]
    h += [P("16. Proceso de matrícula 2027: confirmar cursos y cupos, y seguir la proyección", "h1"),
          P("Antes de matricular para 2027, el Director/a confirma la estructura de cursos y cupos del colegio. El sistema la precarga desde "
            "este año y usted confirma, agrega o quita. Así el nivel central sabe con qué oferta trabaja cada colegio y el sistema puede avisar si falta o sobra cupo."),
          P("El checklist al inicio de Admisión Escolar", "h2"),
          P("En la parte superior de <b>Admisión Escolar</b> aparece el recuadro <b>Proceso de matrícula 2027</b> con su estado "
            "(No iniciado, En configuración, Activo) y lo que falta. El Matriculador y el Profesor jefe solo ven el estado."),
          tabla([["Paso", "Qué debe hacer"],
                 ["Cursos y cupos confirmados", "Entre a <b>Configurar cursos y cupos</b>, complete la capacidad y los cupos de cada curso y pulse <b>Confirmar estructura</b>."],
                 ["Lista del SAE", "Cargue la lista en <b>Lista SAE</b>. Si el SAE no aplica a su colegio (por ejemplo jardín, adultos o especial), "
                                   "use <b>El SAE no aplica a este colegio</b> y escriba el motivo (10 caracteres o más)."],
                 ["Régimen del calendario", "Regístrelo en <b>Calendario y cursos</b> (sección 2 de este manual)."],
                 ["Reconocimiento oficial", "Es opcional. Puede registrarlo en la misma tabla de cursos."]],
                [4.6 * cm, 11.4 * cm]),
          P("Confirmar la estructura", "h2"),
          pasos(["Entre a <b>Proceso de matrícula 2027</b> (menú, grupo Trabajo diario) o pulse <b>Configurar cursos y cupos</b> en el recuadro.",
                 "Revise la lista precargada. Puede <b>agregar</b> un curso (tipo, grado y letra) o <b>quitar</b> uno con el icono del tacho.",
                 "Indique solo la <b>capacidad autorizada</b> de cada curso (máximo de estudiantes de la sala). Indique solo la capacidad autorizada de cada sala (máximo de estudiantes). El sistema descuenta automáticamente a los estudiantes que continúan y a los nuevos asignados por el SAE para calcular las vacantes. No reste usted esos alumnos. Las columnas Continúan, Nuevos SAE, Matriculados y Vacantes las calcula el sistema.",
                 "Mire los avisos de color: <b>agregó de más</b> (sobran cupos respecto de la demanda proyectada), <b>agregó de menos</b> "
                 "(faltan cupos) y grados con alumnos y sin cursos. Los avisos rojos de <b>déficit de cupos</b> o de grado sin cursos "
                 "son alertas: <b>no impiden confirmar</b>. Lo único que bloquea el botón es un curso con la <b>capacidad sin completar</b>.",
                 "Pulse <b>Confirmar estructura</b>, marque la declaración y confirme. Queda registrado quién confirmó y cuándo.",
                 "Con todos los pasos completos, pulse <b>Activar proceso 2027</b>."]),
          nota("Una vez activo el proceso, cada cambio de la estructura pide un motivo y queda registrado; el nivel central recibe un aviso. "
               "Si quita un curso que tiene alumnos (por ejemplo 6° B), el sistema muestra cuántos son y le pide elegir el curso del mismo grado al que pasan; no quedan alumnos en un curso que ya no existe. "
               "En la ficha del estudiante, el botón <b>Imprimir ficha</b> genera un PDF con sus datos y autorizaciones (sin datos de salud); en Admisión Escolar, <b>Ficha en blanco</b> entrega el formulario vacío para completar a mano."),
          P("La proyección del Director/a", "h2"),
          P("La pantalla muestra, por grado, los alumnos que continúan, los nuevos del SAE que aún no se matriculan, la demanda total, los cupos y la diferencia. "
            "Cada grado se marca como <b>Déficit de cupos</b>, <b>Cupos de sobra</b> o <b>Equilibrado</b>. Al hacer clic en un grado ve el detalle por curso "
            "y el avance (matriculados, pendientes de firma y firmados). Las alertas críticas aparecen primero."),
          P("Cambiar a los alumnos de letra", "h2"),
          P("En el detalle de un grado, <b>Reasignar</b> mueve las pre-matrículas «Por renovar» de una letra a otra. Pulse <b>Ver cuántos se mueven</b> y "
            "luego <b>Confirmar el cambio</b>. Las matrículas ya enviadas a firma o firmadas no se mueven."),
          nota("Si un curso que no está confirmado aparece en el asistente de matrícula, el sistema muestra un aviso amarillo. Cuando el servidor exige la "
               "activación, solo se ofrecen los cursos confirmados y, si el proceso aún no está activo, el sistema explica qué falta."),
          PageBreak()]
    # 17 --------------------------------------------------------------------------------------------
    h += [P("17. Asistente del proceso de matrícula 2027: paso a paso", "h1"),
          P("Si no sabe qué falta o por dónde seguir, use el <b>asistente de configuración</b>. Lo ve el Director/a (y TI) y lo lleva "
            "de pantalla en pantalla por cinco pasos. Puede ir y volver entre pasos en el orden que quiera; solo el último, "
            "<b>Activar</b>, queda cerrado mientras falte algo obligatorio, y la pantalla le explica qué falta."),
          P("Cómo entrar", "h2"),
          vinetas(["Desde <b>Admisión Escolar</b>: en el recuadro <b>Proceso de matrícula 2027</b> pulse <b>Continuar configuración</b>. "
                   "Lo lleva al primer paso pendiente.",
                   "Desde el recuadro, pulsando directamente un ítem pendiente (por ejemplo «Lista del SAE»): abre el asistente en ese paso.",
                   "Desde la <b>campana</b> de arriba: cada aviso abre el paso que corresponde (ver más abajo).",
                   "Desde el menú, grupo Trabajo diario, <b>Proceso de matrícula 2027</b>."]),
          tabla([["Paso", "Qué hace usted", "Cuándo queda completo"],
                 ["1. Cursos y cupos", "Revise los cursos precargados del año anterior, agregue o quite, indique capacidad y cupos y pulse <b>Confirmar estructura</b>.",
                  "Estructura confirmada, con cupos que no superan la capacidad."],
                 ["2. Lista SAE", "Pulse <b>Subir lista SAE</b> y cargue el archivo de resultados. Si el SAE no aplica a su colegio, use "
                                  "<b>Declarar que no aplica</b> con el motivo. Si otra persona del colegio debe ayudar con el SAE, "
                                  "pulse <b>Solicitar acceso del Encargado/a SAE</b> (sección 18).",
                  "Lista cargada, o declarada como no aplica."],
                 ["3. Régimen del calendario", "Pulse el botón del paso: se abre <b>Calendario y cursos</b>. Registre si el colegio es semestral o "
                                               "trimestral y guarde. Aparece <b>Volver al asistente</b> y el sistema vuelve solo.",
                  "Régimen del año registrado."],
                 ["4. Reconocimiento oficial", "Es <b>opcional</b>. Lleva a Oferta educativa para registrar la resolución de cada curso.",
                  "No bloquea la activación."],
                 ["5. Revisión y activación", "Revise el resumen y las alertas críticas (cada una tiene <b>Ir al paso</b>). Marque la declaración y "
                                              "pulse <b>Activar proceso 2027</b>.",
                  "Proceso activo."]],
                [3.6 * cm, 8.4 * cm, 4 * cm]),
          Spacer(1, 4),
          P("Cómo leer los pendientes", "h2"),
          vinetas(["Cada paso muestra una insignia: completo (verde) o pendiente (amarillo). Un número rojo indica <b>cuántos cursos o elementos faltan</b>.",
                   "En el paso 1, los cursos que faltan aparecen en color y con su nombre (por ejemplo «1° Medio B»).",
                   "En el Stepper de arriba puede hacer clic en cualquier paso. El sistema recuerda en qué paso quedó y lo abre de nuevo la próxima vez.",
                   "Si pulsa <b>Activar</b> y está deshabilitado, el texto bajo el botón enumera lo que falta. Activar con alertas críticas sin resolver "
                   "es posible, pero se informa a UATP."]),
          P("La campana de avisos", "h2"),
          P("Mientras el proceso está en configuración, el sistema deja un aviso en la <b>campana</b> por cada paso pendiente y por cada alerta crítica "
            "(por ejemplo, déficit de cupos). Al pulsar un aviso, el sistema abre el paso o la alerta correspondiente."),
          vinetas(["Un mismo pendiente genera <b>un solo aviso</b>, aunque usted entre muchas veces.",
                   "Cuando completa el paso, el aviso <b>se resuelve solo</b>: pasa a la sección <b>Resueltos</b> de la campana, en gris, y deja de contar como no leído.",
                   "Marcar un aviso como leído no lo resuelve: seguirá pendiente hasta que complete el paso.",
                   "Si más adelante modifica algo y el paso vuelve a quedar incompleto, llega un aviso nuevo."]),
          nota("El Matriculador y el Visualizador del colegio ven el estado del proceso, sin botones, con el texto «Pida a su Director/a». "
               "Una vez activo el proceso, el asistente queda como vista previa y cualquier cambio a la estructura pide un motivo (sección 16)."),
          PageBreak()]
    # 18 --------------------------------------------------------------------------------------------
    h += [P("18. Solicitar acceso para mi equipo", "h1"),
          P("El Director/a no crea accesos, pero puede <b>pedir a UATP</b> que los cree sin escribir correos: la pantalla "
            "<b>Solicitar acceso para mi equipo</b> ya trae su colegio y sus datos."),
          pasos(["Entre desde <b>Mi cuenta</b> (tarjeta <b>Mi equipo</b>), desde el menú, grupo Mi cuenta, o desde el paso 2 del asistente (<b>Solicitar acceso del Encargado/a SAE</b>).",
                 "Por cada persona complete <b>Nombre completo</b> y <b>Correo institucional</b> (debe terminar en @slepvalparaiso.cl).",
                 "Elija la <b>Función</b>. El sistema propone el <b>perfil</b> y muestra una ayuda; puede cambiarlo entre los tres perfiles permitidos.",
                 "Si la función es Profesor/a jefe (o un encargado de matrícula que debe ver solo ciertos cursos), marque los <b>cursos</b> del año.",
                 "Si necesita algo más, escríbalo en <b>Observación</b> (opcional).",
                 "Para sumar a otra persona agregue otra ficha; puede enviar hasta 20 personas juntas. Pulse enviar.",
                 "Siga el resultado en <b>Mis solicitudes</b> (Pendiente, Aprobada, Rechazada). Mientras esté pendiente puede <b>Cancelar</b> la solicitud."]),
          tabla([["Función", "Perfil que se propone", "Cursos"],
                 ["Encargado/a SAE del establecimiento", "Matriculador", "No"],
                 ["Encargado/a de matrícula", "Matriculador", "Opcional (limita a esos cursos)"],
                 ["Profesor/a jefe", "Profesor jefe", "Obligatorio, al menos uno"],
                 ["Inspectoría", "Visualizador colegio (solo lectura)", "No"],
                 ["Solo consulta", "Visualizador colegio (solo lectura)", "No"],
                 ["Otra función", "Visualizador colegio (solo lectura)", "No"]],
                [6 * cm, 6 * cm, 4 * cm]),
          Spacer(1, 4),
          vinetas(["<b>Encargado/a SAE:</b> puede ver el resumen del SAE y crear las pre-matrículas. La <b>carga de la lista SAE sigue siendo suya</b> como Director/a.",
                   "Quien necesite también tomar asistencia debe pedirse como Matriculador y anotarlo en la observación.",
                   "No se puede solicitar un nuevo Director/a por este formulario.",
                   "Si la persona ya tiene acceso en su colegio, o ya hay una solicitud pendiente con ese correo, el sistema lo informa y no la duplica.",
                   "UATP revisa la solicitud. Usted recibe el resultado en la <b>campana</b> y por <b>correo</b>. Si la rechaza, verá el motivo."]),
          nota("La persona aprobada ingresa con su cuenta Google institucional; la primera vez acepta el aviso de privacidad y crea su PIN. "
               "Los cursos se piden por año: al cambiar de año hay que solicitarlos de nuevo."),
          PageBreak()]
    # 19 a 23 ---------------------------------------------------------------------------------------
    h += [P("19. Matricular en el año correcto (2026 o 2027)", "h1"),
          P("Mientras el período de admisión del año siguiente está abierto, el asistente <b>Matricular estudiante</b> propone el año "
            "<b>2027</b> en el campo <b>Año escolar</b> del paso 3 (Datos y curso). Así se evita registrar por error una matrícula 2027 como 2026."),
          pasos(["En el paso 3, revise el campo <b>Año escolar</b>. Con la admisión 2027 abierta debe decir 2027.",
                 "Si deja 2027, el asistente sigue normalmente.",
                 "Si elige <b>2026</b> y pulsa el botón final del paso 5, aparece el aviso <b>¿Matricular en 2026?</b>. "
                 "Explica que el período vigente es 2027 y que matricular en 2026 solo corresponde a un ingreso o traslado para el año que está terminando.",
                 "Elija <b>Cambiar a 2027</b> para corregir el año, o <b>Sí, matricular en 2026</b> para confirmar que de verdad corresponde."]),
          nota("Si el alumno viene de otro colegio y confirma 2026, esa matrícula <b>cierra como traslado</b> la matrícula del colegio de origen. "
               "Use 2026 solo para ingresos o traslados del año que termina."),
          P("El curso que ve y el curso que se guarda", "h2"),
          P("En el selector de curso, lo que se guarda es <b>el curso que el selector muestra</b>: el sistema ya no precarga el texto del curso del año anterior. "
            "Antes de continuar compruebe que el selector muestra el curso correcto (por ejemplo «7° Básico A») y, si aparece vacío, elíjalo. "
            "Con el proceso anual activo solo se ofrecen los cursos que el Director/a confirmó (sección 16)."),
          PageBreak(),

          P("20. Los flujos de matrícula, paso a paso: continuidad, nueva y firma con Clave Única", "h1"),
          P("Ingreso: abra https://matricula.slepvalparaiso.gob.cl. La pantalla de ingreso dice <b>Sistema de Gestión Educativa · Registro General "
            "de Matrícula</b>. Entre con <b>Iniciar sesión con Google</b> y su correo @slepvalparaiso.cl, acepte el aviso de protección de datos y, "
            "si su sistema lo pide, escriba el PIN."),
          P("A. Continuidad: confirmar la renovación de quien ya está en el colegio", "h2"),
          pasos(["Entre a <b>Admisión Escolar</b> y elija el año <b>2027</b> (y el curso, si quiere).",
                 "Ubique al estudiante con la insignia <b>Por renovar</b> y pulse <b>Confirmar renovación</b> en su fila.",
                 "Con el apoderado presente, revise y corrija domicilio del estudiante, apoderado titular (RUT, nombres, teléfono, correo, domicilio) y suplente. "
                 "Si la lista SAE está cargada y el estudiante figura «Se va», el sistema bloquea (sección 15).",
                 "Pulse <b>Confirmar y Enviar a Firma</b>. La matrícula queda en <b>Pendiente firma</b> y aparece la ventana con el QR de SIMPLE.",
                 "El apoderado firma en SIMPLE con su Clave Única (paso C). Si no puede, use la firma manual (sección 21).",
                 "Cuando la firma llega, la fila pasa sola a <b>Firmada</b>. Desde ahí puede emitir el certificado (sección 22)."]),
          P("B. Matrícula nueva (sin pre-matrícula, o viene de otro colegio)", "h2"),
          pasos(["Pulse <b>Matricular estudiante</b> (Inicio o Admisión Escolar). Es un asistente de cinco pasos.",
                 "<b>1. Buscar:</b> escriba el RUN, IPE o nombre y pulse <b>Buscar</b>. La búsqueda abarca todo el RGM del SLEP; si no hay coincidencias, "
                 "puede buscar en todo el RGM o registrarlo como nuevo. Con lista SAE cargada, el bloqueo aparece aquí.",
                 "<b>2. Situación:</b> el sistema muestra la ficha y la procedencia (si viene de otro colegio registra el traslado). Si tiene una "
                 "renovación pendiente en este colegio, indica usar «Confirmar renovación». Revise la ficha y continúe.",
                 "<b>3. Datos y curso:</b> colegio, plan, <b>año escolar</b> (sección 19) y curso. Revise los avisos de la oferta educativa. "
                 "En un curso lleno el Matriculador no avanza (sección 14).",
                 "<b>4. Respaldos:</b> adjunte los documentos que pida el asistente. Si es sobrecupo, la resolución en PDF es obligatoria.",
                 "<b>5. Confirmar:</b> elija <b>Envío digital (Clave Única)</b> o <b>Firma presencial (papel)</b> y pulse <b>Registrar y enviar a firma</b> "
                 "(o <b>Generar documentos para firma</b> si eligió papel)."]),
          P("Con el envío digital se abre la ventana <b>¡Matrícula registrada! Falta la firma</b>, con el QR, el enlace de SIMPLE, el RUT del estudiante y el año. "
            "El asistente deja la matrícula en <b>Pendiente Firma</b>."),
          P("C. Firma del apoderado con Clave Única (SIMPLE, trámite 59)", "h2"),
          pasos(["El apoderado <b>escanea el QR</b> con su celular o abre el enlace. El computador del colegio no se usa para firmar por él.",
                 "Entra con su <b>Clave Única</b>.",
                 "Escribe el <b>RUT del estudiante</b> y el <b>año escolar</b>. SIMPLE no los trae cargados.",
                 "SIMPLE reconoce la matrícula si quien firma es el apoderado titular o el suplente registrado.",
                 "Responde y firma: religión, Reglamento Interno y acta de compromiso, autorización de entrevistas y de uso de imagen.",
                 "SIMPLE le envía una copia por correo y la fila de la grilla queda <b>Firmada</b>."]),
          P("Si cerró la ventana del QR: en la fila, menú de acciones, <b>Ver QR / enlace de firma</b>. Si el apoderado no recibió el correo de invitación: "
            "<b>Reenviar invitación a firmar</b> o <b>Enviar invitación a otro correo</b>."),
          PageBreak(),

          P("21. Firma manual (papel) cuando no hay Clave Única", "h1"),
          P("Úsela cuando el apoderado envió la firma pero la Clave Única se bloqueó, SIMPLE no responde o la persona no tiene Clave Única. "
            "El apoderado <b>debe estar presente</b>. La firma manual es para matrículas que esperan firma (<b>Por renovar</b>, <b>Pendiente firma</b> "
            "o matrícula nueva en <b>Pendiente Firma</b>); no aparece en matrículas ya Firmadas o anuladas."),
          P("Dónde está el botón", "h2"),
          vinetas(["En <b>Admisión Escolar</b>, en el menú de acciones de la fila (los tres puntos): <b>Firma manual (papel)</b>.",
                   "Si al matricular eligió el método <b>Manual (Papel)</b>, la matrícula queda registrada con la marca <b>Falta ficha firmada (papel)</b> hasta que suba la ficha firmada: la ventana final ofrece <b>Descargar ficha para firmar</b> y <b>Registrar firma manual</b>; también está en el menú de la fila.",
                  "En la ventana <b>¡Matrícula registrada! Falta la firma</b> que aparece al registrar una matrícula con envío digital, el botón <b>Firma manual (papel)</b> "
                   "bajo la pregunta «¿El apoderado no puede firmar con Clave Única?»."]),
          pasos(["Pulse <b>Firma manual (papel)</b>. Se abre una ventana de dos pasos.",
                 "<b>Paso 1:</b> pulse <b>Descargar ficha para firmar</b>. El PDF trae los datos de la matrícula, las cuatro autorizaciones con casillas para marcar a mano, "
                 "y las líneas de firma, RUN y fecha del apoderado. Imprímalo.",
                 "El apoderado marca las casillas y firma el papel en su presencia. Escanee la ficha firmada (PDF, JPG o PNG, máximo 5 MB).",
                 "Vuelva a la ventana y pulse <b>Ya tengo la ficha firmada</b> (paso 2).",
                 "Transcriba lo que marcó el apoderado: <b>opción de religión</b>, <b>Reglamento Interno y acta de compromiso</b>, "
                 "<b>autorización de entrevistas</b> y <b>autorización de uso de imagen</b>.",
                 "Suba el <b>escaneo</b> (obligatorio) y marque la declaración «el apoderado estuvo presente y firmó esta ficha en mi presencia».",
                 "Pulse <b>Registrar firma manual</b>. Aparece «Firma manual registrada. La matrícula quedó firmada (papel) y el escaneo quedó guardado»."]),
          P("Qué queda registrado", "h2"),
          vinetas(["La grilla muestra la insignia <b>Firmada (papel)</b>, con la fecha al pasar el cursor.",
                   "Una matrícula nueva en Pendiente Firma pasa a <b>Activa</b>.",
                   "El escaneo queda guardado; en el menú de la fila aparece <b>Ver escaneo de firma manual</b>.",
                   "Queda el nombre de quien registró la firma y la fecha. El botón no aparece ya sobre una matrícula Firmada: no se puede firmar dos veces.",
                   "Pueden registrarla el Director/a, el Matriculador y el Profesor jefe (este solo en sus cursos), TI y Admisión SLEP. UATP y los visualizadores no."]),
          nota("Si después llega igualmente la firma digital desde SIMPLE, la última firma gana en las cuatro respuestas, pero el escaneo se conserva como respaldo. "
               "La validez jurídica de la firma en papel escaneada la confirma el área jurídica del SLEP."),
          PageBreak(),

          P("22. Emitir documento: certificado de matrícula o de alumno regular", "h1"),
          P("Dónde está", "h2"),
          P("En <b>Admisión Escolar</b>, en la fila del estudiante, el botón verde <b>Emitir documento</b> aparece cuando la matrícula está <b>Activa</b> y "
            "ya no tiene la renovación pendiente (es decir, no está «Por renovar» ni «Pendiente firma»). En una renovación, queda disponible apenas la fila "
            "pasa a <b>Firmada</b>, sea por Clave Única o por firma manual. En un estudiante retirado, el menú de la fila ofrece el <b>Certificado de retiro</b>."),
          pasos(["Pulse <b>Emitir documento</b>. Se abre la ventana de emisión con la vista previa.",
                 "Lea el recuadro de color: <b>Se emitirá como Alumno Regular</b> (verde), <b>Se emitirá Certificado de matrícula (sin «Alumno Regular»)</b> (amarillo) "
                 "o <b>Emisión bloqueada</b> (rojo).",
                 "Pulse <b>Ver PDF</b> para revisarlo o <b>Descargar PDF</b> para guardarlo.",
                 "Para enviarlo por correo marque <b>Enviar al apoderado titular</b> (usa el correo registrado) y/o <b>Enviar a otro correo</b> y escriba la dirección. "
                 "Pulse <b>Enviar Correos</b>."]),
          tabla([["Situación", "Qué se emite"],
                 ["Desde la fecha de inicio de clases del año de la matrícula", "Certificado de <b>Alumno Regular</b>."],
                 ["Antes del inicio de clases (por ejemplo, matrícula 2027 en enero)",
                  "<b>Certificado de matrícula</b>: «matriculado para el año escolar 2027», sin la frase «Alumno Regular» y con la fecha desde la que podrá emitirse el de alumno regular. "
                  "El Director/a puede elegir, en Calendario y cursos, <b>bloquear</b> la emisión antes de esa fecha."],
                 ["Años anteriores al actual", "Siempre alumno regular."]],
                [6 * cm, 10 * cm]),
          vinetas(["El PDF lleva el sello circular de firma electrónica simple, el RBD, un código <b>RGM-XXXX-XXXX-XXXX</b> y un QR. Cualquiera lo verifica en /verificar.",
                   "<b>Máximo 3 destinatarios</b> por emisión (el apoderado titular y hasta dos correos adicionales). Si se excede, el sistema lo rechaza.",
                   "El mismo certificado no se reenvía dos veces al mismo correo el mismo día. Cada envío queda registrado.",
                   "El correo no lleva datos de salud ni el RUN en el cuerpo."]),
          nota("La fecha desde la que se emite «Alumno Regular», la opción de bloquear antes y el envío automático al titular se configuran en "
               "Libro de clases > Calendario y cursos > <b>Certificado de alumno regular</b> (solo Director/a y TI)."),

          P("23. Ayuda dentro del sistema: glosario y editor de actas", "h1"),
          P("Ayuda contextual y glosario", "h2"),
          P("Junto a varios términos del sistema (por ejemplo cupos, capacidad, régimen o parvularia) aparece un pequeño icono de interrogación. "
            "Al pasar el cursor, enfocarlo con el teclado o tocarlo en el celular, se muestra una explicación breve. "
            "Para ver todos los términos con un buscador, entre a <b>Ayuda y manuales</b> (menú lateral o Inicio) y abra <b>Glosario</b> (ruta /ayuda/glosario). "
            "La búsqueda funciona sin tildes. En la misma pantalla de ayuda están estos manuales y la guía rápida."),
          P("Editor de texto de actas y memorándum", "h2"),
          P("Al redactar un acta o un memorándum (<b>Documentos > Nueva acta</b> o <b>Nuevo memorándum</b>), el desarrollo de cada tema, las observaciones y el cuerpo del memorándum "
            "tienen una barra de formato: <b>Negrita, Cursiva, Subrayado, Título, Subtítulo, Lista con viñetas, Lista numerada, Insertar tabla de 3 columnas, Deshacer y Rehacer</b>. "
            "Una vez insertada la tabla, aparecen los botones para agregar o quitar filas y columnas."),
          vinetas(["Al crear un acta, el sistema arma las secciones habituales de su tipo (entrevista, consejo de profesores con tabla, reunión de apoderados, "
                   "Consejo Escolar, compromiso); el memorándum parte con un saludo. Puede escribir sobre ellas.",
                   "El título del tema, los acuerdos y el motivo de la adenda siguen siendo texto simple.",
                   "No se pueden insertar imágenes ni enlaces. Cada campo admite hasta 20.000 caracteres con formato.",
                   "El editor solo se abre en estado <b>borrador</b>. Al enviar a firma el contenido se bloquea; los documentos antiguos sin formato se ven como antes.",
                   "El PDF final conserva negritas, listas y tablas, y lleva el sello, el QR y el código de verificación."]),
          PageBreak()]
    h += [P("24. Novedades: Pre-kínder en la estructura, restricciones de personas y educación de adultos", "h1"),
          P("Pre-kínder y Kínder en la estructura del año", "h2"),
          P("En <b>Proceso de matrícula 2027 > Cursos y cupos</b> el selector de tipo de enseñanza ahora incluye <b>Parvularia</b>, además de básica, media y los tipos técnico-profesionales que su colegio imparte. "
            "Al elegir Parvularia, el grado se escribe como <b>Pre-kínder (NT1)</b> o <b>Kínder (NT2)</b>. Si su colegio tiene Pre-kínder, la propuesta lo repite desde el año anterior. "
            "En la proyección, Pre-kínder pasa a Kínder y Kínder a 1° básico."),
          P("Si no puede pedir acceso para su equipo", "h2"),
          P("Pedir acceso a otras personas ya no se bloquea: puede solicitar cualquier perfil. Para <b>Profesor jefe</b> se piden cursos del año; "
            "ahora aparecen también los cursos de su oferta educativa, aunque aún no tengan matrículas. Si no ve el curso que necesita, regístrelo primero en Cursos y cupos."),
          P("Restricciones de personas sobre un estudiante", "h2"),
          P("Sirve para dejar en evidencia a quién <b>no se debe entregar o informar al estudiante</b>, por ejemplo por una orden judicial o una medida de protección. "
            "Es solo una <b>alerta</b>: no bloquea ninguna acción."),
          vinetas(["<b>Registrar (Director/a):</b> abra la ficha del estudiante, sección de restricciones, e indique RUN y nombre de la persona, tipo "
                   "(no puede retirar, no se le debe informar, prohibición de acercamiento u otra), descripción de 10 a 500 caracteres, vigencia y, si lo tiene, el documento (PDF o imagen).",
                   "<b>Dónde se ve:</b> banner rojo en la ficha y un ícono en las listas de Estudiantes y Admisión Escolar; avisos al retirar (si no puede retirar, pide confirmar), "
                   "emitir documentos, confirmar renovación y matricular.",
                   "<b>Quién ve:</b> Director/a, Matriculador, Profesor jefe (solo sus cursos) y Visualizador colegio, además de TI y Admisión SLEP. UATP y los visualizadores del SLEP no la ven.",
                   "<b>Revocar:</b> el Director/a la revoca indicando el motivo; queda el historial. Cada vez que alguien abre el detalle o el documento queda registrado quién y cuándo."]),
          nota("Trate esta información con reserva: es un dato sensible. No la comparta ni la copie fuera del sistema."),
          P("Educación de adultos: sin apoderado", "h2"),
          P("En los establecimientos de educación de adultos <b>CEIA (RBD 12146)</b> y <b>Centro Educativo Horizonte (RBD 1507)</b> el apoderado es opcional: el propio estudiante es quien firma. "
            "Al matricular no se le pide apoderado ni suplente; el sistema registra al estudiante como su propio titular (parentesco «Otro») para que pueda firmar en SIMPLE con su Clave Única. "
            "En la firma manual (papel), la ficha lleva la firma del o la estudiante. La falta de apoderado no baja el semáforo de calidad del dato. "
            "Otros colegios de adultos se suman solo por instrucción de TI."),
          PageBreak()]
    h += [P("25. Preguntas frecuentes y soporte", "h1")]

    for pregunta, respuesta in [
        ("No puedo guardar la asistencia de un día anterior.",
         "Si es Profesor jefe o Matriculador, solo puede editar hoy y los 3 días lectivos anteriores. Pida al Director/a que "
         "la corrija. El Director/a puede editar cualquier día lectivo pasado del año en curso."),
        ("Un día de clases aparece como «no lectivo» y sí hubo clases.",
         "Puede ser un feriado o vacaciones del calendario regional que su colegio no aplica (revise el régimen y la JEC), "
         "o un día que se recuperó. El Director/a debe registrar una modificación «Día trabajado» con su REX u oficio."),
        ("Hubo suspensión de clases por lluvia o emergencia.",
         "Si ya tiene la REX, el Director/a registra la modificación «Día NO trabajado» (sección 2.3). Si todavía no la "
         "tiene, registra una suspensión en trámite con el N° de oficio y completa la REX después (sección 7)."),
        ("Aparece el aviso «sobre capacidad» o «sin reconocimiento oficial» al matricular.",
         "Es solo un aviso: no impide matricular. Revise la oferta educativa del curso (sección 8) y regularice lo que "
         "corresponda con su sostenedor."),
        ("En la grilla aparecen celdas amarillas (SA).",
         "Son días lectivos sin asistencia guardada. Abra Asistencia del día en esa fecha y guárdela. Mientras tanto "
         "bajan el porcentaje de los alumnos."),
        ("¿La asistencia se envía sola a SIGE?",
         "No. Hoy se exporta la grilla del mes y se traspasa a SIGE a fin de mes. La conexión automática depende del "
         "convenio de interoperabilidad que tramita el SLEP con la SECREDUC."),
        ("No aparece mi curso en Asistencia del día.",
         "Revise que tenga el curso asignado para el año (sección 9). Si ya lo tiene y no aparece, avise a Soporte: el "
         "curso puede no estar cargado todavía en el sistema."),
        ("Me sale «Módulo académico no disponible», «No hay calendario regional cargado» o «Calificaciones no disponibles aún».",
         "Falta activar o cargar esa parte del módulo para ese año. No es un error suyo; avise a Soporte indicando el "
         "colegio, el curso y el año."),
        ("¿Dónde veo quién cambió una asistencia?",
         "Cada cambio queda en la bitácora de auditoría con el usuario y la fecha. Consúltela a UATP o a Soporte."),
        ("Me pide firmar y no tengo código.",
         "Debe inscribirse en el verificador OTP del Mineduc y registrar su RUN en «Mi firma» (sección 10). Mientras "
         "tanto, si su colegio no exige firma, puede usar «Guardar sin firmar»."),
        ("Olvidé mi PIN.",
         "En la pantalla del PIN use «¿Olvidó su PIN?»: le enviamos un código de un solo uso a su correo institucional (sección 11). "
         "Para cambiarlo sabiendo el actual, use Mi cuenta / Seguridad."),
        ("En Estudiantes o Admisión Escolar el curso aparece repetido (por ejemplo «3° Medio A» y «3° medio A»).",
         "Ya no debe ocurrir: la lista muestra una sola vez cada curso del año y tipo de enseñanza elegidos, y al elegirlo "
         "trae todas sus variantes. Si lo ve, avise a Soporte."),
        ("La ocupación en sala no coincide con la capacidad que registré.",
         "Admisión Escolar usa la capacidad autorizada de la Oferta educativa (sección 8) y muestra matriculados y en proceso. "
         "Si el curso aún no tiene capacidad registrada, indica «capacidad no registrada» y un valor referencial."),
        ("¿Se pueden corregir notas en el RGM?",
         "No. Las calificaciones vienen de SIGE; la corrección se hace allá."),
    ]:
        h.append(KeepTogether([P(f"<b>{pregunta}</b>"), P(respuesta)]))
    h += [Spacer(1, 0.5 * cm),
          nota("<b>Soporte:</b> Área de Tecnología e Informática, SLEP Valparaíso · tecnologia@slepvalparaiso.cl · "
               "Lun–Jue 9:00–14:00 / 15:00–17:00, Vie 9:00–14:00.")]
    return h


def main():
    doc = SimpleDocTemplate(SALIDA, pagesize=letter, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm,
                            title="Manual Directores/as y Profesores jefes: Libro de clases — RGM 2027",
                            author="SLEP Valparaíso")
    doc.build(contenido(), onFirstPage=pie_pagina, onLaterPages=pie_pagina)
    print(SALIDA)


if __name__ == "__main__":
    main()
