# routers/matriculas.py
from fastapi import APIRouter, Depends, UploadFile, File, Form, Query, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse, Response
import reglas_firma_manual
from services import firma_manual_service
from typing import Optional, List
from pydantic import BaseModel
from schemas import MatriculaCreate, MatriculaUpdate, CuestionarioRetiro
from security import obtener_usuario_actual, verificar_escritura, validar_acceso_colegio
import roles
from config import CORREO_CONFIRMACION_MATRICULA, CORREO_ESTADO_AUTOMATICO, CORREO_INVITACION_FIRMA
import reglas_correo_estado
from services import correo_estado_service
from alcance_cursos import exigir_curso_en_alcance
from services import matricula_service
from services.matricula_service import exportar_matriculas_excel_service
from services.storage_service import validar_tamano_archivo
from services import libro_matricula_service
from services import alerta_otro_colegio_service
from services import pendientes_matricula_service
from services.auditoria_exportacion_service import registrar_exportacion
from datetime import datetime

router = APIRouter(prefix="/matriculas", tags=["Matrículas"])

class CambioCursoRequest(BaseModel):
    cod_tipo_ensenanza: int
    nuevo_curso: str
    motivo_cambio_curso: Optional[str] = None 
    correo_destino: Optional[str] = None
    # Correccion de error de registro: permite pasar a un curso de OTRO nivel (hacia arriba o abajo), con motivo obligatorio.
    corregir_nivel: bool = False

def _exigir_sin_alcance_por_curso(usuario_actual: dict, que: str) -> None:
    """403 para usuarios con alcance por curso: esas salidas abarcan el colegio completo."""
    if usuario_actual.get("alcance_cursos") is not None:
        raise HTTPException(
            status_code=403,
            detail=f"{que} abarca todo el establecimiento y no está disponible para perfiles acotados a cursos.",
        )


@router.get("")
def obtener_matriculas(
    establecimiento_id: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=5000),
    anio: Optional[int] = Query(None),
    busqueda: Optional[str] = Query(None),
    curso: Optional[str] = Query(None),
    codigo: Optional[int] = Query(None),
    estado: Optional[str] = Query(None),
    usuario_actual: dict = Depends(obtener_usuario_actual)
):
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)
        
    return matricula_service.obtener_todas_matriculas_db(
        establecimiento_id=establecimiento_id,
        page=page,
        page_size=page_size,
        anio=anio,
        busqueda=busqueda,
        curso=curso,
        codigo=codigo,
        estado=estado,
        alcance=usuario_actual.get("alcance_cursos"),
    )

@router.get("/anios-permitidos")
def anios_permitidos(usuario_actual: dict = Depends(obtener_usuario_actual)):
    """Años escolares en que hoy se puede crear una matrícula (actual y, si el período está abierto, el siguiente)."""
    return matricula_service.info_anios_matricula()

@router.get("/anios-disponibles")
def anios_disponibles(establecimiento_id: Optional[int] = None, usuario_actual: dict = Depends(obtener_usuario_actual)):
    if not roles.es_slep(usuario_actual.get("rol")):
        establecimiento_id = usuario_actual.get("id_establecimiento")
    return matricula_service.obtener_anios_disponibles_db(establecimiento_id)

