import smtplib
import io
from typing import Union
from services import correo_limitador
from services.email_html import construir_correo
from services import email_html as eh
import config as _config
from datetime import date
import reglas_informe as ri
from config import EMAIL_REMITENTE, PASSWORD_APP, SMTP_SERVER, SMTP_PORT, FRONTEND_URL

# Todos los correos usan la plantilla institucional (texto plano + HTML con logo incrustado)
# y salen por correo_limitador.enviar(msg, urgente=...).


def _extract_pdf_bytes(pdf_source: Union[io.BytesIO, bytes, None]) -> bytes:
    if pdf_source is None:
        return None
    if isinstance(pdf_source, bytes):
        return pdf_source
    if hasattr(pdf_source, 'getvalue'):
        return pdf_source.getvalue()
    if hasattr(pdf_source, 'read'):
        pdf_source.seek(0)
        return pdf_source.read()
    return None


# --- 1. FUNCIÓN: Emisión general de certificados ---
def enviar_certificado_por_correo(destinatarios: list[str], pdf_buffer: Union[io.BytesIO, bytes], titulo_pdf: str, nombre_completo: str, rut_estudiante: str) -> tuple[bool, str]:
    if not EMAIL_REMITENTE or not PASSWORD_APP:
        print("[EMAIL] Credenciales de correo no configuradas. Correo simulado/omitido.")
        return False, "Credenciales SMTP no configuradas."
    try:
        pdf_bytes = _extract_pdf_bytes(pdf_buffer)
        msg = construir_correo(
            asunto=f"{titulo_pdf} - {nombre_completo}",
            destinatarios=destinatarios,
            titulo=titulo_pdf,
            parrafos=[
                "Estimado/a,",
                f"Adjuntamos el {titulo_pdf} correspondiente al estudiante {nombre_completo}.",
                "Saludos cordiales, Sistema RGM SLEP.",
            ],
            adjuntos=[(pdf_bytes, f"Certificado_{rut_estudiante}.pdf")] if pdf_bytes else None,
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Certificado enviado correctamente."
    except Exception as e:
        error_msg = str(e)
        print(f"Error al enviar certificado por correo: {error_msg}")
        return False, error_msg


def enviar_certificado_matricula(destinatarios: list[str], pdf_buffer: Union[io.BytesIO, bytes], titulo_pdf: str,
                                 datos: dict, codigo: str) -> tuple[bool, str]:
    """Certificado de matricula / alumno regular al apoderado: correo HTML institucional con el PDF adjunto
    (con QR y codigo de verificacion). Sin datos de salud ni RUN en el cuerpo. Sale por correo_limitador."""
    if not EMAIL_REMITENTE or not PASSWORD_APP:
        print("[EMAIL] Credenciales de correo no configuradas. Correo simulado/omitido.")
        return False, "Credenciales SMTP no configuradas."
    try:
        pdf_bytes = _extract_pdf_bytes(pdf_buffer)
        nombre = datos.get("nombre_completo", "")
        colegio = str(datos.get("nombre_colegio", "")).split("(")[0].strip()
        rbd = str(datos.get("rbd_colegio", "") or "").strip()
        colegio_rbd = f"{colegio} (RBD {rbd})" if rbd else colegio
        parrafos = [
            "Estimado/a apoderado/a,",
            f"Adjuntamos el {titulo_pdf} del estudiante {nombre}, año escolar {datos.get('anio')}, "
            f"del establecimiento {colegio_rbd}.",
        ]
        if codigo:
            parrafos.append(f"Código de verificación: {codigo}. Puede comprobar su autenticidad con el código QR del "
                            "documento o ingresando el código en la página de verificación.")
        msg = construir_correo(
            asunto=f"{titulo_pdf} - {nombre}",
            destinatarios=destinatarios,
            titulo=titulo_pdf,
            parrafos=parrafos,
            boton=("Verificar documento", f"{FRONTEND_URL}/verificar?c={codigo}") if codigo and str(codigo).startswith("RGM-") else None,
            adjuntos=[(pdf_bytes, f"{titulo_pdf.replace(' ', '_')}.pdf")] if pdf_bytes else None,
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Certificado enviado correctamente."
    except Exception as e:
        print(f"Error al enviar certificado por correo: {e}")
        return False, str(e)


# --- 2. FUNCIÓN: Solicitud de Retiro (Envía link de encuesta obligatorio, SIN certificado previo) ---
def enviar_correo_solicitud_retiro(correo_destino: str, id_matricula: int, nombre_alumno: str, fecha_retiro: str = "") -> tuple[bool, str]:
    if not EMAIL_REMITENTE or not PASSWORD_APP:
        print("[EMAIL] Credenciales de correo no configuradas. Correo de solicitud de retiro simulado/omitido.")
        return False, "Credenciales SMTP no configuradas."
    try:
        link_cuestionario = f"{FRONTEND_URL}/encuesta-retiro/{id_matricula}"
        msg = construir_correo(
            asunto='⚠️ Solicitud de Retiro Escolar - Cuestionario Obligatorio SLEP',
            destinatarios=correo_destino,
            titulo="Solicitud de retiro escolar",
            parrafos=[
                "Estimado(a) Apoderado(a),",
                f"Se ha iniciado un trámite de retiro escolar para el estudiante {nombre_alumno}" + (f" con fecha efectiva {fecha_retiro}." if fecha_retiro else "."),
                "IMPORTANTE: Para que este retiro se haga efectivo y se oficialice la baja en los registros del establecimiento y del SLEP, es un requisito legal y obligatorio que complete el cuestionario confidencial del siguiente enlace.",
                "Una vez que complete y envíe sus respuestas, el retiro quedará automáticamente confirmado en la plataforma y se le remitirá de inmediato su Certificado Oficial de Retiro.",
            ],
            texto_plano=(
                f"Estimado(a) Apoderado(a),\n\n"
                f"Se ha iniciado un trámite de retiro escolar para el estudiante {nombre_alumno}" + (f" con fecha efectiva {fecha_retiro}." if fecha_retiro else ".") + "\n\n"
                f"IMPORTANTE: Para que este retiro se haga efectivo y se oficialice la baja en los registros del establecimiento y del SLEP, es un requisito legal y obligatorio que complete el siguiente cuestionario confidencial:\n\n"
                f"Enlace al Cuestionario Obligatorio:\n"
                f"{link_cuestionario}\n\n"
                f"Una vez que complete y envíe sus respuestas, el retiro quedará automáticamente confirmado en la plataforma y se le remitirá de inmediato su Certificado Oficial de Retiro.\n\n"
                f"Atentamente,\nSistema RGM - SLEP Valparaíso"
            ),
            boton=("Completar cuestionario obligatorio", link_cuestionario),
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Correo de solicitud de retiro enviado correctamente."
    except Exception as e:
        error_msg = str(e)
        print(f"No se pudo enviar el correo de solicitud de retiro: {error_msg}")
        return False, error_msg


# --- 2b. FUNCIÓN: Confirmación de Retiro Formalizado (Con Certificado Oficial) ---
def enviar_correo_confirmacion_retiro(correo_destino: str, id_matricula: int, nombre_alumno: str, pdf_buffer: Union[io.BytesIO, bytes] = None) -> tuple[bool, str]:
    if not EMAIL_REMITENTE or not PASSWORD_APP:
        print("[EMAIL] Credenciales de correo no configuradas. Correo de confirmación de retiro simulado/omitido.")
        return False, "Credenciales SMTP no configuradas."
    try:
        pdf_bytes = _extract_pdf_bytes(pdf_buffer)
        msg = construir_correo(
            asunto='✅ Retiro Confirmado y Certificado Oficial - SLEP Valparaíso',
            destinatarios=correo_destino,
            titulo="Retiro confirmado",
            parrafos=[
                "Estimado(a) Apoderado(a),",
                "Hemos recibido exitosamente sus respuestas al cuestionario de retiro.",
                f"El retiro del estudiante {nombre_alumno} ha sido formalizado y procesado en el sistema oficial RGM.",
                "Adjunto a este correo encontrará el Certificado Oficial de Retiro con su respectivo código de validación institucional.",
            ],
            adjuntos=[(pdf_bytes, f"Certificado_Retiro_{nombre_alumno.replace(' ', '_')}.pdf")] if pdf_bytes else None,
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Correo de confirmación de retiro con certificado enviado correctamente."
    except Exception as e:
        error_msg = str(e)
        print(f"No se pudo enviar el correo de confirmación de retiro: {error_msg}")
        return False, error_msg


# Alias de compatibilidad
enviar_correo_retiro = enviar_correo_solicitud_retiro


# --- 3. FUNCIÓN: Solicitud de Traslado de Curso (Envía link de justificación, SIN certificado previo) ---
def enviar_correo_solicitud_cambio_curso(correo_destino: str, id_matricula: int, nombre_alumno: str, nuevo_curso: str) -> tuple[bool, str]:
    if not EMAIL_REMITENTE or not PASSWORD_APP:
        print("[EMAIL] Credenciales de correo no configuradas. Correo de solicitud de traslado simulado/omitido.")
        return False, "Credenciales SMTP no configuradas."
    try:
        link_cuestionario = f"{FRONTEND_URL}/encuesta-cambio-curso/{id_matricula}"
        msg = construir_correo(
            asunto='⚠️ Solicitud de Cambio de Curso - Justificación Obligatoria SLEP',
            destinatarios=correo_destino,
            titulo="Solicitud de cambio de curso",
            parrafos=[
                "Estimado(a) Apoderado(a),",
                f"Se ha solicitado el cambio de curso del estudiante {nombre_alumno} hacia el curso {nuevo_curso}.",
                "IMPORTANTE: Para que este cambio de curso se HAGA EFECTIVO y se formalice la reasignación de sala, es un requisito obligatorio que justifique los motivos completando el formulario del siguiente enlace.",
                "Una vez que envíe el formulario con su justificación, el traslado se aplicará inmediatamente en el sistema y se le remitirá su comprobante oficial.",
            ],
            texto_plano=(
                f"Estimado(a) Apoderado(a),\n\n"
                f"Se ha solicitado el cambio de curso del estudiante {nombre_alumno} hacia el curso {nuevo_curso}.\n\n"
                f"IMPORTANTE: Para que este cambio de curso se HAGA EFECTIVO y se formalice la reasignación de sala, es un requisito obligatorio que justifique los motivos completando el siguiente formulario:\n\n"
                f"Enlace a la Justificación de Traslado:\n"
                f"{link_cuestionario}\n\n"
                f"Una vez que envíe el formulario con su justificación, el traslado se aplicará inmediatamente en el sistema y se le remitirá su comprobante oficial.\n\n"
                f"Atentamente,\nSistema RGM - SLEP Valparaíso"
            ),
            boton=("Completar justificación de traslado", link_cuestionario),
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Correo de solicitud de traslado enviado correctamente."
    except Exception as e:
        error_msg = str(e)
        print(f"No se pudo enviar el correo de solicitud de traslado: {error_msg}")
        return False, error_msg


# --- 3b. FUNCIÓN: Confirmación de Traslado de Curso Formalizado (Con Comprobante Oficial) ---
def enviar_correo_confirmacion_cambio_curso(correo_destino: str, id_matricula: int, nombre_alumno: str, nuevo_curso: str, pdf_buffer: Union[io.BytesIO, bytes] = None) -> tuple[bool, str]:
    if not EMAIL_REMITENTE or not PASSWORD_APP:
        print("[EMAIL] Credenciales de correo no configuradas. Correo de confirmación de traslado simulado/omitido.")
        return False, "Credenciales SMTP no configuradas."
    try:
        pdf_bytes = _extract_pdf_bytes(pdf_buffer)
        msg = construir_correo(
            asunto='✅ Traslado de Curso Confirmado y Comprobante Oficial - SLEP Valparaíso',
            destinatarios=correo_destino,
            titulo="Traslado de curso confirmado",
            parrafos=[
                "Estimado(a) Apoderado(a),",
                "Hemos recibido exitosamente la justificación del traslado.",
                f"El estudiante {nombre_alumno} ha sido asignado oficialmente al curso {nuevo_curso}.",
                "Adjunto a este correo encontrará el Comprobante Oficial de Traslado de Curso.",
            ],
            adjuntos=[(pdf_bytes, f"Traslado_Curso_{nombre_alumno.replace(' ', '_')}.pdf")] if pdf_bytes else None,
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Correo de confirmación de traslado enviado correctamente."
    except Exception as e:
        error_msg = str(e)
        print(f"No se pudo enviar el correo de confirmación de traslado: {error_msg}")
        return False, error_msg


# Alias de compatibilidad
enviar_correo_cambio_curso = enviar_correo_solicitud_cambio_curso


# --- 8. FUNCIÓN: Confirmación de matrícula al apoderado (no bloqueante, nunca lanza) ---
def enviar_correo_confirmacion_matricula(correo_destino: str, nombre_alumno: str, colegio: str, curso: str, anio) -> tuple[bool, str]:
    """Aviso institucional de que la matrícula quedó registrada. Sin RUN, domicilio ni datos de salud."""
    try:
        if not correo_destino:
            return False, "Sin correo de destino."
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            print("[EMAIL] Credenciales de correo no configuradas. Confirmación de matrícula omitida.")
            return False, "Credenciales SMTP no configuradas."
        msg = construir_correo(
            asunto=f"Confirmación de matrícula {anio} - {nombre_alumno}",
            destinatarios=correo_destino,
            titulo=f"Matrícula {anio} registrada",
            parrafos=[
                "Estimado(a) Apoderado(a),",
                f"Le informamos que la matrícula del estudiante {nombre_alumno} quedó registrada para el año escolar {anio}.",
                f"Establecimiento: {colegio}",
                f"Curso: {curso}",
                "Si algún dato no corresponde, comuníquese con el establecimiento.",
            ],
            texto_plano=(
                f"Estimado(a) Apoderado(a),\n\n"
                f"Le informamos que la matrícula del estudiante {nombre_alumno} quedó registrada para el año escolar {anio}.\n\n"
                f"Establecimiento: {colegio}\n"
                f"Curso: {curso}\n\n"
                f"Si algún dato no corresponde, comuníquese con el establecimiento.\n\n"
                f"Atentamente,\nSistema RGM - SLEP Valparaíso"
            ),
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Confirmación de matrícula enviada."
    except Exception as e:
        print(f"Error al enviar confirmación de matrícula: {e}")
        return False, str(e)


# --- 9. FUNCIÓN: Correo de prueba (diagnóstico de TI) ---
def enviar_correo_prueba(correo_destino: str) -> tuple[bool, str]:
    try:
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            return False, "Credenciales SMTP no configuradas."
        texto = "Este es un correo de prueba del Sistema RGM - SLEP Valparaíso. Si lo recibió, el envío de correos funciona."
        msg = construir_correo(
            asunto="Prueba de correo - Sistema RGM",
            destinatarios=correo_destino,
            titulo="Prueba de correo",
            parrafos=[texto],
            texto_plano=texto,
        )
        correo_limitador.enviar(msg, urgente=True)
        return True, "Correo de prueba enviado."
    except Exception as e:
        return False, str(e)


# --- 10. FUNCION: Codigo de un solo uso para recuperar el PIN ---
def enviar_correo_codigo_pin(correo_destino: str, codigo: str, vigencia_minutos: int) -> tuple[bool, str]:
    """El codigo viaja solo en este correo. No se registra en logs ni se devuelve al navegador."""
    try:
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            return False, "Credenciales SMTP no configuradas."
        aviso = f"Vence en {vigencia_minutos} minutos y solo sirve una vez. No lo comparta con nadie: TI nunca se lo pedirá."
        msg = construir_correo(
            asunto="Código para recuperar su PIN - Sistema RGM",
            destinatarios=correo_destino,
            titulo="Recuperación de PIN",
            parrafos=[
                "Recibimos una solicitud para recuperar su PIN del Sistema RGM - SLEP Valparaíso.",
                f"Su código de un solo uso es: {codigo}",
                aviso,
                "Si usted no lo solicitó, ignore este correo y avise a tecnologia@slepvalparaiso.cl.",
            ],
            texto_plano=(
                "Recibimos una solicitud para recuperar su PIN del Sistema RGM - SLEP Valparaíso.\n\n"
                f"Su código de un solo uso es: {codigo}\n\n"
                f"{aviso}\n"
                "Si usted no lo solicitó, ignore este correo y avise a tecnologia@slepvalparaiso.cl."
            ),
        )
        correo_limitador.enviar(msg, urgente=True)
        return True, "Código enviado."
    except Exception as e:
        print(f"[EMAIL] No se pudo enviar el código de recuperación de PIN: {type(e).__name__}")
        return False, "No se pudo enviar el correo."


# --- 11. FUNCION: Distribucion de un memorandum firmado (gestion documental, steering 25) ---
def enviar_memorandum(destinatarios: list[str], folio: str, materia: str, remitente: str, colegio: str,
                      pdf_bytes: bytes = None, url_sistema: str = "", codigo: str = "") -> tuple[bool, str]:
    """Memorandum firmado a destinatarios internos y externos. Con pdf_bytes lo adjunta; sin adjunto (documento
    sensible) el correo solo avisa y pide ingresar al sistema. Sale por correo_limitador como el resto."""
    try:
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            return False, "Credenciales SMTP no configuradas."
        parrafos = [
            "Estimado(a),",
            f"{remitente} ({colegio}) le comunica el memorándum {folio}.",
        ]
        # Sin adjunto (documento sensible) el correo no revela la materia ni el codigo.
        if pdf_bytes:
            parrafos.append(f"Materia: {materia}")
            parrafos.append("Encontrará el documento firmado adjunto en formato PDF.")
        else:
            parrafos.append("Este documento es de carácter reservado y no se adjunta. Ingrese al sistema con su cuenta institucional para verlo.")
        if codigo and pdf_bytes:
            parrafos.append(f"Código de verificación: {codigo}. Puede comprobar su autenticidad en {FRONTEND_URL}/verificar")
        msg = construir_correo(
            asunto=f"Memorándum {folio} - {colegio}",
            destinatarios=destinatarios,
            titulo=f"Memorándum {folio}",
            parrafos=parrafos,
            boton=("Ingresar al sistema", url_sistema) if (url_sistema and not pdf_bytes) else None,
            adjuntos=[(pdf_bytes, f"{folio}.pdf")] if pdf_bytes else None,
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Memorándum enviado."
    except Exception as e:
        print(f"Error al enviar memorándum: {e}")
        return False, str(e)


# --- Anulación de matrícula (steering 26): sin RUN, domicilio ni salud ---
_TITULOS_ANULACION = {
    "anulada": ("Matrícula anulada", "se anuló"),
    "aprobada": ("Anulación de matrícula aprobada", "se anuló (solicitud aprobada)"),
    "rechazada": ("Solicitud de anulación rechazada", "no se anuló (solicitud rechazada)"),
}


def enviar_aviso_anulacion_matricula(destinos, nombre_alumno: str, colegio: str, curso: str, anio, motivo: str, actor: str, tipo: str = "anulada") -> tuple[bool, str]:
    """Avisa al funcionario que registró la matrícula y al solicitante. tipo: anulada | aprobada | rechazada. Nunca lanza."""
    try:
        destinos = [d for d in (destinos or []) if d]
        if not destinos:
            return False, "Sin correo de destino."
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            print("[EMAIL] Credenciales de correo no configuradas. Aviso de anulación omitido.")
            return False, "Credenciales SMTP no configuradas."
        titulo, verbo = _TITULOS_ANULACION.get(tipo, _TITULOS_ANULACION["anulada"])
        enlace = f"{FRONTEND_URL}/matriculas"
        parrafos = [
            f"La matrícula {anio} de {nombre_alumno} ({colegio}, {curso}) {verbo}.",
            f"Responsable: {actor}",
            f"Motivo: {motivo}",
            "La anulación no borra información: el registro queda con su motivo y la auditoría. El correlativo no se reutiliza "
            "y no se revierten retiros ni promociones que esa matrícula haya provocado en otros registros.",
        ]
        msg = construir_correo(
            asunto=f"{titulo} - {nombre_alumno}",
            destinatarios=destinos,
            titulo=titulo,
            parrafos=parrafos,
            boton=("Ir a Admisión Escolar", enlace),
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Aviso de anulación enviado."
    except Exception as e:
        print(f"Error al enviar aviso de anulación: {e}")
        return False, str(e)


def enviar_aviso_solicitud_anulacion(destinos, nombre_alumno: str, colegio: str, curso: str, anio, motivo: str, solicitante: str) -> tuple[bool, str]:
    """Avisa al Director/a que hay una solicitud de anulación por resolver. Nunca lanza."""
    try:
        destinos = [d for d in (destinos or []) if d]
        if not destinos:
            return False, "Sin correo de destino."
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            print("[EMAIL] Credenciales de correo no configuradas. Aviso de solicitud omitido.")
            return False, "Credenciales SMTP no configuradas."
        msg = construir_correo(
            asunto=f"Solicitud de anulación de matrícula - {nombre_alumno}",
            destinatarios=destinos,
            titulo="Solicitud de anulación de matrícula",
            parrafos=[
                f"{solicitante} solicita anular la matrícula {anio} de {nombre_alumno} ({colegio}, {curso}).",
                f"Motivo: {motivo}",
                "Ingrese a Admisión Escolar para aprobar o rechazar la solicitud.",
            ],
            boton=("Revisar solicitud", f"{FRONTEND_URL}/matriculas"),
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Aviso de solicitud enviado."
    except Exception as e:
        print(f"Error al enviar aviso de solicitud de anulación: {e}")
        return False, str(e)

def enviar_aviso_resultado_solicitud_acceso(destinos, nombre: str, correo: str, colegio: str, resultado: str, motivo=None) -> tuple[bool, str]:
    """Avisa al Director/a que UATP aprobo o rechazo una solicitud de acceso de su equipo. Nunca lanza. Sin RUN."""
    try:
        destinos = [d for d in (destinos or []) if d]
        if not destinos:
            return False, "Sin correo de destino."
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            print("[EMAIL] Credenciales de correo no configuradas. Aviso de solicitud de acceso omitido.")
            return False, "Credenciales SMTP no configuradas."
        aprobada = resultado == "aprobada"
        if aprobada:
            parrafos = [f"Su solicitud de acceso para {nombre} ({correo}) en {colegio} fue aprobada.",
                        "La persona ya puede ingresar al sistema con su cuenta institucional."]
        else:
            parrafos = [f"Su solicitud de acceso para {nombre} ({correo}) en {colegio} fue rechazada.",
                        f"Motivo: {motivo}",
                        "Puede corregir los datos y enviar una nueva solicitud."]
        msg = construir_correo(
            asunto=f"Solicitud de acceso {'aprobada' if aprobada else 'rechazada'} - {nombre}",
            destinatarios=destinos,
            titulo=f"Solicitud de acceso {'aprobada' if aprobada else 'rechazada'}",
            parrafos=parrafos,
            boton=("Ver mis solicitudes", f"{FRONTEND_URL}/solicitar-acceso"),
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Aviso de solicitud de acceso enviado."
    except Exception as e:
        print(f"Error al enviar aviso de solicitud de acceso: {e}")
        return False, str(e)
# --- Alerta al colegio de origen (steering 26): sin RUN, domicilio ni salud ---
def enviar_aviso_alerta_otro_colegio(destinos, nombre_alumno: str, colegio_destino: str, curso: str, anio) -> tuple[bool, str]:
    """Avisa al Director/a del colegio de origen que otro establecimiento matriculó a su alumno. Nunca lanza."""
    try:
        destinos = [d for d in (destinos or []) if d]
        if not destinos:
            return False, "Sin correo de destino."
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            print("[EMAIL] Credenciales de correo no configuradas. Aviso de otro colegio omitido.")
            return False, "Credenciales SMTP no configuradas."
        msg = construir_correo(
            asunto=f"Matrícula en otro establecimiento - {nombre_alumno}",
            destinatarios=destinos,
            titulo="Matrícula en otro establecimiento",
            parrafos=[
                f"{nombre_alumno} fue matriculado/a para el año {anio} en {colegio_destino} ({curso}), "
                "teniendo matrícula vigente en su establecimiento.",
                "El sistema no anula ninguna matrícula por este aviso. Revise el caso en Admisión Escolar y, si corresponde, "
                "coordine con el otro establecimiento.",
            ],
            boton=("Ir a Admisión Escolar", f"{FRONTEND_URL}/matriculas"),
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Aviso enviado."
    except Exception as e:
        print(f"Error al enviar aviso de otro colegio: {e}")
        return False, str(e)

# --- Correo por estado de la matricula (steering 26) ---
def enviar_correo_matricula_firmada(correo_destino: str, nombre_alumno: str, colegio: str, curso: str, anio,
                                    pdf_bytes: bytes, codigo: str, id_matricula, registrada: bool = False) -> tuple[bool, str]:
    """Certificado de matricula al apoderado titular con codigo RGM- y enlace al verificador publico.
    Sin RUN, domicilio ni salud en el cuerpo. Sale por correo_limitador. Nunca lanza."""
    try:
        if not correo_destino:
            return False, "Sin correo de destino."
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            print("[EMAIL] Credenciales de correo no configuradas. Correo de matricula omitido.")
            return False, "Credenciales SMTP no configuradas."
        if registrada:
            asunto, titulo = f"Matrícula {anio} registrada - {nombre_alumno}", f"Matrícula {anio} registrada"
            primera = f"La matrícula del estudiante {nombre_alumno} quedó registrada para el año escolar {anio}."
        else:
            asunto, titulo = f"Matrícula {anio} firmada - {nombre_alumno}", f"Matrícula {anio} firmada"
            primera = f"La matrícula del estudiante {nombre_alumno} quedó firmada para el año escolar {anio}."
        parrafos = [
            "Estimado(a) Apoderado(a),",
            primera,
            f"Establecimiento: {colegio}",
            f"Curso: {curso}",
            "Adjuntamos el certificado de matrícula en PDF.",
        ]
        if codigo:
            parrafos.append(f"Código de verificación: {codigo}. Puede comprobar su autenticidad con el código QR del documento "
                            f"o en {FRONTEND_URL}/verificar?c={codigo}")
        msg = construir_correo(
            asunto=asunto,
            destinatarios=correo_destino,
            titulo=titulo,
            parrafos=parrafos,
            boton=("Verificar el documento", f"{FRONTEND_URL}/verificar?c={codigo}") if codigo else None,
            adjuntos=[(pdf_bytes, f"Certificado_Matricula_{id_matricula}.pdf")] if pdf_bytes else None,
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Correo de matrícula enviado."
    except Exception as e:
        print(f"Error al enviar el correo de matrícula: {e}")
        return False, str(e)
def enviar_invitacion_firma(destinos, nombre_alumno: str, rut_alumno: str, colegio: str, curso: str, anio,
                            url_firma: str) -> tuple[bool, str]:
    """Invita al apoderado a firmar en SIMPLE con Clave Unica. Incluye el RUT del alumno porque SIMPLE no lo
    precarga y el apoderado debe escribirlo; no incluye domicilio ni salud. Nunca lanza."""
    try:
        destinos = [d for d in (destinos or []) if d]
        if not destinos:
            return False, "Sin correo de destino."
        if not EMAIL_REMITENTE or not PASSWORD_APP:
            print("[EMAIL] Credenciales de correo no configuradas. Invitacion a firmar omitida.")
            return False, "Credenciales SMTP no configuradas."
        msg = construir_correo(
            asunto=f"Firme la matrícula {anio} de {nombre_alumno}",
            destinatarios=destinos,
            titulo=f"Firme la matrícula {anio}",
            parrafos=[
                "Estimado(a) Apoderado(a),",
                f"El establecimiento {colegio} registró la matrícula {anio} de {nombre_alumno} ({curso}) y necesita su firma.",
                "Para firmar ingrese con su Clave Única en el trámite de matrícula (botón más abajo). El trámite no carga los datos "
                f"del estudiante: escriba el RUT del alumno {rut_alumno} y el año escolar {anio}.",
                "Con su firma electrónica simple usted declara: la opción de religión, la aceptación del Reglamento Interno del "
                "establecimiento, la autorización de entrevistas y la autorización de uso de imagen.",
                "Le recomendamos firmar a la brevedad. Si no tiene Clave Única o tiene dudas, comuníquese con el establecimiento "
                "para firmar en papel.",
            ],
            boton=("Firmar con Clave Única", url_firma),
        )
        correo_limitador.enviar(msg, urgente=False)
        return True, "Invitación a firmar enviada."
    except Exception as e:
        print(f"Error al enviar la invitación a firmar: {e}")
        return False, str(e)

# --- Informes semanales (vista ejecutiva): solo conteos y nombres de colegio, sin RUN ni nombres de personas ---
_XLSX = "vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _pct(v) -> str:
    return eh.pct(v)


def _fecha_corte(corte=None) -> str:
    return (corte or date.today()).strftime("%d-%m-%Y")


def _frase_variacion(variacion):
    """'+N matriculados desde la semana anterior' o None si no hay historial."""
    d = (variacion or {}).get("delta_matriculados")
    if d is None:
        return None
    return f"{d:+,}".replace(",", ".") + (" matriculado" if abs(d) == 1 else " matriculados") + " desde la semana anterior."


def _tarjetas_cifras(proyectados, matriculados, por_confirmar, pendientes_firma) -> eh.Bloque:
    return eh.tarjetas([("Proyectados", eh.num(proyectados)), ("Matriculados", eh.num(matriculados)),
                        ("Por confirmar", eh.num(por_confirmar)), ("Pendientes de firma", eh.num(pendientes_firma))])


def _parrafos_totales(tot) -> list:
    """Lineas de texto de los totales (colegios con proceso SAE, cada grupo sin proceso SAE y total SLEP) del informe UATP."""
    if not tot:
        return []
    import reglas_vista_ejecutiva as rve
    salida = []
    for rotulo, g in rve.bloques_totales(tot):
        salida.append(f"{rotulo} ({g['colegios_total']} establecimientos): {g['matriculados']} matriculados de {g['proyectados']} "
                      f"proyectados ({_pct(g['pct_avance'])}); por confirmar: {g['por_confirmar']}.")
    salida.append((rve.NOTA_TOTAL + " " + rve.nota_panel(tot)).strip())
    return salida


def _tabla_totales(tot) -> list:
    """Tabla de totales (colegios SAE, cada grupo sin proceso SAE con establecimientos y total SLEP) del informe UATP.
    En el texto plano van las mismas cifras como lineas (`_parrafos_totales`)."""
    if not tot:
        return []
    import reglas_vista_ejecutiva as rve
    filas = [[rotulo, eh.num(g["colegios_total"]), eh.num(g["matriculados"]), eh.num(g["proyectados"]), _pct(g["pct_avance"]),
              eh.num(g["por_confirmar"])] for rotulo, g in rve.bloques_totales(tot)]
    nota = (rve.NOTA_TOTAL + " " + rve.nota_panel(tot)).strip()
    t = eh.tabla(["Grupo", "Estab.", "Matric.", "Proyect.", "Avance", "Por confirmar"], filas,
                 ["left", "right", "right", "right", "right", "right"])
    lineas = _parrafos_totales(tot)
    return [eh.subtitulo("Totales del SLEP"), eh.Bloque(t.html, "\n".join(lineas[:-1])),
            eh.parrafo(nota, tamano=12, color="#4b5563")]

def _tabla_colegios(filas, con_motivo: bool) -> eh.Bloque:
    if not filas:
        return eh.parrafo("Sin establecimientos en esta lista.")
    cabecera = ["Semáforo", "RBD", "Establecimiento", "Motivo" if con_motivo else "Avance"]
    cuerpo = [[eh.semaforo(f.get("semaforo")), f.get("rbd") or "", f.get("nombre") or "",
               f.get("motivo") if con_motivo else f"{_pct(f.get('pct_avance'))} ({eh.num(f.get('matriculados'))} de {eh.num(f.get('proyectados'))})"]
              for f in filas]
    return eh.tabla(cabecera, cuerpo, ["left", "left", "left", "left"])


def armar_informe_uatp(destinatario, resumen: dict, excel_bytes: bytes, anio, enlace: str, corte=None):
    """Mensaje del informe semanal a UATP/TI (con el Excel del monitoreo adjunto)."""
    var = resumen.get("variacion")
    bloques = [eh.cifra_principal(f"Avance del proceso de matrícula {anio} (colegios con proceso SAE)",
                                  _pct(resumen.get("pct_avance")), (var or {}).get("delta_pp"),
                                  f"Fecha de corte: {_fecha_corte(corte)}")]
    frase = _frase_variacion(var)
    if frase:
        bloques.append(eh.parrafo(frase, negrita=True))
    bloques.append(_tarjetas_cifras(resumen.get("proyectados", 0), resumen.get("matriculados", 0), resumen.get("por_confirmar", 0),
                                    resumen.get("pendientes_firma", 0)))
    bloques += _tabla_totales(resumen.get("totales"))
    bloques += [eh.subtitulo("Los 5 establecimientos con más avance"), _tabla_colegios(resumen.get("top_avance") or [], False),
                eh.subtitulo("Los 5 establecimientos que requieren atención"), _tabla_colegios(resumen.get("top_atencion") or [], True)]
    rojo, sin_est, sin_ini = (resumen.get(k) or [] for k in ("colegios_rojo", "sin_estructura_confirmada", "sin_iniciar"))
    bloques.append(eh.parrafo(
        f"Establecimientos con proceso activo: {resumen.get('colegios_activos', 0)} de {resumen.get('colegios_total', 0)}. "
        f"En rojo: {len(rojo)}. Sin estructura de cursos confirmada: {len(sin_est)}. Sin iniciar el proceso: {len(sin_ini)}. "
        f"Nuevos SAE sin matricular: {eh.num(resumen.get('nuevos_sae_sin_matricular', 0))}.", tamano=14))
    if excel_bytes:
        bloques.append(eh.parrafo(
            f"Se adjunta Proceso_anual_{anio}.xlsx: una fila por establecimiento con proyectados, matriculados, por confirmar, "
            "pendientes de firma, estado del proceso y semáforo, más los totales por grupo. No contiene datos de estudiantes.",
            tamano=13, color="#4b5563"))
    return construir_correo(
        asunto=f"Informe semanal del proceso de matrícula {anio}",
        destinatarios=destinatario,
        titulo=f"Informe semanal del proceso de matrícula {anio}",
        parrafos=[],
        bloques=bloques,
        boton=("Abrir la vista ejecutiva", enlace),
        adjuntos=[(excel_bytes, f"Proceso_anual_{anio}.xlsx", _XLSX)] if excel_bytes else None,
    )


def _enlaces_por_defecto() -> dict:
    return {"cursos": f"{FRONTEND_URL}/proceso-anual?paso=cursos", "revision": f"{FRONTEND_URL}/proceso-anual?paso=revision",
            "matriculas": f"{FRONTEND_URL}/matriculas", "oferta": f"{FRONTEND_URL}/oferta"}


def armar_informe_director(destinatario, datos: dict, anio, enlace: str, enlaces: dict = None, corte=None):
    """Mensaje del informe semanal al Director/a de un colegio (solo conteos del propio colegio)."""
    enlaces = {**_enlaces_por_defecto(), **(enlaces or {})}
    var = datos.get("variacion")
    proyectados, matriculados = int(datos.get("proyectados") or 0), int(datos.get("matriculados") or 0)
    por_confirmar, pendientes = int(datos.get("por_confirmar") or 0), int(datos.get("pendientes_firma") or 0)
    bloques = [eh.cifra_principal(f"Avance de matrícula {anio}", _pct(datos.get("pct_avance")), (var or {}).get("delta_pp"),
                                 f"{datos.get('nombre')} · RBD {datos.get('rbd')} · Fecha de corte: {_fecha_corte(corte)}")]
    bloques.append(eh.parrafo(
        f"Lleva {eh.num(matriculados)} de {eh.num(proyectados)} matriculados proyectados ({_pct(datos.get('pct_avance'))})."
        if proyectados else "Aún no hay una proyección de matrícula para su establecimiento.", negrita=True))
    frase = _frase_variacion(var)
    if frase:
        bloques.append(eh.parrafo(frase))
    bloques.append(_tarjetas_cifras(proyectados, matriculados, por_confirmar, pendientes))
    bloques += [eh.subtitulo("Qué revisar esta semana"), eh.lista_verificacion(ri.checklist_director(datos, enlaces))]
    if por_confirmar or pendientes:
        bloques.append(eh.parrafo(
            "En Admisión Escolar, el filtro «Faltan por renovar» muestra a quienes aún no confirman y «Pendientes de firma» a quienes "
            "falta firmar. El menú Exportar > «Descargar pendientes (Excel)» entrega la lista con el teléfono de contacto para avisarles.",
            tamano=14))
    if datos.get("accion_sugerida"):
        bloques.append(eh.parrafo(f"Siguiente paso sugerido: {datos['accion_sugerida']}", tamano=14))
    limite = (_config.INFORME_FECHA_LIMITE_RENOVACION or "").strip()
    cierre = (f"Plazo de renovación: hasta el {limite}. " if limite else "") + f"Si necesita ayuda, escriba a {eh.CONTACTO}."
    bloques.append(eh.parrafo(cierre, tamano=14, negrita=bool(limite)))
    return construir_correo(
        asunto=f"Avance semanal de matrícula {anio} - {datos.get('nombre')}",
        destinatarios=destinatario,
        titulo=f"Avance semanal de matrícula {anio}",
        parrafos=[],
        bloques=bloques,
        boton=("Ver el proceso de matrícula", enlace),
    )


def _enviar_uno_a_uno(destinatarios, armar) -> int:
    """Un correo por destinatario, siempre por correo_limitador. Devuelve cuantos salieron."""
    enviados = 0
    for d in destinatarios:
        try:
            correo_limitador.enviar(armar(d), urgente=False)
            enviados += 1
        except Exception as e:
            print(f"Error al enviar informe semanal: {e}")
    return enviados


def enviar_informe_uatp(destinatarios: list, resumen: dict, excel_bytes: bytes, anio, enlace: str) -> int:
    if not EMAIL_REMITENTE or not PASSWORD_APP:
        print("[EMAIL] Credenciales de correo no configuradas. Informe UATP omitido.")
        return 0
    return _enviar_uno_a_uno(destinatarios, lambda d: armar_informe_uatp(d, resumen, excel_bytes, anio, enlace))


def enviar_informe_director(destinatarios: list, datos: dict, anio, enlace: str, enlaces: dict = None) -> int:
    if not EMAIL_REMITENTE or not PASSWORD_APP:
        print("[EMAIL] Credenciales de correo no configuradas. Informe al Director/a omitido.")
        return 0
    return _enviar_uno_a_uno(destinatarios, lambda d: armar_informe_director(d, datos, anio, enlace, enlaces))
