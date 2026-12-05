# services/documento_service.py
import hashlib
import hmac
from fastapi import HTTPException
from database import get_db_connection

# Importamos los servicios externos necesarios
from services.pdf_service import generar_certificado_pdf
from services import certificado_regular_service
from services import verificacion_publica_service
import reglas_documental

def obtener_datos_bd(id_matricula: int):
    """
    Extrae y formatea todos los datos cruzados de la base de datos
    necesarios para rellenar un certificado o documento.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT m.numero_correlativo, m.anio_escolar, m.nivel_ensenanza, m.curso, m.fecha_matricula,
                   e.run_ipe, e.nombres, e.apellido_paterno, e.apellido_materno, e.sexo,
                   m.estado, m.fecha_retiro, m.motivo_cambio_curso, est.nombre, est.rbd,
                   a.rut_pasaporte, a.nombres, a.apellido_paterno, a.apellido_materno, e.domicilio,
                   e.fecha_nacimiento, a.telefono, a.correo_electronico, m.id_establecimiento
            FROM matricula m 
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante 
            INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
            LEFT JOIN apoderado a ON e.id_apoderado_principal = a.id_apoderado
            WHERE m.id_matricula = %s
        """, (id_matricula,))
        datos = cur.fetchone()
        
        if not datos: return None
        
        # Procesar datos del apoderado y domicilio
        rut_apod = datos[15] if datos[15] else "Sin registro"
        nom_apod = f"{datos[16] or ''} {datos[17] or ''} {datos[18] or ''}".strip()
        if not nom_apod: nom_apod = "Sin registro"
        
        domicilio = datos[19] if datos[19] else "los registros del establecimiento"

        return {
            "folio": datos[0],
            "anio": datos[1],
            "nivel": datos[2],
            "curso": datos[3],
            "fecha_matricula": datos[4],
            "rut": str(datos[5]).strip(),
            "nombre_completo": f"{datos[6]} {datos[7]} {datos[8]}".strip(),
            "sexo": datos[9],
            "estado": datos[10],
            "fecha_retiro": datos[11],
            "motivo_cambio": datos[12],
            "nombre_colegio": datos[13],
            "rbd_colegio": datos[14],
            "rut_apoderado": rut_apod,
            "nombre_apoderado": nom_apod,
            "domicilio": domicilio,
            "fecha_nacimiento": str(datos[20]) if datos[20] else "No registrada",
            "telefono_apoderado": str(datos[21]) if datos[21] else "Sin registro",
            "correo_apoderado": str(datos[22]) if datos[22] else "Sin registro",
            "id_establecimiento": datos[23],
            "id_matricula": id_matricula,
        }
    finally:
        cur.close()
        conn.close()

def emitir_documento_service(id_matricula: int, tipo_documento: str, destinatarios: list, background_tasks=None,
                             usuario: dict = None):
    """Emite el documento y lo envia por correo a los destinatarios (titular u otros). Con el envio automatico activo
    (configuracion del colegio o bandera de entorno) el certificado de matricula tambien va al titular registrado,
    aunque no se indiquen destinatarios. Errores de dato: 404/409/422."""
    datos_alumno = obtener_datos_bd(id_matricula)
    if not datos_alumno:
        raise HTTPException(status_code=404, detail="Matrícula no encontrada")

    # Regla de emision del certificado de alumno regular (409 si el colegio bloquea antes del inicio de clases)
    regla_estado = certificado_regular_service.aplicar_regla(datos_alumno, tipo_documento)
    automatico = bool(regla_estado and regla_estado["envio_automatico"])
    titular = datos_alumno.get("correo_apoderado")
    destinos = certificado_regular_service.normalizar_destinatarios(destinatarios, titular, automatico)
    if not destinos:
        raise HTTPException(status_code=422, detail="No se proporcionaron correos de destino.")
    # Con envio automatico no se repite el envio ya hecho hoy al mismo correo (doble clic, reintento)
    if automatico:
        destinos = [d for d in destinos if not certificado_regular_service.ya_enviado_hoy(id_matricula, tipo_documento, d)]
        if not destinos:
            return {"status": "success", "message": "El certificado ya fue enviado hoy a esos destinatarios.", "destinatarios": []}

    # Codigo RGM-... registrado en documento_verificacion (o el historico VLP- si la migracion no esta aplicada)
    codigo = verificacion_publica_service.registrar_certificado(tipo_documento, id_matricula, datos_alumno)
    pdf_buffer, titulo_pdf = generar_certificado_pdf(datos_alumno, tipo_documento, codigo)
    pdf_bytes = pdf_buffer.getvalue() if hasattr(pdf_buffer, 'getvalue') else pdf_buffer.read()
    tarea = (certificado_regular_service.enviar_y_registrar, datos_alumno, tipo_documento, destinos, pdf_bytes,
             titulo_pdf, codigo, usuario, automatico)
    if background_tasks:
        background_tasks.add_task(*tarea)
        return {"status": "success", "message": f"Documento encolado para envío a {len(destinos)} destinatario(s).",
                "destinatarios": destinos}
    try:
        tarea[0](*tarea[1:])
        return {"status": "success", "message": f"Documento enviado a {len(destinos)} destinatario(s).",
                "destinatarios": destinos}
    except Exception as e:
        print(f"Error emitiendo documento: {e}")
        raise HTTPException(status_code=500, detail=str(e))