@router.post("")
def crear_matricula(matricula: MatriculaCreate, background_tasks: BackgroundTasks, usuario_actual: dict = Depends(verificar_escritura)):
    id_est_usuario = usuario_actual.get("id_establecimiento")
    if not roles.es_slep(usuario_actual.get("rol")):
        if id_est_usuario and matricula.id_establecimiento != id_est_usuario:
            raise HTTPException(
                status_code=403, 
                detail="No tiene permisos para crear matrículas en otro establecimiento."
            )
        matricula.id_establecimiento = id_est_usuario

    # Alcance por curso: un profesor jefe / encargado acotado solo matricula en sus cursos.
    exigir_curso_en_alcance(usuario_actual, matricula.anio_escolar, matricula.curso)

    # El ejecutor SIEMPRE se toma de la sesión (JWT), nunca del cliente: la auditoría
    # confía en este valor y un cliente podría falsear quién hizo el cambio.
    if usuario_actual.get("id_usuario"):
        matricula.id_usuario_ejecutor = usuario_actual.get("id_usuario")
    resultado = matricula_service.crear_nueva_matricula_db(matricula, usuario_actual)
    # Correo de confirmación al apoderado titular: en segundo plano; un fallo no afecta la respuesta.
    if CORREO_CONFIRMACION_MATRICULA and isinstance(resultado, dict) and resultado.get("id_matricula"):
        if CORREO_ESTADO_AUTOMATICO and matricula.metodo_firma == "Manual" and (getattr(matricula, "estado", None) or "Activa") == "Activa":
            # Matricula en papel ya Activa: el correo lleva el certificado con codigo RGM- y QR (una sola vez).
            background_tasks.add_task(correo_estado_service.enviar_registrada_bg, resultado["id_matricula"])
        else:
            background_tasks.add_task(matricula_service.enviar_confirmacion_matricula_bg, resultado["id_matricula"])
    # Invitacion a firmar en SIMPLE (steering 26): solo si quedo programada (interruptor, SMTP y correo del apoderado).
    inv = resultado.get("invitacion_firma") if isinstance(resultado, dict) else None
    if inv and inv.get("estado") == "programada":
        background_tasks.add_task(correo_estado_service.enviar_invitacion_bg, resultado["id_matricula"], inv["destinos"])
    # Aviso al colegio de origen si el alumno tenía matrícula vigente en otro establecimiento (steering 26).
    if isinstance(resultado, dict) and resultado.get("alertas_origen"):
        background_tasks.add_task(alerta_otro_colegio_service.notificar_origen, resultado["alertas_origen"])
    return resultado

@router.put("/{id_matricula}")
def actualizar_matricula(
    id_matricula: int, 
    matricula: MatriculaUpdate, 
    background_tasks: BackgroundTasks,
    usuario_actual: dict = Depends(verificar_escritura)
):
    # El ejecutor se toma de la sesión (JWT), no del cuerpo enviado por el cliente.
    if usuario_actual.get("id_usuario"):
        matricula.id_usuario_ejecutor = usuario_actual.get("id_usuario")
    return matricula_service.actualizar_estado_matricula_db(id_matricula, matricula, usuario_actual, background_tasks=background_tasks)

class ConfirmarRenovacionRequest(BaseModel):
    repitente: bool = False
    letra: Optional[str] = None
    cambio_letra: bool = False
    letra_nueva: Optional[str] = None
    cod_tipo_ensenanza: Optional[int] = None
    cod_grado: Optional[int] = None


class RetiroSinEncuestaRequest(BaseModel):
    motivo: str
@router.post("/{id_matricula}/formalizar-retiro")
def formalizar_retiro(id_matricula: int, datos: RetiroSinEncuestaRequest, usuario_actual: dict = Depends(verificar_escritura)):
    """Formaliza un retiro «Pendiente de retiro» sin la encuesta del apoderado (no respondió). Director/a, TI y Admisión SLEP; motivo obligatorio."""
    return matricula_service.formalizar_retiro_sin_encuesta_db(id_matricula, usuario_actual, datos.motivo)
class NoRenuevaRequest(BaseModel):
    motivo: str


@router.post("/{id_matricula}/no-renueva")
def no_renueva_general(id_matricula: int, datos: NoRenuevaRequest, usuario_actual: dict = Depends(obtener_usuario_actual)):
    """«No renueva» general (steering 23): pre-matricula Por renovar / Pendiente firma, con motivo de 10 a 500 caracteres.
    Solo Director/a (su colegio), TI y Admision SLEP; Matriculador y Docente_Jefe reciben 403."""
    from services import no_renueva_service
    return no_renueva_service.marcar_no_renueva_general(id_matricula, usuario_actual, datos.motivo)


