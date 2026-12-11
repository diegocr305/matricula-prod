"""Genera el PDF «Guía rápida: renovación de matrícula 2027» (marcha blanca RBD 1520).
Uso (desde la raíz del repo):  python docs/guia_marcha_blanca/generar_guia_marcha_blanca.py
Salida: docs/guia_marcha_blanca/Guia_Rapida_Renovacion_2027_RGM.pdf
Describe lo que el sistema hace hoy (ver .kiro/steering 05, 06, 12, 18, 20, 21, 23, 24, 25 y 27). Si cambia una
pantalla, actualizar aquí. Helvetica no tiene flechas ni puntos suspensivos medios: no usarlos.
El PDF se publica en la app (/ayuda) con el script npm «prebuild» (frontend-matriculas/scripts/copiar-manuales.mjs).
"""
import os
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, ListFlowable, ListItem, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
LOGO = os.path.join(RAIZ, "frontend-matriculas", "public", "images", "logo-slep.negro.png")
SALIDA = os.path.join(AQUI, "Guia_Rapida_Renovacion_2027_RGM.pdf")
URL_SIMPLE = ("https://tramites.slepvalparaiso.gob.cl/login/claveunica?redirect="
              "https://tramites.slepvalparaiso.gob.cl/tramites/iniciar/59")
AZUL, CELESTE, ROJO, GRIS = colors.HexColor("#25306B"), colors.HexColor("#006BB9"), colors.HexColor("#FF1D3D"), colors.HexColor("#EDF0F5")

