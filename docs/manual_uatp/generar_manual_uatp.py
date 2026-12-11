"""Genera el PDF «Manual UATP: cómo dar acceso a funcionarios de colegio».

Uso (desde la raíz del repo):  python docs/manual_uatp/generar_manual_uatp.py
Salida: docs/manual_uatp/Manual_UATP_Accesos_RGM.pdf
El contenido describe la pantalla «Usuarios y perfiles» tal como está implementada
(ver .kiro/steering/20-usuarios-y-alcance.md; seguimiento de suspensiones en steering 21 y oferta educativa en 23).
Si cambia la pantalla, actualizar aquí. Helvetica no tiene flechas ni puntos suspensivos medios: no usarlos.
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
    "h2": ParagraphStyle("h2", parent=base["Heading2"], keepWithNext=1, textColor=CELESTE, fontSize=12, spaceBefore=8, spaceAfter=4),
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
        *(P(x) for x in ["1. Qué hace UATP en el sistema", "2. Perfiles que puede asignar", "3. Cómo llega una solicitud y bandeja de solicitudes",
                 "4. Dar un acceso (paso a paso)", "5. Profesor jefe y accesos por curso",
                 "6. Cambiar perfil o cursos", "7. Desactivar y reactivar un acceso", "8. Ver el historial",
                 "9. Carga masiva desde planilla", "10. Mensajes de error frecuentes",
                 "11. Seguimiento de suspensiones de clases", "12. Vista de Oferta educativa",
                 "13. Gestión documental: qué ve UATP",
                         "14. Seguimiento de matrículas en otro colegio y doble matrícula vigente",
                         "15. Términos y privacidad", "16. Preguntas frecuentes"]),
        PageBreak(),
    ]

    h += [P("1. Qué hace UATP en el sistema", "h1"),
          P("El perfil <b>UATP</b> ve la información de <b>todos los establecimientos en modo lectura</b>: Admisión "
            "Escolar, Estudiantes, Panel de Control, Asistencia y Auditoría, y además el <b>Monitoreo de oferta educativa</b> y el "
            "<b>Seguimiento de suspensiones de clases</b> (secciones 11 y 12). <b>No matricula ni edita fichas</b>."),
          P("Su función principal es <b>administrar los accesos de los colegios</b>: dar de alta a directivos, "
            "encargados de matrícula y profesores jefes, asignarles cursos, cambiar su perfil y desactivarlos "
            "cuando dejan el cargo."),
          P("Además dispone de la <b>Vista ejecutiva del proceso de matrícula</b> (grupo Análisis del menú): avance por establecimiento, quiénes no han confirmado la estructura de cursos y la curva diaria, con PDF y Excel. Cada semana recibe por correo el <b>informe semanal del proceso</b> (se activa en el servidor; sin datos personales)."),
          tabla([
              ["Puede", "No puede"],
              ["Ver todos los colegios (solo lectura)", "Matricular, editar fichas ni emitir documentos"],
              ["Ver el seguimiento de suspensiones y la oferta educativa de todos los colegios, y exportarlos", "Registrar suspensiones ni la oferta de un colegio (lo hace el Director/a)"],
              ["Crear, editar, desactivar y reactivar accesos de colegio", "Crear usuarios de nivel central (SLEP, UATP, TI)"],
              ["Asignar cursos a profesores jefes y matriculadores", "Asignar perfiles de nivel central (incluido Admisión SLEP)"],
              ["Cargar la lista SAE de un colegio y ver el resumen SAE, y resolver solicitudes de acceso", "Autorizar excepciones SAE ni registrar firmas manuales"],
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
          P("La pestaña <b>Perfiles</b> de la pantalla muestra esta misma tabla con las pestañas que ve cada perfil."),
          P("Perfiles de nivel central (los asigna solo TI)", "h2"),
          P("UATP no puede crear ni asignar perfiles de nivel central. Para que lo sepa cuando reciba consultas, existen tres "
            "perfiles de solo lectura:"),
          tabla([
              ["Perfil", "Qué ve", "Quién lo asigna"],
              ["UATP", "Todo el SLEP en lectura, incluidos Auditoría, Oferta educativa y Seguimiento de suspensiones. "
                       "Administra los accesos de colegio.", "TI"],
              ["Visualizador SLEP", "Todo el SLEP en lectura, incluidos Oferta educativa y Seguimiento. No administra accesos.", "TI"],
              ["Planificación SLEP", "Lo mismo que el Visualizador SLEP: todo en lectura, con Monitoreo de oferta educativa y "
                                     "Seguimiento de suspensiones. No ve Usuarios y perfiles ni escribe.", "TI"],
              ["Admisión SLEP", "Encargada/o del Sistema de Admisión Escolar del SLEP. Ve lo mismo que el Visualizador SLEP (sin Usuarios y perfiles) y "
                                "<b>opera en cualquier colegio</b>: matricula, confirma renovaciones, retira, traslada y cambia de curso, carga la lista SAE, "
                                "autoriza excepciones SAE, marca «No renueva (SAE)» y anula matrículas (con las mismas reglas del Director/a).", "<b>Solo TI</b>"],
          ], [3.3 * cm, 10.2 * cm, 2.5 * cm]),
          Spacer(1, 4),
          nota("Planificación SLEP y Admisión SLEP <b>no son accesos de colegio</b>: no aparecen en el alta de accesos ni se pueden cargar desde la "
               "planilla masiva. <b>UATP no puede asignar Admisión SLEP</b> (recibe un error de permisos); lo asigna solo TI desde Usuarios SLEP. "
               "Si un área necesita este perfil, pídalo a Informática (tecnologia@slepvalparaiso.cl)."),
          P("Qué no puede hacer Admisión SLEP: usar Usuarios y perfiles, la integración SIGE, la carga masiva SIGE, confirmar o activar el proceso anual, "
            "editar la oferta educativa o el calendario, tomar asistencia, firmar ni crear documentos."),
          Spacer(1, 4)]

    h += [P("3. Cómo llega una solicitud y bandeja de solicitudes", "h1"),
          P("El Director/a pide los accesos de su equipo desde la pantalla <b>Solicitar acceso para mi equipo</b> y, como alternativa, "
            "por correo a UATP. Cada solicitud por pantalla llega a la <b>Bandeja de solicitudes de acceso</b> (más abajo) y deja un "
            "aviso en su campana. Para registrar un acceso se necesita:"),
          vinetas(["<b>Correo institucional</b> de la persona (termina en <b>@slepvalparaiso.cl</b>). "
                   "Correos personales (Gmail, Hotmail) no se aceptan.",
                   "<b>Establecimiento</b> (RBD y nombre).",
                   "<b>Perfil</b> (Director/a, Matriculador, Profesor jefe o Visualizador colegio).",
                   "Si es profesor jefe o un matriculador acotado: <b>curso(s) y año</b> (ej. «1° Medio A, 2027»)."]),
          nota("Si la persona no tiene correo institucional, debe pedirlo primero a Informática "
               "(tecnologia@slepvalparaiso.cl). Sin correo @slepvalparaiso.cl no puede ingresar, porque el "
               "ingreso es con la cuenta Google institucional."),
          P("Bandeja de solicitudes de acceso", "h2"),
          P("En <b>Usuarios y perfiles</b> abra la pestaña <b>Solicitudes</b>. También llega allí el enlace del aviso de la campana "
            "(«Solicitud de acceso nueva»). La lista muestra Persona, Establecimiento, Función y perfil, Estado y fecha. "
            "Puede filtrar por <b>Estado</b> y <b>Establecimiento</b>."),
          tabla([
              ["Función que indica el Director/a", "Perfil que se propone", "Cursos"],
              ["Encargado/a SAE del establecimiento", "Matriculador", "No"],
              ["Encargado/a de matrícula", "Matriculador", "Opcional"],
              ["Profesor/a jefe", "Profesor jefe", "Obligatorio, al menos 1 del año"],
              ["Inspectoría, solo consulta u otra", "Visualizador colegio", "No"],
          ], [6.5 * cm, 4.5 * cm, 5 * cm]),
          Spacer(1, 4),
          pasos(["Revise la solicitud: persona, colegio, función, perfil pedido, cursos y observación.",
                 "Para dar el acceso pulse <b>Aprobar</b>. Puede <b>corregir el perfil</b> antes de confirmar. El sistema crea el acceso "
                 "con las mismas reglas del alta manual (correo @slepvalparaiso.cl, cursos que existan).",
                 "Si el sistema rechaza la creación (por ejemplo, la persona ya tiene acceso en ese colegio o su correo es de perfil SLEP), "
                 "muestra el motivo y <b>la solicitud sigue pendiente</b>: corrija el perfil o rechácela.",
                 "Para no dar el acceso pulse <b>Rechazar</b> y escriba un <b>motivo de 10 a 500 caracteres</b>. El Director/a lo recibe en su "
                 "campana y por correo."]),
          nota("Al aprobar, el acceso queda activo y la persona recibe el perfil indicado. El Encargado/a SAE queda como Matriculador: "
               "puede ver el resumen del SAE y crear pre-matrículas, pero <b>la carga de la lista SAE sigue siendo del Director/a</b>. "
               "Solo UATP y TI resuelven solicitudes; el Director/a puede cancelar las suyas mientras estén pendientes."),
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
            "de privacidad y crear un PIN de 6 dígitos. Después puede cambiarlo en <b>Mi cuenta / Seguridad</b> o recuperarlo con un código enviado a su correo."),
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
              ["«Su perfil no puede asignar ese rol»", "Los perfiles de nivel central (incluido Planificación SLEP) los asigna solo Informática."],
              ["«No puede desactivar su propio acceso»", "Pida a otro integrante de UATP o a Informática que lo haga."],
          ], [7.5 * cm, 8.5 * cm])]

    h += [PageBreak(),
          P("11. Seguimiento de suspensiones de clases", "h1"),
          P("Cuando un colegio suspende las clases por una emergencia, su Director/a registra la <b>suspensión en trámite</b> con "
            "el N° y la fecha del oficio, y completa la <b>REX</b> cuando llega. UATP no registra suspensiones: las revisa en "
            "<b>Seguimiento de suspensiones</b> para saber qué colegios tienen la REX pendiente."),
          pasos(["Abra <b>Seguimiento de suspensiones</b> en el menú (también hay una tarjeta en el Inicio).",
                 "Elija el <b>Año</b>. Para ver un solo colegio escriba su <b>N° de establecimiento</b> (el identificador numérico "
                 "del sistema, no el RBD); vacío muestra todos. También puede filtrar por <b>Estado</b>.",
                 "Revise la tarjeta de cada colegio: arriba están los conteos En trámite, Autorizadas y Rechazadas.",
                 "Para guardar el resultado presione <b>Exportar Excel</b>. La exportación queda registrada en la auditoría."]),
          tabla([
              ["Lista", "Qué contiene"],
              ["Sin REX", "Suspensiones En trámite, con los <b>días transcurridos</b> desde la fecha del oficio. Pasados "
                          "<b>15 días corridos</b> sin REX se marcan como <b>atrasadas</b>."],
              ["Rechazadas", "Suspensiones que la SECREDUC no autorizó, con el motivo. Esos días vuelven a ser lectivos."],
              ["Recuperaciones pendientes", "Suspensiones En trámite o Autorizadas sin ningún día de recuperación realizado. "
                                            "Si el colegio no registró ninguna, se informa «sin recuperación registrada»."],
          ], [4 * cm, 12 * cm]),
          Spacer(1, 4),
          vinetas(["Una suspensión <b>En trámite</b> o <b>Autorizada</b> hace que ese día sea no lectivo en el colegio; una "
                   "<b>Rechazada</b> lo devuelve a lectivo.",
                   "El aviso «fuera de plazo de solicitud» significa que el oficio se registró después de 5 días hábiles desde el "
                   "día suspendido. Es informativo.",
                   "Los días de recuperación son un registro informativo: no cambian si el día es lectivo.",
                   "Quien necesite corregir una suspensión debe pedirlo al Director/a del colegio o a TI. UATP, Planificación SLEP y "
                   "Visualizador SLEP solo leen."]),
          nota("Un Director/a (perfil Colegio) <b>no</b> ve esta pantalla de seguimiento: ve las suspensiones de su propio colegio "
               "en Libro de clases > Calendario y cursos."),
          PageBreak(),
          P("12. Vista de Oferta educativa", "h1"),
          P("Cada Director/a registra, por curso y año, el <b>reconocimiento oficial</b> (con el N° de resolución), la "
            "<b>capacidad autorizada</b> (máximo de estudiantes de la sala; es lo único que ingresa). El sistema calcula los matriculados y las vacantes (capacidad menos matriculados, los que continúan por confirmar y los nuevos SAE). "
            "UATP, Visualizador SLEP, Planificación SLEP y TI ven todos los colegios en <b>Monitoreo de oferta educativa</b>, "
            "en solo lectura."),
          pasos(["Abra <b>Monitoreo de oferta educativa</b> en el menú (o la tarjeta del Inicio).",
                 "Elija el <b>Año</b>. Para un solo colegio escriba su <b>N° de establecimiento</b> (identificador numérico del "
                 "sistema); vacío muestra todos.",
                 "Si quiere ver solo un tipo de situación, filtre por <b>Semáforo</b>.",
                 "Revise la tarjeta de cada colegio (cursos, matriculados, en proceso y vacantes) y su tabla por curso con "
                 "Reconocimiento, Capacidad, Cupos, Matriculados, En proceso, Vacantes y Estado.",
                 "Presione <b>Exportar Excel</b> para llevarse el detalle. El archivo no incluye datos personales y la exportación "
                 "queda en la auditoría."]),
          tabla([
              ["Semáforo", "Significado"],
              ["Gris: sin datos", "El colegio aún no registró nada para ese curso. No es un error del sistema: el dato lo debe "
                                  "ingresar el Director/a."],
              ["Rojo: sin reconocimiento", "Reconocimiento oficial en No, o sin registrar pero con otros datos cargados."],
              ["Rojo: sobre capacidad", "Hay más matriculados que la capacidad autorizada."],
              ["Amarillo: en capacidad", "Los matriculados igualan la capacidad autorizada."],
              ["Verde: ok", "Con reconocimiento y dentro de la capacidad."],
          ], [4.5 * cm, 11.5 * cm]),
          Spacer(1, 4),
          tabla([
              ["Dato", "Cómo se calcula"],
              ["Matriculados", "Matrículas del año con estado Activa o Pendiente Retiro y sin fecha de retiro. No incluye las pre-matrículas."],
              ["En proceso", "Pre-matrículas de renovación (Por renovar, Pendiente firma). No descuentan vacantes ni cuentan para «sobre capacidad»."],
              ["Vacantes", "Capacidad autorizada menos matriculados, por confirmar y nuevos SAE. Puede ser negativa."],
          ], [3.5 * cm, 12.5 * cm]),
          Spacer(1, 4),
          nota("En el wizard de matrícula el colegio recibe un <b>aviso</b> (amarillo o rojo) cuando el curso no tiene "
               "reconocimiento oficial registrado o está en o sobre su capacidad. El aviso <b>nunca bloquea</b> la matrícula. "
               "Si ve un curso en rojo, contáctese con el Director/a: UATP no corrige la oferta del colegio."),
          PageBreak()]

    h += [P("13. Gestión documental: qué ve UATP", "h1"),
          P("El módulo <b>Documentos</b> (actas y memorándum de cada colegio) es propio de cada establecimiento. "
            "UATP <b>no ve ningún documento por defecto</b>: solo accede a los que el Director/a o un destinatario interno le comparten."),
          vinetas(["<b>Cómo se le comparte:</b> el colegio usa <b>Compartir</b> sobre el documento y elige a una persona de UATP o al perfil UATP completo. "
                   "La solicitud llega por el mismo canal de siempre; UATP no puede concederse acceso a sí misma.",
                   "<b>Qué puede hacer:</b> leer y descargar el PDF de lo compartido. No firma, no anula ni modifica.",
                   "<b>Documentos sensibles:</b> también se pueden compartir, pero solo con decisión expresa del Director/a o de la cadena de distribución.",
                   "<b>Trazabilidad:</b> cada vez que se ve o descarga un documento queda un registro con usuario y fecha; el acceso puede revocarse.",
                   "<b>Verificador abierto:</b> cualquier persona puede comprobar un certificado o documento en https://matricula.slepvalparaiso.gob.cl/verificar con el código RGM- o el QR. "
                   "Solo muestra datos mínimos (tipo, colegio, fecha, estado, huella)."]),
          nota("La validez jurídica de la firma electrónica simple por tipo de documento la confirma el área jurídica del SLEP. "
               "Marco: Ley 21.180, Ley 19.799, Ley 19.880 y Decreto 10 de 2023 (SEGPRES)."),
          PageBreak()]
    h += [P("14. Seguimiento de matrículas en otro colegio y doble matrícula vigente", "h1"),
          P("En el menú, <b>Seguimiento de matrículas</b> (solo lectura) reúne dos listados para el nivel central:"),
          vinetas(["<b>Alertas de matrícula en otro colegio</b>: se generan cuando un alumno es matriculado en un colegio distinto "
                   "al de su matrícula del mismo año. Cada alerta indica los dos colegios, el curso, si sigue abierta o es "
                   "informativa (el sistema ya cerró el origen por traslado) y la nota con que el colegio de origen la gestionó.",
                   "<b>Doble matrícula vigente</b>: alumnos con matrícula vigente el mismo año en dos o más colegios. Este listado se "
                   "calcula al consultarlo e incluye el RUN, porque es para el nivel central."]),
          nota("UATP solo consulta. Marcar una alerta como gestionada y anular matrículas corresponde al Director/a del colegio de origen "
               "o a TI; UATP no anula matrículas."),
          PageBreak()]
    h += [P("15. Términos y privacidad", "h1"),
          P("Al ingresar, todas las personas usuarias aceptan el texto de términos de uso y política de privacidad; cuando cambia la "
            "versión deben aceptarlo de nuevo. Está disponible sin sesión en el enlace <b>Términos y privacidad</b> del pie de página "
            "(/terminos). Las personas que reciban accesos nuevos pueden consultarlo antes de ingresar."),
          nota("El texto de términos y privacidad fue revisado y aprobado por el área jurídica del SLEP (diciembre de 2026)."),
          PageBreak()]
    h += [P("16. Preguntas frecuentes", "h1")]
    for pregunta, respuesta in [
        ("La persona dice que no puede entrar.",
         "Revise en la lista que el acceso esté <b>Activo</b>, en el colegio correcto, y que ingrese con su cuenta "
         "Google <b>@slepvalparaiso.cl</b> (no la personal). La columna «Último ingreso» indica si ya entró alguna vez."),
        ("Un Director/a dice que no le llega el resultado de su solicitud.",
         "Revise en la pestaña <b>Solicitudes</b> que esté Aprobada o Rechazada. El aviso llega a su campana y por correo "
         "institucional; si el correo no sale, el aviso de la campana igual queda."),
        ("Una persona trabaja en dos colegios.",
         "Cree un acceso por cada colegio. Al ingresar entra al colegio marcado como principal."),
        ("El profesor jefe no ve a sus alumnos.",
         "Revise que tenga cursos <b>del año en curso</b> (no solo del año anterior) y que el curso esté escrito igual "
         "que en el sistema."),
        ("¿Puedo borrar un acceso?",
         "No se borran: se desactivan. Así queda el registro de quién tuvo acceso, exigido por la Res. Ex. 0030/2021."),
        ("Una persona olvidó su PIN.",
         "Puede recuperarlo sola: en la pantalla del PIN presiona «¿Olvidó su PIN?» y recibe un código de un solo uso en su "
         "correo institucional (vence a los 10 minutos, 5 intentos, 3 envíos por hora). Para cambiarlo sabiendo el actual usa "
         "<b>Mi cuenta / Seguridad</b>. Si no le llega el correo, Informática (tecnologia@slepvalparaiso.cl) puede reiniciarlo."),
        ("Un colegio dice que no puede tomar asistencia un día de emergencia.",
         "Revise en Seguimiento de suspensiones si tiene una suspensión En trámite o Autorizada para esa fecha: ese día es "
         "no lectivo. Si fue Rechazada, el día vuelve a ser lectivo."),
        ("Un Matriculador dice que no puede matricular en un curso lleno.",
         "Es la regla vigente: si el curso tiene capacidad registrada en Oferta educativa y la matrícula la superaría, el Matriculador y el Profesor jefe "
         "no avanzan; la hace el Director/a del colegio (o TI y Admisión SLEP) con la resolución de sobrecupo."),
        ("Un colegio no puede confirmar la estructura de cursos 2027.",
         "Solo bloquea un curso con cupos sobre su capacidad o con capacidad y cupos sin completar. Los avisos rojos de déficit de cupos no impiden confirmar. "
         "El asistente del Director/a (pantalla Proceso de matrícula 2027) y los avisos de su campana lo llevan al paso pendiente."),
        ("Un apoderado no pudo firmar con Clave Única.",
         "El colegio usa «Firma manual (papel)» en la fila de la matrícula: descarga la ficha, el apoderado firma, transcribe las respuestas y sube el escaneo. "
         "La fila queda «Firmada (papel)». UATP no registra firmas manuales."),
        ("Un colegio aparece sin datos en la oferta educativa.",
         "El Director/a todavía no registró el reconocimiento, la capacidad ni los cupos. Pídaselo por correo."),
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