@router.get("/{id_matricula}/opciones-cambio-letra")
def opciones_cambio_letra(id_matricula: int, usuario_actual: dict = Depends(verificar_escritura)):
    """Otras letras del mismo tipo de enseñanza y grado de la pre-matrícula (para «Cambiar letra» en Confirmar renovación)."""
    return matricula_service.opciones_cambio_letra_db(id_matricula, usuario_actual)


@router.get("/{id_matricula}/opciones-repitente")
def opciones_repitente(id_matricula: int, usuario_actual: dict = Depends(verificar_escritura)):
    """Cursos del mismo grado que el alumno cursó el año anterior (para «Alumno/a repitente» en Confirmar renovación)."""
    return matricula_service.opciones_repitente_db(id_matricula, usuario_actual)


class MarcarRepitenteRequest(BaseModel):
    letra: Optional[str] = None
@router.get("/{id_matricula}/opciones-marcar-repitente")
def opciones_marcar_repitente(id_matricula: int, usuario_actual: dict = Depends(verificar_escritura)):
    """Cursos del grado que el alumno cursó el año anterior, para «Marcar repitente» sobre una matrícula ya renovada."""
    return matricula_service.opciones_repitente_matricula_db(id_matricula, usuario_actual)
@router.post("/{id_matricula}/marcar-repitente")
def marcar_repitente(id_matricula: int, datos: Optional[MarcarRepitenteRequest] = None,
                     usuario_actual: dict = Depends(verificar_escritura)):
    """Deja como repitente una matrícula vigente (Pendiente firma o Firmada): mismo grado del año anterior, conserva la firma.
    Lo pueden hacer los perfiles con escritura (Matriculador incluido); respeta alcance por curso y vacantes."""
    return matricula_service.marcar_repitente_matricula_db(id_matricula, usuario_actual, (datos.letra if datos else None))
@router.put("/{id_matricula}/confirmar-renovacion")
def confirmar_renovacion(id_matricula: int, background_tasks: BackgroundTasks, datos: Optional[ConfirmarRenovacionRequest] = None,
                         usuario_actual: dict = Depends(verificar_escritura)):
    """Confirma la renovación de una matrícula pre-creada (estado_renovacion
    'Por renovar' -> 'Pendiente firma'). Los datos de estudiante/apoderado/ficha
    deben guardarse antes con PUT /estudiante/{rut}. No crea matrícula nueva.
    Con `repitente=true` el alumno repite: pasa al mismo grado de origen (letra opcional) en la misma transacción.
    Con `cambio_letra=true` y `letra_nueva` pasa a otra letra del mismo tipo y grado (excluyente con repitente: 422)."""
    repitente = {"letra": datos.letra} if (datos and datos.repitente) else None
    cambio_letra = ({"letra": datos.letra_nueva, "cod_tipo_ensenanza": datos.cod_tipo_ensenanza, "cod_grado": datos.cod_grado}
                    if (datos and datos.cambio_letra) else None)
    resultado = matricula_service.confirmar_renovacion_db(id_matricula, usuario_actual, repitente=repitente, cambio_letra=cambio_letra)
    inv = resultado.get("invitacion_firma") if isinstance(resultado, dict) else None
    if inv and inv.get("estado") == "programada":
        background_tasks.add_task(correo_estado_service.enviar_invitacion_bg, id_matricula, inv["destinos"])
    return resultado


class ReenviarInvitacionRequest(BaseModel):
    correo: Optional[str] = None