base = getSampleStyleSheet()
E = {
    "titulo": ParagraphStyle("t", parent=base["Title"], textColor=AZUL, fontSize=22, leading=27),
    "sub": ParagraphStyle("s", parent=base["Normal"], textColor=CELESTE, fontSize=13, alignment=TA_CENTER, leading=17),
    "h1": ParagraphStyle("h1", parent=base["Heading1"], textColor=AZUL, fontSize=15, spaceBefore=10, spaceAfter=6, keepWithNext=1),
    "h2": ParagraphStyle("h2", parent=base["Heading2"], keepWithNext=1, textColor=CELESTE, fontSize=12, spaceBefore=8, spaceAfter=4),
    "p": ParagraphStyle("p", parent=base["Normal"], fontSize=10, leading=14, spaceAfter=5),
    "celda": ParagraphStyle("c", parent=base["Normal"], fontSize=9, leading=12),
    "celda_b": ParagraphStyle("cb", parent=base["Normal"], fontSize=9, leading=12, fontName="Helvetica-Bold"),
    "nota": ParagraphStyle("n", parent=base["Normal"], fontSize=9.5, leading=13, textColor=colors.HexColor("#7A4B00"),
                           backColor=colors.HexColor("#FFF7E0"), borderColor=colors.HexColor("#E8C766"),
                           borderWidth=0.6, borderPadding=6, spaceBefore=4, spaceAfter=8),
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
    canvas.drawString(2 * cm, 1.2 * cm, "SLEP Valparaíso · RGM 2027 · Guía rápida: renovación de matrícula 2027")
    canvas.drawRightString(letter[0] - 2 * cm, 1.2 * cm, f"Página {doc.page}")
    canvas.restoreState()


def contenido():
    h = []
    if os.path.exists(LOGO):
        img = Image(LOGO)
        img.drawWidth, img.drawHeight = 6 * cm, 6 * cm * img.imageHeight / img.imageWidth
        h += [img, Spacer(1, 0.5 * cm)]
    h += [
        P("Guía rápida", "titulo"),
        P("Renovación de matrícula 2027<br/>Registro General de Matrícula (RGM) · Marcha blanca", "sub"),
        Spacer(1, 0.6 * cm),
        tabla([
            ["Dirigida a", "Funcionarios del colegio: Director/a, Matriculador, Profesor jefe y Visualizador colegio"],
            ["Sistema", "https://matricula.slepvalparaiso.gob.cl"],
            ["Firma del apoderado", "SIMPLE con Clave Única (trámite 59)"],
            ["Ayuda", "Menú «Ayuda y manuales» · tecnologia@slepvalparaiso.cl"],
        ], [3.5 * cm, 12.5 * cm], cabecera=False),
        Spacer(1, 0.5 * cm),
        P("En una mirada", "h2"),
        pasos([
            "Usted entra al sistema con su correo institucional de Google.",
            "En <b>Admisión Escolar</b> busca al estudiante con estado <b>Por renovar</b> y pulsa <b>Confirmar renovación</b>.",
            "Con el apoderado presente, revisa y completa domicilio, apoderado titular y suplente, y pulsa <b>Confirmar y Enviar a Firma</b>.",
            "El apoderado entra a SIMPLE con su <b>Clave Única</b> y firma los consentimientos con firma electrónica simple.",
            "El estado pasa solo a <b>Firmada</b>. Ya puede emitir el certificado de matrícula.",
        ]),
        nota("<b>Importante:</b> la firma es un acto personal del apoderado, con su propia Clave Única. "
             "El funcionario no firma por él ni usa su Clave Única en el computador del colegio."),
        P("1. Ingreso al sistema", "h1"),
        pasos([
            "Abra https://matricula.slepvalparaiso.gob.cl (la pantalla dice <b>Sistema de Gestión Educativa · Registro General de Matrícula</b>) y use <b>Iniciar sesión con Google</b>, con su correo "
            "<b>@slepvalparaiso.cl</b>. Otro dominio no ingresa.",
            "En la pantalla de seguridad lea y <b>acepte el aviso de protección de datos</b>. Solo con ese paso aceptado se habilita el resto del sistema.",
            "Si TI activó el PIN de 6 dígitos, el sistema lo pedirá en esa misma pantalla. Si lo olvidó, use «¿Olvidó su PIN?» "
            "(llega un código a su correo). Puede cambiarlo en <b>Mi cuenta / Seguridad</b>.",
        ]),
        P("Si ve «Tu acceso fue desactivado» o no puede entrar, su acceso no está activo: escriba a UATP o a "
          "tecnologia@slepvalparaiso.cl. Los directores no crean accesos; los registra UATP."),
        P("2. Perfiles del colegio", "h1"),
        tabla([
            ["Perfil", "Qué puede hacer"],
            ["Director/a", "Todo lo de su establecimiento: matricular, confirmar renovaciones, emitir documentos, Panel de Control, Asistencia, "
                           "Oferta educativa y Documentos (anula solo el Director/a)."],
            ["Matriculador", "Matricular y confirmar renovaciones en su colegio (o solo en los cursos asignados). Ve Panel de Control reducido por curso."],
            ["Profesor jefe", "Igual que el Matriculador, pero siempre limitado a los cursos que UATP le asignó (al menos uno). Panel reducido por curso."],
            ["Visualizador colegio", "Solo consulta. No matricula ni confirma renovaciones."],
        ], [3.6 * cm, 12.4 * cm]),
        P("Cada perfil ve únicamente su establecimiento. Un Matriculador o Profesor jefe con cursos asignados "
          "solo ve y modifica a los estudiantes de esos cursos."),
    ]

    h += [
        P("3. Confirmar la renovación 2027 (con el apoderado presente)", "h1"),
        P("Las pre-matrículas 2027 del colegio ya están creadas con estado <b>Por renovar</b>. No hay que matricular de nuevo "
          "a quien ya está en el colegio: se <b>confirma</b> la renovación."),
        nota("<b>Proceso anual 2027:</b> antes de abrir la matrícula, el Director/a confirma en <b>Proceso anual</b> los cursos y cupos del año "
             "(el sistema los precarga desde el año anterior y avisa si agregó o quitó cursos) y revisa que la lista SAE esté cargada. "
             "Si esa confirmación falta y el proceso la exige, el sistema lo indica con un mensaje (409)."),
        pasos([
            "Entre a <b>Admisión Escolar</b> (menú lateral o Inicio). Elija el año <b>2027</b> y, si quiere, el curso.",
            "Ubique al estudiante. En su fila verá la insignia <b>Por renovar</b> y el botón <b>Confirmar renovación</b>.",
            "Se abre «Confirmar Renovación de Matrícula». Con el apoderado al lado, revise cada sección y corrija lo que haya cambiado.",
            "Al terminar, pulse <b>Confirmar y Enviar a Firma</b>.",
        ]),
        P("Datos que pide la pantalla", "h2"),
        tabla([
            ["Sección", "Obligatorio", "Opcional"],
            ["Domicilio del estudiante", "Calle, número y comuna (el desglose sirve para ubicar el domicilio en el mapa). Si no tiene número, escriba S/N.",
             "Sector / cerro. Correo propio del estudiante (en 4° medio es obligatorio)."],
            ["Apoderado titular", "RUT, nombres, apellido paterno, teléfono, correo electrónico y su domicilio desglosado (calle, número y comuna).",
             "Parentesco, apellido materno, teléfono fijo."],
            ["Apoderado suplente", "Solo si se agrega: RUT, nombres y apellido paterno.", "Parentesco, teléfono, correo y domicilio."],
            ["Ficha médica", "Nada.", "Sistema de salud, tramo FONASA, CESFAM, alergias y otros."],
        ], [3.6 * cm, 7.2 * cm, 5.2 * cm]),
        nota("<b>Por qué importa el RUT del apoderado:</b> SIMPLE reconoce la matrícula por el RUT del apoderado titular o suplente. "
             "Si el RUT está mal escrito o la persona que firma no es ninguno de los dos, la firma no se puede asociar. "
             "Verifique el RUT con la cédula del apoderado. Elija el parentesco de la lista; si alguien ya tenía un valor antiguo, se muestra tal cual."),
        P("Si falta un dato obligatorio, el sistema lo indica en rojo y no deja continuar. Si el nombre escrito no calza con el RUT "
          "ya registrado de esa persona, el sistema avisa (409) para evitar mezclar identidades: revise el RUT."),
        P("<b>Si el alumno o la alumna repite:</b> marque <b>Alumno/a repitente</b> junto al curso, elija la letra del mismo curso que curs? el a?o anterior y confirme; al desmarcar vuelve al curso propuesto."),
        P("<b>Si el estudiante pasa a otro curso del mismo grado</b> (por ejemplo, de 4° Medio P a 4° Medio A): marque <b>Cambiar curso (otra letra del mismo nivel)</b>, elija el curso y confirme el aviso; el sistema lo anota en observaciones."),
        P("4. Firma del apoderado en SIMPLE con Clave Única", "h1"),
        P("Al confirmar, la matrícula queda en <b>Pendiente firma</b> y aparece una ventana con un <b>código QR</b>, el enlace de firma y el "
          "<b>RUT del estudiante y el año</b>. SIMPLE no los trae cargados: el apoderado debe escribirlos."),
        pasos([
            "El apoderado escanea el QR con su celular (o abre el enlace): "
            f"<font size=8>{URL_SIMPLE}</font>",
            "Ingresa con su <b>Clave Única</b>.",
            "Escribe el <b>RUT del estudiante</b> y el <b>año escolar</b> (2027).",
            "SIMPLE detecta la matrícula porque el RUT de quien firma es el del apoderado titular o suplente registrado.",
            "El apoderado responde y firma con <b>firma electrónica simple</b>: (a) opción de <b>religión</b>; (b) aceptación del "
            "<b>Reglamento Interno</b> del establecimiento (no es el PME); (c) <b>autorización de entrevistas</b>; "
            "(d) <b>autorización de uso de imagen</b>.",
            "SIMPLE le envía una copia por correo. El sistema recibe el resultado y la matrícula pasa sola a <b>Firmada</b>.",
        ]),
        P("Si cerró la ventana del QR, vuelva a Admisión Escolar y abra en el menú de la fila (botón de acciones) la opción "
          "<b>Ver QR / enlace de firma</b> mientras la matrícula siga pendiente."),
        P("Si SIMPLE rechaza la firma", "h2"),
        tabla([
            ["Mensaje o situación", "Qué hacer"],
            ["No hay matrícula para ese RUT y año", "Revisar el RUT del estudiante y que el año sea 2027."],
            ["El firmante no coincide con el apoderado", "Firmó otra persona. Corregir en la ficha el apoderado titular o suplente y volver a firmar."],
            ["El alumno no tiene apoderado cargado", "Confirmar la renovación con los datos del apoderado antes de enviar a firma."],
        ], [6.4 * cm, 9.6 * cm]),
        PageBreak(),
    ]

    h += [
        P("5. Firma manual (papel): sin Clave Única, o Clave Única bloqueada o SIMPLE caído", "h1"),
        P("Si el apoderado no tiene Clave Única, se le bloqueó o SIMPLE no responde, el funcionario registra la firma en papel, con el apoderado presente:"),
        pasos([
            "En <b>Admisión Escolar</b>, en la fila de la matrícula (que espera firma), abra el menú de acciones y pulse <b>Firma manual (papel)</b>. "
            "También está en la ventana «Falta la firma» que aparece al registrar una matrícula nueva con envío digital.",
            "Pulse <b>Descargar ficha para firmar</b>, imprímala y haga que el apoderado marque las 4 autorizaciones y firme.",
            "Escanee la ficha firmada (PDF, JPG o PNG, máximo 5 MB) y pulse <b>Ya tengo la ficha firmada</b>.",
            "Transcriba las respuestas: religión, Reglamento Interno y acta de compromiso, entrevistas y uso de imagen.",
            "Suba el escaneo, marque la declaración «el apoderado estuvo presente y firmó en mi presencia» y pulse <b>Registrar firma manual</b>.",
            "La fila queda <b>Firmada (papel)</b>; el escaneo se ve con <b>Ver escaneo de firma manual</b>.",
        "Si eligió <b>Manual (Papel)</b> al matricular, la matrícula queda registrada con la marca <b>Falta ficha firmada (papel)</b>: use <b>Descargar ficha para firmar</b> y <b>Registrar firma manual</b> (en la ventana final o en el menú de la fila) para subir la ficha firmada.",
        ]),
        P("Matrícula nueva: en el último paso del asistente también puede elegir <b>Firma presencial (papel)</b> desde el inicio; "
          "el sistema genera los documentos para imprimir y firmar en el establecimiento."),
        nota("Pueden registrarla el Director/a, el Matriculador y el Profesor jefe (solo sus cursos). Una matrícula ya Firmada no admite otra firma. "
             "Si más tarde llega igual una firma de SIMPLE, esa pasa a ser la vigente y el escaneo queda como respaldo."),
        P("6. Estados y insignias de la grilla", "h1"),
        tabla([
            ["Insignia", "Qué significa", "Qué hacer"],
            ["Por renovar", "Pre-matrícula 2027 creada; falta confirmar.", "Pulsar «Confirmar renovación» con el apoderado."],
            ["Pendiente firma", "Renovación confirmada; espera la firma del apoderado en SIMPLE.", "Avisar al apoderado; ver QR / enlace de firma."],
            ["Firmada", "El apoderado firmó. La matrícula quedó formalizada.", "Emitir el certificado si lo piden."],
            ["No renueva / Egresado", "El estudiante no continúa en el colegio o egresó.", "Sin acción de renovación."],
            ["Promovido / Repitente / Trasladado", "Resultado respecto del año anterior, o traslado a otro colegio.", "Informativo."],
        ], [3.6 * cm, 6.6 * cm, 5.8 * cm]),
        P("El botón <b>Emitir documento</b> aparece en la fila solo cuando la matrícula está activa y ya no está en renovación (es decir, no «Por renovar» ni «Pendiente firma»): "
          "en una renovación, apenas queda <b>Firmada</b>. En el menú de cada fila hay además acciones como Firma manual (papel), Respaldos, Mover de curso y Retirar."),
        P("Año de matrícula (2026 o 2027)", "h2"),
        P("Con la admisión 2027 abierta, el asistente propone <b>2027</b>. Si elige 2026, un aviso «¿Matricular en 2026?» pide confirmar: solo corresponde a un ingreso "
          "o traslado del año que termina, y cierra como traslado la matrícula del colegio de origen. Elija <b>Cambiar a 2027</b> si no es el caso. "
          "El curso que se guarda es el que muestra el selector: revíselo antes de continuar."),
        P("Curso lleno: el Matriculador y el Profesor jefe no pueden matricular sobre la capacidad registrada del curso; lo hace el Director/a."),
        P("7. Matricular a un estudiante nuevo", "h1"),
        P("Para quien no tiene pre-matrícula (nuevo, o llega de otro colegio) use <b>Matricular estudiante</b> (botón destacado en Inicio). "
          "El asistente tiene cinco pasos:"),
        tabla([
            ["Paso", "Qué se hace"],
            ["1. Buscar", "Buscar por RUN o IPE. Si el estudiante ya existe se carga su ficha."],
            ["2. Situación", "Ficha y procedencia. Si viene de otro colegio, el sistema avisa y registra el traslado. "
                             "Si tiene una renovación pendiente en este colegio, indica usar «Confirmar renovación»."],
            ["3. Datos y curso", "Colegio, plan y curso. El sistema avisa, sin bloquear, si el curso no tiene reconocimiento oficial o "
                                 "está en o sobre su capacidad (Oferta educativa)."],
            ["4. Respaldos", "Documentos de apoyo. Si hay sobrecupo se adjunta la resolución."],
            ["5. Confirmar", "Elegir «Envío digital (Clave Única)» o «Firma presencial (papel)» y registrar."],
        ], [3.2 * cm, 12.8 * cm]),
        P("Los años de matrícula permitidos dependen de que el período de admisión esté abierto: el año siguiente solo se habilita cuando "
          "TI lo activa. Si el sistema responde que el período aún no está abierto, consulte a TI. Con 2027 abierto, el campo <b>Año escolar</b> del paso 3 propone 2027; "
          "elegir 2026 pide una confirmación (ver sección 6)."),
        PageBreak(),
    ]

    h += [
        P("8. Lista SAE: quién puede matricularse", "h1"),
        P("El Sistema de Admisión Escolar (SAE) entrega a cada colegio una lista con el resultado de sus postulantes. "
          "Cuando esa lista está cargada en el sistema, el RGM no deja matricular a quien el SAE no asignó al colegio."),
        tabla([
            ["Estado en la lista", "Qué hace el sistema"],
            ["Nuevo o Continúa", "Se puede matricular. Si el curso elegido no es el que indica el SAE, solo avisa."],
            ["Se va", "<b>Bloquea.</b> El estudiante fue asignado a otro colegio."],
            ["No figura (y no es alumno del colegio)", "<b>Bloquea.</b> No postuló a este colegio."],
            ["No figura (pero es alumno del colegio)", "Permite, con un aviso para que revise la lista."],
            ["Estado no reconocido", "<b>Bloquea</b> hasta que se revise."],
        ], [5.6 * cm, 10.4 * cm]),
        P("Qué decirle al apoderado", "h2"),
        P("Si el sistema bloquea, muestra un mensaje en rojo. Explique que el sistema de admisión indica que el estudiante no continúa "
          "en este establecimiento (o no figura entre sus resultados), por lo que no corresponde matricularlo aquí. "
          "Si el apoderado discrepa, debe consultar su resultado en el SAE; el colegio no puede saltarse el bloqueo por su cuenta."),
        P("Excepción con motivo", "h2"),
        vinetas([
            "El <b>Director/a</b> puede autorizar una excepción escribiendo un motivo de 10 a 500 caracteres (por ejemplo, un nivel fuera del SAE). "
            "Queda registrada y la matrícula muestra la insignia <b>Excepción SAE</b>. Sirve para un solo uso.",
            "El <b>Matriculador</b> y el <b>Profesor jefe</b> no pueden autorizar: pulsan <b>Solicitar excepción</b> con el motivo y el Director/a "
            "recibe un aviso para aprobarla o rechazarla.",
        ]),
        P("<b>Cupos y «por confirmar»:</b> junto al curso verá «Cupos · Matriculados · Por confirmar · Vacantes hoy». Solo los matriculados reales "
          "llenan el curso; las pre-matrículas por confirmar avisan pero no bloquean. Si un alumno antiguo no volverá, el Director/a lo marca «No renueva» "
          "(menú de la fila, con motivo) y el cupo se libera."),
        P("<b>No renueva (SAE):</b> en la pre-matrícula de un alumno que figura «Se va», el Director/a puede marcar «No renueva (SAE)» desde el menú de la fila. "
          "No borra nada ni cambia el estado de la matrícula."),
        nota("Si el colegio aún no cargó la lista SAE, el sistema funciona como siempre y solo muestra un aviso informativo."),
        P("9. Certificados y verificador público", "h1"),
        pasos([
            "En Admisión Escolar, en una matrícula activa y sin renovación pendiente, pulse <b>Emitir documento</b>. La ventana indica si se emite como "
            "<b>Alumno Regular</b> (desde el inicio de clases) o como <b>Certificado de matrícula</b> (antes del inicio, sin la frase «Alumno Regular»).",
            "Para enviarlo por correo marque <b>Enviar al apoderado titular</b> y/o <b>Enviar a otro correo</b> (máximo 3 destinatarios por emisión) y pulse <b>Enviar Correos</b>.",
            "El PDF lleva el sello «Firma electrónica simple», un código <b>RGM-XXXX-XXXX-XXXX</b> y un <b>código QR</b>.",
            "Cualquier persona (por ejemplo un apoderado) puede comprobar su autenticidad, <b>sin iniciar sesión</b>, escaneando el QR o "
            "ingresando el código en https://matricula.slepvalparaiso.gob.cl/verificar.",
        ]),
        P("El verificador solo confirma que el documento fue emitido por el sistema y no está anulado; muestra datos mínimos. "
          "No informa la situación actual del estudiante."),
        P("10. Panel de Control", "h1"),
        vinetas([
            "<b>Director/a:</b> Panel de Control completo, con el proceso de renovación (por renovar, pendiente de firma, firmadas, "
            "egresa o no renueva) y el semáforo de calidad del dato.",
            "<b>Matriculador y Profesor jefe:</b> Panel reducido, con el proceso de renovación y el semáforo de calidad solo de sus cursos.",
            "<b>Visualizador colegio:</b> consulta el Panel de su colegio.",
            "<b>Proyección 2027</b> (arriba del Panel): alumnos esperados (continuidad + nuevos del SAE que aún no se matriculan) contra "
            "matriculados y capacidad. <b>% avance</b> = matriculados / proyectados (cuánto falta para matricular a los esperados); "
            "<b>% ocupación</b> = matriculados / capacidad (cuán llenas están las salas). El botón <b>Ver nuevos SAE pendientes</b> abre la lista SAE.",
            "<b>Matriculados</b> son los alumnos con matrícula vigente; las pre-matrículas que el apoderado aún no confirma se muestran aparte como <b>por confirmar</b>. El avance de firmas incluye renovaciones y matrículas nuevas.",
        ]),
        P("Úselo cada día durante la marcha blanca para ver cuántas renovaciones faltan por confirmar y cuántas esperan firma."),
        P("11. Asistente de configuración del proceso 2027 (Director/a)", "h1"),
        P("Antes de matricular, el Director/a deja lista la configuración del colegio con el <b>asistente</b>. Si no sabe qué falta, "
          "en <b>Admisión Escolar</b> pulse <b>Continuar configuración</b> en el recuadro <b>Proceso de matrícula 2027</b>: lo lleva al primer paso pendiente."),
        pasos([
            "<b>Cursos y cupos:</b> revise los cursos precargados, agregue o quite e indique <b>solo la capacidad autorizada</b> de cada sala (máximo de estudiantes). El sistema descuenta solo a los que continúan y a los nuevos del SAE: no reste usted. Luego pulse <b>Confirmar estructura</b>.",
            "<b>Lista SAE:</b> pulse <b>Subir lista SAE</b>, o <b>Declarar que no aplica</b> con el motivo. Si alguien de su equipo debe ayudar con el SAE, "
            "pulse <b>Solicitar acceso del Encargado/a SAE</b>.",
            "<b>Régimen del calendario:</b> se abre Calendario y cursos; registre semestral o trimestral, guarde y pulse <b>Volver al asistente</b>.",
            "<b>Reconocimiento oficial:</b> opcional.",
            "<b>Revisión y activación:</b> revise las alertas, marque la declaración y pulse <b>Activar proceso 2027</b>. "
            "Si el botón está deshabilitado, el texto bajo él dice qué falta.",
        ]),
        vinetas([
            "Puede ir y volver entre pasos; el sistema recuerda en cuál quedó.",
            "Los pendientes aparecen en color con un número que indica cuántos faltan. Al pulsar un ítem pendiente del recuadro, el sistema abre el paso que lo completa.",
            "La <b>campana</b> de arriba avisa cada paso pendiente y cada alerta crítica. Al pulsar el aviso se abre el paso. Cuando completa el paso, "
            "el aviso se marca solo como <b>Resuelto</b>.",
            "Matriculador y Visualizador ven el estado sin botones: <b>Pida a su Director/a</b>.",
            "Los avisos rojos de <b>déficit de cupos</b> no impiden confirmar la estructura; solo bloquea un curso sin capacidad autorizada.",
        ]),
        P("12. Pedir acceso para su equipo (Director/a)", "h1"),
        P("En <b>Mi cuenta</b> abra la tarjeta <b>Mi equipo</b> (o el ítem del menú <b>Solicitar acceso para mi equipo</b>). Ya trae su colegio. "
          "Por cada persona escriba nombre y correo @slepvalparaiso.cl, elija la <b>Función</b> y revise el perfil propuesto:"),
        tabla([
            ["Función", "Perfil propuesto"],
            ["Encargado/a SAE", "Matriculador (sin cursos). La carga de la lista SAE sigue siendo del Director/a."],
            ["Encargado/a de matrícula", "Matriculador (cursos opcionales)"],
            ["Profesor/a jefe", "Profesor jefe (al menos un curso)"],
            ["Inspectoría, solo consulta u otra función", "Visualizador colegio (solo lectura)"],
        ], [5.5 * cm, 10.5 * cm]),
        Spacer(1, 4),
        P("Envíe la solicitud y siga su estado en <b>Mis solicitudes</b>. UATP la aprueba o la rechaza; usted recibe el resultado en la campana y por correo "
          "(si la rechazan, con el motivo). Mientras esté pendiente puede cancelarla."),
        P("13. Novedades", "h1"),
        vinetas([
            "<b>Pre-kínder y Kínder:</b> el Director/a ya puede agregarlos en Cursos y cupos eligiendo el tipo <b>Parvularia</b> (Pre-kínder NT1 y Kínder NT2).",
            "<b>Restricciones de personas:</b> el Director/a registra en la ficha a quién no entregar o informar al estudiante (orden judicial o medida de protección). "
            "Aparece como banner rojo en la ficha y un ícono en las listas. Es solo una alerta: no bloquea. Dato sensible, trátelo con reserva.",
            "<b>Educación de adultos (RBD 12146 y 1507):</b> no se pide apoderado; firma el propio estudiante.",
            "<b>Pedir acceso para su equipo</b> no se bloquea: puede solicitar cualquier perfil.",
        ]),
        P("14. Cómo pedir ayuda", "h1"),
        vinetas([
            "Dentro del sistema: menú <b>Ayuda y manuales</b> (en el menú lateral y en Inicio). Ahí están esta guía, el Manual de Directores "
            "y la presentación del sistema.",
            "En <b>Ayuda y manuales</b> hay además un <b>Glosario</b> con buscador (ruta /ayuda/glosario); junto a varios términos del sistema aparece un icono de "
            "interrogación que explica el término al pasar el cursor o tocarlo.",
            "Soporte técnico: Área de Tecnología e Informática, <b>tecnologia@slepvalparaiso.cl</b>.",
            "Accesos de funcionarios (altas, cursos, desactivar): UATP. Pídalos desde <b>Solicitar acceso para mi equipo</b>.",
        ]),
        P("Al reportar un problema indique: su correo, el RBD, el RUT del estudiante (no su ficha completa), la pantalla, qué pulsó y el mensaje "
          "que apareció (idealmente con una captura sin datos sensibles). Esto acelera la respuesta."),
        nota("<b>Cuidado con los datos:</b> el sistema trata datos de menores. No comparta capturas con datos personales por medios abiertos, "
             "no preste su sesión y cierre sesión en computadores compartidos."),
    ]
    return h


def generar():
    doc = SimpleDocTemplate(SALIDA, pagesize=letter, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                            bottomMargin=2 * cm, title="Guía rápida: renovación de matrícula 2027",
                            author="SLEP Valparaíso · Área de Tecnología e Informática")
    doc.build(contenido(), onFirstPage=pie_pagina, onLaterPages=pie_pagina)
    print("Generado:", SALIDA)


if __name__ == "__main__":
    generar()