NO_VERIFICABLE = "No se pudo verificar el documento. Revise el RUT y el código."


def verificar_certificado_service(rut: str, codigo: str):
    """Valida un certificado con RUT + codigo y devuelve el PDF. Todo fallo (formato, inexistente, RUT que no calza,
    huella alterada) responde el MISMO 404: no se revela cual fue ni se usa 401 (cerraria la sesion del frontend)."""
    uniforme = HTTPException(status_code=404, detail=NO_VERIFICABLE)
    legado = reglas_documental.parsear_codigo_legado(codigo)
    if legado:
        id_matricula, hash_ingresado = legado
        tipo = 'MATRICULA'
    else:
        normal = reglas_documental.normalizar_codigo(codigo)
        ref = verificacion_publica_service.buscar_referencia(normal) if normal else None
        if not ref or ref[0] != 'matricula' or not ref[1]:
            raise uniforme
        id_matricula, tipo, hash_ingresado = ref[1], ref[2], None
    datos_alumno = obtener_datos_bd(id_matricula)
    if not datos_alumno:
        raise uniforme
    if not legado:
        # El texto del certificado de matricula depende de la fecha de emision (alumno regular o matricula anticipada)
        try:
            certificado_regular_service.aplicar_regla(datos_alumno, tipo,
                                                      verificacion_publica_service.fecha_emision(normal))
        except Exception:
            pass
    if str(datos_alumno['rut']).strip().lower() != str(rut or '').strip().lower():
        raise uniforme
    if legado:
        hash_base = f"{datos_alumno['rut']}-{id_matricula}-SLEP{datos_alumno['anio']}"
        hash_real = hashlib.sha256(hash_base.encode('utf-8')).hexdigest()[:6].upper()
        if not hmac.compare_digest(hash_real, hash_ingresado):
            raise uniforme
        codigo_pdf = f"VLP-{id_matricula}-{hash_real}"
    else:
        codigo_pdf = reglas_documental.normalizar_codigo(codigo)
    pdf_buffer, _ = generar_certificado_pdf(datos=datos_alumno, tipo_documento=tipo, codigo_verificacion=codigo_pdf)
    return pdf_buffer, datos_alumno['rut']


def descargar_comprobante_ingreso_service(rut: str, usuario_actual: dict):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT m.id_matricula 
            FROM matricula m
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante
            WHERE e.run_ipe = %s
            ORDER BY m.id_matricula DESC
            LIMIT 1
        """, (rut,))
        fila = cur.fetchone()
        
        if not fila:
            raise HTTPException(status_code=404, detail="No se encontraron matrículas para este estudiante.")
            
        id_matricula_reciente = fila[0]
    finally:
        cur.close()
        conn.close()

    # Un usuario de colegio solo descarga comprobantes de matrículas de su establecimiento.
    from services.matricula_service import verificar_acceso_matricula_db
    verificar_acceso_matricula_db(id_matricula_reciente, usuario_actual)

    datos_alumno = obtener_datos_bd(id_matricula_reciente)
    if not datos_alumno: 
        raise HTTPException(status_code=404, detail="Error al extraer los datos de la matrícula.")

    datos_alumno['usuario_ejecutor'] = usuario_actual.get('nombre', 'Administrador del Sistema')

    codigo = verificacion_publica_service.registrar_certificado('COMPROBANTE_INGRESO', id_matricula_reciente, datos_alumno)
    pdf_buffer, _ = generar_certificado_pdf(datos_alumno, 'COMPROBANTE_INGRESO', codigo)

    return pdf_buffer, rut