@router.post("/{id_matricula}/invitacion-firma")
def reenviar_invitacion_firma(id_matricula: int, req: ReenviarInvitacionRequest, background_tasks: BackgroundTasks,
                              usuario_actual: dict = Depends(verificar_escritura)):
    """Reenvia la invitacion a firmar en SIMPLE al titular y suplente, o solo a `correo`. Errores de dato: 404/403/409/422."""
    matricula_service.verificar_acceso_matricula_db(id_matricula, usuario_actual)
    if req.correo and not reglas_correo_estado.correo_valido(req.correo):
        raise HTTPException(status_code=422, detail="El correo indicado no es válido.")
    estado = matricula_service.estado_para_invitacion_db(id_matricula)
    if not reglas_correo_estado.puede_invitar(*estado):
        raise HTTPException(status_code=409, detail="La matrícula no está pendiente de firma.")
    destinos = correo_estado_service.destinos_para_reenvio(id_matricula, req.correo)
    if not destinos:
        raise HTTPException(status_code=422, detail="El apoderado no tiene un correo registrado. Indique un correo de destino.")
    background_tasks.add_task(correo_estado_service.enviar_invitacion_bg, id_matricula, destinos, True)
    return {"ok": True, "destinos": destinos, "mensaje": "Invitación a firmar en cola de envío."}

@router.put("/{id_matricula}/cuestionario")
def responder_cuestionario(id_matricula: int, payload: CuestionarioRetiro):
    return matricula_service.guardar_respuesta_cuestionario_db(id_matricula, payload)

@router.put("/{id_matricula}/cuestionario-curso")
def responder_cuestionario_curso(id_matricula: int, payload: CuestionarioRetiro):
    return matricula_service.guardar_respuesta_cuestionario_curso_db(id_matricula, payload)

@router.put("/{id_matricula}/curso")
def cambiar_curso(
    id_matricula: int, 
    req: CambioCursoRequest, 
    background_tasks: BackgroundTasks,
    usuario_actual: dict = Depends(verificar_escritura)
):
    return matricula_service.registrar_cambio_curso_db(id_matricula, req, usuario_actual, background_tasks=background_tasks)

@router.get("/{id_matricula}/certificado")
def descargar_certificado(id_matricula: int, tipo: str = "MATRICULA", usuario_actual: dict = Depends(obtener_usuario_actual)):
    pdf_buffer, rut_alumno = matricula_service.generar_pdf_certificado_db(id_matricula, tipo, usuario_actual)
    return StreamingResponse(
        pdf_buffer, 
        media_type="application/pdf", 
        headers={"Content-Disposition": f"inline; filename={tipo}_{rut_alumno}.pdf"}
    )

@router.get("/{id_matricula}/detalle-motivo")
def obtener_detalle_motivo(id_matricula: int, usuario_actual: dict = Depends(obtener_usuario_actual)):
    """
    Retorna el desglose de los motivos de retiro y/o cambio de curso de una matrícula,
    incluyendo respuestas de encuestas confidenciales y observaciones de trazabilidad.
    """
    return matricula_service.obtener_detalle_motivo_matricula_db(id_matricula, usuario_actual)

@router.post("/carga-masiva")
async def carga_masiva_sige(
    archivos: List[UploadFile] = File(...), 
    usuario_actual: dict = Depends(verificar_escritura)
):
    _exigir_sin_alcance_por_curso(usuario_actual, "La carga masiva")
    if not roles.es_ti(usuario_actual.get("rol")):  # solo TI: Admision SLEP no carga historico SIGE
        raise HTTPException(
            status_code=403, 
            detail="Acceso restringido: La carga masiva de SIGE está reservada exclusivamente para administradores o nivel central SLEP."
        )
    
    # Validar que ningún archivo supere el tamaño máximo permitido (5 MB)
    for arch in archivos:
        contenido = await arch.read()
        validar_tamano_archivo(contenido, arch.filename)
        await arch.seek(0)

    # Pasamos el trabajo pesado al servicio enviando el request
    return await matricula_service.procesar_carga_masiva_db(archivos, usuario_actual)

@router.get("/procedencia/{rut_estudiante}")
def obtener_colegio_procedencia(rut_estudiante: str, usuario_actual: dict = Depends(obtener_usuario_actual)):
    return matricula_service.obtener_colegio_procedencia_db(rut_estudiante)

