"""Genera el PDF «Manual UATP: cómo dar acceso a funcionarios de colegio».

Uso (desde la raíz del repo):  python docs/manual_uatp/generar_manual_uatp.py
Salida: docs/manual_uatp/Manual_UATP_Accesos_RGM.pdf
El contenido describe la pantalla «Usuarios y perfiles» tal como está implementada
(ver .kiro/steering/20-usuarios-y-alcance.md). Si cambia la pantalla, actualizar aquí.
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
SALIDA = os.path.join(AQUI, "Manual_UATP_Accesos_RGM.pdf")

AZUL, CELESTE, ROJO, GRIS = colors.HexColor("#25306B"), colors.HexColor("#006BB9"), colors.HexColor("#FF1D3D"), colors.HexColor("#EDF0F5")

base = getSampleStyleSheet()
E = {
    "titulo": ParagraphStyle("t", parent=base["Title"], textColor=AZUL, fontSize=22, leading=27),
    "sub": ParagraphStyle("s", parent=base["Normal"], textColor=CELESTE, fontSize=13, alignment=TA_CENTER, leading=17),
    "h1": ParagraphStyle("h1", parent=base["Heading1"], textColor=AZUL, fontSize=15, spaceBefore=10, spaceAfter=6),
    "h2": ParagraphStyle("h2", parent=base["Heading2"], textColor=CELESTE, fontSize=12, spaceBefore=8, spaceAfter=4),
    "p": ParagraphStyle("p", parent=base["Normal"], fontSize=10, leading=14, spaceAfter=5),
    "celda": ParagraphStyle("c", parent=base["Normal"], fontSize=9, leading=12),
    "celda_b": ParagraphStyle("cb", parent=base["Normal"], fontSize=9, leading=12, fontName="Helvetica-Bold"),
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


def tabla(filas, anchos, cabecera=True):
    datos = [[P(c, "celda_b" if (cabecera and i == 0) else "celda") for c in f] for i, f in enumerate(filas)]
    t = Table(datos, colWidths=anchos, repeatRows=1 if cabecera else 0)
    estilo = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C8CFDB")),
              ("VALIGN", (0, 0), (-1, -1), "TOP"),
              ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
    if cabecera:
        estilo += [("BACKGROUND", (0, 0), (-1, 0), GRIS)]
    t.setStyle(TableStyle(estilo))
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
    canvas.drawString(2 * cm, 1.2 * cm, "SLEP Valparaíso · RGM 2027 · Manual UATP: accesos de colegio")
    canvas.drawRightString(letter[0] - 2 * cm, 1.2 * cm, f"Página {doc.page}")
    canvas.restoreState()


def contenido():
    h = []
    if os.path.exists(LOGO):
        img = Image(LOGO)
        img.drawWidth, img.drawHeight = 6 * cm, 6 * cm * img.imageHeight / img.imageWidth
        h += [img, Spacer(1, 0.6 * cm)]
    h += [
        P("Manual UATP", "titulo"),
        P("Cómo dar acceso a funcionarios de colegio<br/>en el Registro General de Matrícula (RGM 2027)", "sub"),
        Spacer(1, 0.8 * cm),
        tabla([
            ["Dirigido a", "Equipo UATP del SLEP Valparaíso"],
            ["Sistema", "https://matricula.slepvalparaiso.gob.cl · pantalla «Usuarios y perfiles»"],
            ["Soporte", "Área de Tecnología e Informática · tecnologia@slepvalparaiso.cl"],
        ], [3.5 * cm, 12.5 * cm], cabecera=False),
        Spacer(1, 0.6 * cm),
        P("Contenido", "h2"),
        *(P(x) for x in ["1. Qué hace UATP en el sistema", "2. Perfiles que puede asignar", "3. Cómo llega una solicitud",
                 "4. Dar un acceso (paso a paso)", "5. Profesor jefe y accesos por curso",
                 "6. Cambiar perfil o cursos", "7. Desactivar y reactivar un acceso", "8. Ver el historial",
                 "9. Carga masiva desde planilla", "10. Mensajes de error frecuentes", "11. Preguntas frecuentes"]),
        PageBreak(),
    ]

    h += [P("1. Qué hace UATP en el sistema", "h1"),
          P("El perfil <b>UATP</b> ve la información de <b>todos los establecimientos en modo lectura</b>: Admisión "
            "Escolar, Estudiantes, Panel de Control, Asistencia y Auditoría. <b>No matricula ni edita fichas</b>."),
          P("Su función principal es <b>administrar los accesos de los colegios</b>: dar de alta a directivos, "
            "encargados de matrícula y profesores jefes, asignarles cursos, cambiar su perfil y desactivarlos "
            "cuando dejan el cargo."),
          tabla([
              ["Puede", "No puede"],
              ["Ver todos los colegios (solo lectura)", "Matricular, editar fichas ni emitir documentos"],
              ["Crear, editar, desactivar y reactivar accesos de colegio", "Crear usuarios de nivel central (SLEP, UATP, TI)"],
              ["Asignar cursos a profesores jefes y matriculadores", "Asignar perfiles de nivel central"],
              ["Ver el historial de cambios de cada acceso", "Cambiar la configuración del correo"],
              ["Hacer cargas masivas desde planilla", "Desactivar su propio acceso"],
          ], [8 * cm, 8 * cm]),
          nota("<b>Regla clave:</b> los directores <b>no</b> administran a su personal en el sistema. "
               "Le piden a UATP los accesos que necesitan, y UATP los registra.")]

    h += [P("2. Perfiles que puede asignar", "h1"),
          P("Todos los perfiles de colegio quedan <b>limitados a su establecimiento</b>. Nunca ven datos de otro colegio."),
          tabla([
              ["Perfil", "Para quién", "Qué puede hacer", "¿Se limita a cursos?"],
              ["Director/a", "Director/a titular o subrogante. Marque «principal» a quien dirige el establecimiento.",
               "Matricula y edita todo lo de su establecimiento. Ve Panel y Asistencia.", "No"],
              ["Matriculador", "Encargado/a de matrícula, secretaría, directivos que apoyan la matrícula",
               "Matricula y edita fichas de su establecimiento. No ve Panel ni Asistencia.",
               "Opcional: sin cursos ve todo el colegio; con cursos, solo esos"],
              ["Profesor jefe", "Profesor/a jefe que apoya la renovación de su curso",
               "Ve y matricula únicamente los cursos asignados. No ve Panel ni Asistencia.",
               "Obligatorio: al menos 1 curso"],
              ["Visualizador colegio", "Quien solo necesita consultar",
               "Consulta todo lo de su establecimiento, sin modificar.", "No"],
          ], [3.3 * cm, 4 * cm, 5.7 * cm, 3 * cm]),
          Spacer(1, 4),
          P("La pestaña <b>Perfiles</b> de la pantalla muestra esta misma tabla con las pestañas que ve cada perfil.")]

    h += [P("3. Cómo llega una solicitud", "h1"),
          P("El director/a solicita el acceso por correo a UATP. Para registrarlo se necesita:"),
          vinetas(["<b>Correo institucional</b> de la persona (termina en <b>@slepvalparaiso.cl</b>). "
                   "Correos personales (Gmail, Hotmail) no se aceptan.",
                   "<b>Establecimiento</b> (RBD y nombre).",
                   "<b>Perfil</b> (Director/a, Matriculador, Profesor jefe o Visualizador colegio).",
                   "Si es profesor jefe o un matriculador acotado: <b>curso(s) y año</b> (ej. «1° Medio A, 2027»)."]),
          nota("Si la persona no tiene correo institucional, debe pedirlo primero a Informática "
               "(tecnologia@slepvalparaiso.cl). Sin correo @slepvalparaiso.cl no puede ingresar, porque el "
               "ingreso es con la cuenta Google institucional."),
          PageBreak()]

    h += [P("4. Dar un acceso (paso a paso)", "h1"),
          pasos(["Ingrese a <b>https://matricula.slepvalparaiso.gob.cl</b> con su cuenta Google institucional.",
                 "En el menú, abra <b>Usuarios y perfiles</b>. Queda en la pestaña <b>Accesos de colegio</b>.",
                 "Presione <b>Nuevo acceso</b> (arriba a la derecha).",
                 "Escriba el <b>correo institucional</b> de la persona.",
                 "Elija el <b>Establecimiento</b> (se muestra como «RBD · Nombre»).",
                 "Elija el <b>Perfil</b>. Bajo la lista aparece la descripción de lo que podrá hacer.",
                 "Marque <b>Acceso principal</b> solo si es el director/a del establecimiento.",
                 "Si el perfil es Profesor jefe o Matriculador, aparece la sección <b>Cursos permitidos por año</b> "
                 "(ver sección 5).",
                 "Presione <b>Guardar</b>. El acceso aparece en la lista como <b>Activo</b>."]),
          P("La persona ya puede ingresar con su cuenta Google. La primera vez el sistema le pedirá aceptar el aviso "
            "de privacidad y crear un PIN de 6 dígitos."),
          P("Antes de crear, use el buscador y los filtros de la lista (correo, establecimiento, perfil, estado) para "
            "revisar que la persona no tenga ya un acceso en ese colegio. Si lo tiene, edítelo en vez de crear otro.")]

    h += [P("5. Profesor jefe y accesos por curso", "h1"),
          P("El profesor jefe solo ve y matricula a los estudiantes de los cursos que se le asignan. "
            "Un matriculador también puede limitarse a cursos, si el director lo pide."),
          pasos(["En el alta o edición del acceso, elija el perfil <b>Profesor jefe</b> (o Matriculador).",
                 "En <b>Cursos permitidos por año</b>, elija el <b>año</b> en las pestañas (ej. 2027).",
                 "Marque el o los cursos. La lista muestra solo los cursos que existen en ese colegio y año.",
                 "Guarde."]),
          tabla([
              ["Situación", "Qué pasa"],
              ["Profesor jefe sin cursos", "No se puede guardar: necesita al menos un curso."],
              ["Matriculador sin cursos", "Ve todo el establecimiento."],
              ["Matriculador o profesor jefe con cursos", "Solo ve esos cursos. No puede exportar el Libro de Matrícula ni el Excel del colegio."],
              ["Cambio de año escolar", "Los cursos se asignan <b>por año</b>. Para 2027 hay que asignarle los cursos 2027; no se copian solos (un 8° Básico pasa a 1° Medio, no hay equivalencia 1 a 1)."],
              ["Aviso «Sin cursos vigentes»", "La persona no tiene cursos del año en curso y no verá estudiantes hasta que se le asigne uno."],
              ["El curso no aparece en la lista", "Aún no hay matrículas en ese curso para ese año. Se habilita cuando el colegio tenga estudiantes en ese curso."],
          ], [5 * cm, 11 * cm]),
          nota("Los cambios de perfil y de cursos rigen de inmediato (a más tardar en 30 segundos), sin que la persona "
               "tenga que volver a ingresar."),
          PageBreak()]

    h += [P("6. Cambiar perfil o cursos", "h1"),
          pasos(["En la lista de accesos, presione el botón <b>…</b> de la fila.",
                 "Elija <b>Editar acceso</b>.",
                 "Cambie el perfil, la marca de principal o los cursos. El correo y el establecimiento no se pueden "
                 "cambiar: para otro colegio, cree un acceso nuevo.",
                 "Presione <b>Guardar</b>."]),
          P("Si a un acceso limitado por cursos le quita todos los cursos, el sistema no lo permite (dejaría el acceso "
            "abierto a todo el colegio). En ese caso cambie el perfil o desactive el acceso.")]

    h += [P("7. Desactivar y reactivar un acceso", "h1"),
          P("Desactive el acceso cuando la persona deja el cargo, cambia de colegio o ya no participa del proceso."),
          pasos(["Presione <b>…</b> en la fila y elija <b>Desactivar acceso</b>.",
                 "Confirme. El acceso queda <b>Desactivado</b> (en gris) y la persona ya no puede ingresar a ese colegio."]),
          P("Para reactivar, use la misma opción (<b>Activar acceso</b>). Los accesos no se borran: así queda el "
            "registro de quién tuvo acceso y cuándo.")]

    h += [P("8. Ver el historial", "h1"),
          P("En <b>… > Ver historial</b> se muestran todos los cambios de ese correo: altas, cambios de perfil, cursos "
            "asignados o quitados, desactivaciones, con la fecha y quién los hizo. Sirve para responder consultas "
            "como «¿desde cuándo tiene acceso?» o «¿quién le quitó el curso?».")]

    h += [P("9. Carga masiva desde planilla", "h1"),
          P("Útil cuando un director pide varios accesos a la vez, o al inicio del proceso con muchos colegios."),
          pasos(["En <b>Accesos de colegio</b>, presione <b>Carga masiva</b>.",
                 "Presione <b>Descargar plantilla</b>. Es un Excel con la hoja <b>Accesos</b> y la hoja "
                 "<b>Instrucciones</b> (perfiles y lista de RBD válidos).",
                 "Complete una fila por persona y establecimiento. Borre las filas de ejemplo.",
                 "Suba el archivo y presione <b>Validar archivo</b>. Verá una <b>vista previa</b> fila por fila: "
                 "<b>nada se guarda todavía</b>.",
                 "Revise los resultados. Si todo está bien, presione <b>Aplicar</b>."]),
          tabla([
              ["Columna", "Qué escribir", "Obligatoria"],
              ["correo", "Correo @slepvalparaiso.cl", "Sí"],
              ["rbd", "RBD del establecimiento, ej. 1520", "Sí"],
              ["rol", "Director/a, Matriculador, Profesor jefe o Visualizador colegio", "Sí"],
              ["cursos", "Uno o varios separados por punto y coma: <i>1° Medio A; 1° Medio B</i>", "Solo profesor jefe"],
              ["anio", "Año de los cursos, ej. 2027", "Si hay cursos"],
              ["principal", "SI solo para el director/a", "No"],
              ["activo", "NO para desactivar un acceso existente", "No (por defecto SI)"],
          ], [2.4 * cm, 10 * cm, 3.6 * cm]),
          Spacer(1, 4),
          tabla([
              ["Resultado en la vista previa", "Significado"],
              ["crear", "Acceso nuevo."],
              ["actualizar: …", "El acceso ya existe y cambiará (perfil, cursos, principal o reactivación)."],
              ["desactivar", "Se desactivará un acceso existente (columna activo = NO)."],
              ["sin cambios", "Ya está tal como indica la planilla; no se hace nada."],
              ["mensaje en rojo", "Fila con error: no se aplica. Corrija la planilla y vuelva a subirla."],
          ], [5 * cm, 11 * cm]),
          nota("La carga masiva aplica exactamente las mismas reglas que el alta individual. Una fila con error no "
               "bloquea a las demás. Máximo 500 filas por archivo."),
          PageBreak()]

    h += [P("10. Mensajes de error frecuentes", "h1"),
          tabla([
              ["Mensaje", "Qué hacer"],
              ["«El correo debe ser institucional (@slepvalparaiso.cl)»", "Pida el correo institucional de la persona."],
              ["«Ese correo ya tiene acceso a este establecimiento; edítelo»", "Busque el acceso en la lista y use Editar."],
              ["«Ese correo ya tiene un perfil de nivel central (SLEP)»", "La persona es funcionaria del nivel central; no se le da acceso de colegio. Consulte a Informática."],
              ["«El profesor jefe debe tener al menos un curso asignado»", "Marque al menos un curso del año."],
              ["«El curso … no existe en ese establecimiento para el año …»", "Revise cómo está escrito el curso (ej. 1° Medio A) o espere a que haya matrículas en ese curso."],
              ["«Solo los perfiles Matriculador y Profesor jefe pueden limitarse a cursos»", "Quite los cursos o cambie el perfil."],
              ["«Su perfil no puede asignar ese rol»", "Los perfiles de nivel central los asigna solo Informática."],
              ["«No puede desactivar su propio acceso»", "Pida a otro integrante de UATP o a Informática que lo haga."],
          ], [7.5 * cm, 8.5 * cm])]

    h += [P("11. Preguntas frecuentes", "h1")]
    for pregunta, respuesta in [
        ("La persona dice que no puede entrar.",
         "Revise en la lista que el acceso esté <b>Activo</b>, en el colegio correcto, y que ingrese con su cuenta "
         "Google <b>@slepvalparaiso.cl</b> (no la personal). La columna «Último ingreso» indica si ya entró alguna vez."),
        ("Una persona trabaja en dos colegios.",
         "Cree un acceso por cada colegio. Al ingresar entra al colegio marcado como principal."),
        ("El profesor jefe no ve a sus alumnos.",
         "Revise que tenga cursos <b>del año en curso</b> (no solo del año anterior) y que el curso esté escrito igual "
         "que en el sistema."),
        ("¿Puedo borrar un acceso?",
         "No se borran: se desactivan. Así queda el registro de quién tuvo acceso, exigido por la Res. Ex. 0030/2021."),
        ("Olvidó su PIN.", "Informática (tecnologia@slepvalparaiso.cl) lo reinicia."),
    ]:
        h.append(KeepTogether([P(f"<b>{pregunta}</b>"), P(respuesta)]))
    h += [Spacer(1, 0.5 * cm),
          nota("<b>Soporte:</b> Área de Tecnología e Informática, SLEP Valparaíso · tecnologia@slepvalparaiso.cl · "
               "Lun–Jue 9:00–14:00 / 15:00–17:00, Vie 9:00–14:00.")]
    return h


def main():
    doc = SimpleDocTemplate(SALIDA, pagesize=letter, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm,
                            title="Manual UATP: accesos de colegio — RGM 2027", author="SLEP Valparaíso")
    doc.build(contenido(), onFirstPage=pie_pagina, onLaterPages=pie_pagina)
    print(SALIDA)


if __name__ == "__main__":
    main()