@router.get("/opciones-filtro")
def obtener_opciones_filtro(
    establecimiento_id: Optional[int] = None,
    usuario_actual: dict = Depends(obtener_usuario_actual)
):
    """
    Devuelve los años, cursos y planes de estudio disponibles en la BD
    para poblar los selects del modal de descarga Excel.
    """
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)
    opciones = matricula_service.obtener_opciones_filtro_excel(
        establecimiento_id, alcance=usuario_actual.get("alcance_cursos")
    )
    return matricula_service.agregar_anios_permitidos(opciones)

@router.get("/conteo-cursos")
def obtener_conteo_cursos(
    establecimiento_id: int = Query(...),
    anio: Optional[int] = Query(None),
    usuario_actual: dict = Depends(obtener_usuario_actual)
):
    """
    Devuelve la cantidad de estudiantes activos por curso en un establecimiento y año escolar,
    junto con el RBD institucional.
    """
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)
    return matricula_service.obtener_conteo_alumnos_por_curso_db(
        establecimiento_id, anio, alcance=usuario_actual.get("alcance_cursos")
    )

@router.get("/estudiantes-curso")
def obtener_estudiantes_curso(
    establecimiento_id: int = Query(...),
    anio: int = Query(...),
    curso: str = Query(...),
    usuario_actual: dict = Depends(obtener_usuario_actual)
):
    """
    Devuelve la nómina de estudiantes activos inscritos en un curso específico.
    """
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)
    return matricula_service.obtener_estudiantes_curso_db(
        establecimiento_id, anio, curso, alcance=usuario_actual.get("alcance_cursos")
    )

@router.get("/ficha-en-blanco")
def ficha_en_blanco(anio: Optional[int] = Query(None), establecimiento_id: Optional[int] = None,
                    usuario_actual: dict = Depends(obtener_usuario_actual)):
    """PDF con el formulario de la ficha vacio (lineas para completar a mano), con el colegio del usuario y el ano."""
    from services import ficha_imprimible_service
    buffer, datos = ficha_imprimible_service.generar_ficha_en_blanco(anio, establecimiento_id, usuario_actual)
    return StreamingResponse(buffer, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="Ficha_en_blanco_{datos["anio"]}.pdf"', "Cache-Control": "no-store"})
@router.get("/conteo-estados")
def conteo_estados(
    establecimiento_id: Optional[int] = None,
    anio: int = Query(...),
    curso: Optional[str] = Query(None),
    usuario_actual: dict = Depends(obtener_usuario_actual),
):
    """Cantidad de matrículas por filtro (Matriculados / Faltan por renovar / Pendientes de firma) del colegio y año. Solo números."""
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)
    pendientes_matricula_service.exigir_colegio(establecimiento_id)
    return pendientes_matricula_service.conteos(establecimiento_id, anio, curso, usuario_actual.get("alcance_cursos"))


@router.get("/pendientes-excel")
def descargar_pendientes_excel(
    establecimiento_id: Optional[int] = None,
    anio: int = Query(...),
    curso: Optional[str] = Query(None),
    usuario_actual: dict = Depends(obtener_usuario_actual),
):
    """Excel con Faltan por renovar, Pendientes de firma y Matriculados (con teléfono del apoderado) del colegio y año.
    Lista nominal con datos de contacto: no la descarga el nivel central de solo lectura. Perfiles acotados: solo sus cursos."""
    if not roles.puede_descargar_pendientes(usuario_actual.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no puede descargar el listado de pendientes de matrícula.")
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)
    pendientes_matricula_service.exigir_colegio(establecimiento_id)
    grupos = pendientes_matricula_service.obtener_filas(
        establecimiento_id, anio, curso, usuario_actual.get("alcance_cursos"))
    buffer = pendientes_matricula_service.generar_excel(grupos)
    registrar_exportacion(
        usuario_actual, "pendientes_matricula", "xlsx", establecimiento_id,
        {"anio": anio, "curso": curso}, sum(len(v) for v in grupos.values()),
    )
    nombre = f"Pendientes_matricula_{anio}_Est{establecimiento_id}.xlsx"
    return StreamingResponse(
        buffer, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"', "Cache-Control": "no-store"})

@router.get("/libro")
def exportar_libro_matricula(
    formato: str = Query("pdf", pattern="^(pdf|xlsx)$"),
    establecimiento_id: Optional[int] = None,
    anio: Optional[int] = Query(None),
    curso: Optional[str] = Query(None),
    nivel: Optional[str] = Query(None),
    modalidad: Optional[int] = Query(None, description="cod_tipo_ensenanza (plan/modalidad)"),
    incluir_pendientes: bool = Query(False, description="Incluir pre-matrículas 'Por renovar'/'Pendiente firma'"),
    orden: str = Query("correlativo", pattern="^(correlativo|alfabetico)$", description="correlativo (oficial) o alfabetico por curso"),
    usuario_actual: dict = Depends(obtener_usuario_actual),
):
    """
    Libro / Registro General de Matrícula (contenido mínimo Res. Exenta 0030/2021, punto 5.2),
    en PDF o Excel. Se genera en el backend aplicando los permisos del usuario autenticado:
    un usuario de colegio queda forzado a su establecimiento; el nivel central puede elegir
    uno o exportar toda la red. Cada exportación queda registrada en auditoría.
    """
    _exigir_sin_alcance_por_curso(usuario_actual, "El Libro de Matrícula")
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)

    filas = libro_matricula_service.obtener_filas_libro(
        id_establecimiento=establecimiento_id, anio=anio, curso=curso,
        nivel=nivel, modalidad=modalidad, incluir_pendientes=incluir_pendientes, orden=orden,
    )
    meta = {
        "establecimiento_texto": libro_matricula_service.texto_establecimiento(establecimiento_id),
        "anio": anio, "curso": curso, "nivel": nivel, "modalidad": modalidad,
        "incluir_pendientes": incluir_pendientes, "orden": orden,
        "emitido": datetime.now().strftime("%d-%m-%Y %H:%M"),
        "usuario": usuario_actual.get("nombre") or usuario_actual.get("sub") or "",
    }

    if formato == "pdf":
        buffer = libro_matricula_service.generar_pdf_libro(filas, meta)
        media_type, extension = "application/pdf", "pdf"
    else:
        buffer = libro_matricula_service.generar_excel_libro(filas, meta)
        media_type, extension = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"

    registrar_exportacion(
        usuario_actual, "libro_matricula", extension, establecimiento_id,
        {"anio": anio, "curso": curso, "nivel": nivel, "modalidad": modalidad,
         "incluir_pendientes": incluir_pendientes},
        len(filas),
    )

    partes = ["Libro_Matricula"]
    partes.append(f"Est{establecimiento_id}" if establecimiento_id else "RedSLEP")
    if anio:
        partes.append(str(anio))
    nombre = "_".join(partes) + f".{extension}"
    return StreamingResponse(buffer, media_type=media_type,
                             headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@router.get("/exportar-excel")
async def exportar_matriculas_excel(
    establecimiento_id: Optional[int] = None,
    anio: str = Query(None),
    codigo_plan: str = Query(None),
    curso: str = Query(None),
    usuario_actual: dict = Depends(obtener_usuario_actual)
):
    """
    Endpoint para descargar el registro general de matrículas en formato .xlsx.
    Los administradores SLEP pueden descargar sin filtrar por colegio.
    """
    _exigir_sin_alcance_por_curso(usuario_actual, "La exportación a Excel")
    establecimiento_id = validar_acceso_colegio(establecimiento_id, usuario_actual)

    # Delegamos toda la lógica al servicio
    contador: list = []
    buffer = exportar_matriculas_excel_service(
        id_establecimiento=establecimiento_id,
        anio=anio,
        codigo_plan=codigo_plan,
        curso=curso,
        contador=contador,
    )
    registrar_exportacion(
        usuario_actual, "reporte_matriculas_completo", "xlsx", establecimiento_id,
        {"anio": anio, "codigo_plan": codigo_plan, "curso": curso},
        contador[0] if contador else 0,
    )

    # Nombre dinámico del archivo según alcance
    if establecimiento_id:
        nombre_archivo = f"Reporte_Matriculas_Establecimiento_{establecimiento_id}.xlsx"
    elif anio:
        nombre_archivo = f"Reporte_Matriculas_SLEP_{anio}.xlsx"
    else:
        nombre_archivo = "Reporte_Matriculas_SLEP_Global.xlsx"

    headers = {
        'Content-Disposition': f'attachment; filename="{nombre_archivo}"'
    }
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers
    )

@router.post("/{id_matricula}/documento-resolucion")
async def subir_documento_resolucion(
    id_matricula: int,
    archivo: UploadFile = File(...),
    usuario_actual: dict = Depends(verificar_escritura)
):
    """
    Sube el archivo PDF de la resolución de sobrecupo (excedente) al almacenamiento de objetos o local.
    """
    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo enviado está vacío.")
    
    # Validar tamaño máximo permitido (5 MB)
    validar_tamano_archivo(contenido, archivo.filename)

    return matricula_service.guardar_documento_resolucion_db(
        id_matricula, contenido, archivo.filename, usuario_actual
    )

@router.get("/{id_matricula}/ficha-firma-manual")
def ficha_firma_manual(id_matricula: int, usuario_actual: dict = Depends(obtener_usuario_actual)):
    """PDF imprimible para que el apoderado firme a mano (Clave Única bloqueada, SIMPLE caído o sin Clave Única)."""
    pdf, datos = firma_manual_service.generar_ficha(id_matricula, usuario_actual)
    return StreamingResponse(
        pdf, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Ficha_firma_manual_{id_matricula}.pdf"'})


@router.post("/{id_matricula}/firma-manual")
async def registrar_firma_manual(
    id_matricula: int,
    opcion_religion: str = Form(...),
    acepta_compromiso: str = Form(...),
    autoriza_entrevista: str = Form(...),
    autoriza_imagen: str = Form(...),
    declaracion_presente: str = Form(...),
    archivo: Optional[UploadFile] = File(None),
    id_documento: Optional[int] = Form(None),
    usuario_actual: dict = Depends(verificar_escritura),
):
    """Registra la firma en papel: 4 respuestas transcritas + escaneo nuevo (PDF/JPG/PNG) o un respaldo ya adjunto (`id_documento`)."""
    respuestas = reglas_firma_manual.validar_respuestas(
        opcion_religion, acepta_compromiso, autoriza_entrevista, autoriza_imagen, declaracion_presente)
    contenido = await archivo.read() if archivo is not None else b""
    return firma_manual_service.registrar(id_matricula, respuestas, contenido, archivo.filename if archivo else None, usuario_actual, id_documento)


@router.get("/{id_matricula}/firma-manual/escaneo")
def escaneo_firma_manual(id_matricula: int, usuario_actual: dict = Depends(obtener_usuario_actual)):
    """Escaneo de la ficha firmada en papel (autenticado, se transmite desde el servidor)."""
    contenido, tipo, nombre = firma_manual_service.obtener_escaneo(id_matricula, usuario_actual)
    return Response(content=contenido, media_type=tipo,
                    headers={"Content-Disposition": f'inline; filename="{nombre}"', "Cache-Control": "no-store"})


@router.post("/{id_matricula}/documento-traslado")
async def subir_documento_traslado(
    id_matricula: int,
    archivo: UploadFile = File(...),
    usuario_actual: dict = Depends(verificar_escritura)
):
    """
    Sube el archivo PDF o imagen del certificado de retiro/traslado al almacenamiento.
    """
    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo enviado está vacío.")
    
    # Validar tamaño máximo permitido (5 MB)
    validar_tamano_archivo(contenido, archivo.filename)

    return matricula_service.guardar_documento_traslado_db(
        id_matricula, contenido, archivo.filename, usuario_actual
    )
