# routers/estudiantes.py
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from typing import Literal, Optional
from pydantic import BaseModel
from security import obtener_usuario_actual, verificar_escritura, es_usuario_slep
import roles

from fastapi.responses import StreamingResponse
from services import estudiante_service, ficha_imprimible_service
from services.storage_service import validar_tamano_archivo

router = APIRouter(prefix="/estudiante", tags=["Estudiantes"])

class CrearEstudianteRequest(BaseModel):
    # 1. Datos Personales
    run: str
    nombres: str
    apellido_paterno: str
    apellido_materno: str
    fecha_nacimiento: str
    sexo: str
    domicilio: str
    # Dirección estructurada del estudiante (calle, número y comuna obligatorios; sector/cerro opcional)
    calle: Optional[str] = None
    numero: Optional[str] = None
    sector: Optional[str] = None
    comuna: Optional[str] = None
    latitud: Optional[str] = ""
    longitud: Optional[str] = ""
    pais_origen_estudiante: Optional[str] = "Chile"
    doc_extranjero_estudiante: Optional[str] = None
    # Colegio donde se matriculara (solo lo respeta si el usuario es central; un perfil de colegio usa el suyo).
    id_establecimiento: Optional[int] = None
    
    # 2. Apoderado Titular
    # Obligatorios salvo en colegios de adultos sin apoderado (lo valida el servicio: crear_estudiante_db).
    run_apoderado: Optional[str] = None
    nombres_apoderado: Optional[str] = None
    apellido_paterno_apoderado: Optional[str] = None
    apellido_materno_apoderado: Optional[str] = None
    domicilio_apoderado: Optional[str] = None
    calle_apoderado: Optional[str] = None
    numero_apoderado: Optional[str] = None
    sector_apoderado: Optional[str] = None
    comuna_apoderado: Optional[str] = None
    telefono_apoderado: Optional[str] = None
    telefono_fijo_apoderado: Optional[str] = None
    correo_apoderado: Optional[str] = None
    relacion_estudiante: Optional[str] = None
    ruta_documento_tutor: Optional[str] = None
    pais_origen_apoderado: Optional[str] = "Chile"
    doc_extranjero_apoderado: Optional[str] = None

    # 3. Apoderado Suplente (Opcional)
    tiene_suplente: Optional[bool] = False
    run_suplente: Optional[str] = None
    nombres_suplente: Optional[str] = None
    apellido_paterno_suplente: Optional[str] = None
    apellido_materno_suplente: Optional[str] = None
    domicilio_suplente: Optional[str] = None
    calle_suplente: Optional[str] = None
    numero_suplente: Optional[str] = None
    sector_suplente: Optional[str] = None
    comuna_suplente: Optional[str] = None
    telefono_suplente: Optional[str] = None
    correo_suplente: Optional[str] = None
    relacion_suplente: Optional[str] = None

    # 4. Ficha Médica y Salud
    sistema_salud: Optional[str] = "FONASA"
    letra_fonasa: Optional[str] = "A"
    cesfam: Optional[str] = "No informado"
    centro_emergencia: Optional[str] = "No informado"
    alergias: Optional[str] = ""
    diagnostico_medico: Optional[str] = "No"
    medico_tratante: Optional[str] = "No informado"
    medicamento: Optional[str] = ""
    nee: Optional[str] = "No"
    nee_tipo: Optional[str] = "No aplica"


class PersonaFamiliar(BaseModel):
    rut: Optional[str] = None
    nombres: Optional[str] = None
    apellido_paterno: Optional[str] = None
    apellido_materno: Optional[str] = None
    domicilio: Optional[str] = None
    telefono: Optional[str] = None
    correo: Optional[str] = None
    nivel_educacional: Optional[str] = None


class FichaEde(BaseModel):
    """Campos de la Circular 0030 / EDE. Padre y madre obligatorios salvo 'sin_datos_*'."""
    nombre_social: Optional[str] = None
    identidad_genero: Optional[str] = None
    nacionalidad: Optional[str] = None
    pueblo_originario: Optional[str] = None
    region_nacimiento: Optional[str] = None
    ciudad_nacimiento: Optional[str] = None
    vive_con: Optional[str] = None
    sin_datos_padre: bool = False
    padre_es: Optional[Literal["titular", "suplente", "otra"]] = None   # "es el mismo apoderado titular/suplente"
    padre: Optional[PersonaFamiliar] = None
    sin_datos_madre: bool = False
    madre_es: Optional[Literal["titular", "suplente", "otra"]] = None
    madre: Optional[PersonaFamiliar] = None
    nivel_educacional_apoderado: Optional[str] = None
    nivel_educacional_suplente: Optional[str] = None


class ActualizarEstudianteRequest(BaseModel):
    # 0. Campos Circular 0030 / EDE (None = no se modifican)
    ficha_ede: Optional[FichaEde] = None

    # 1. Domicilio Estudiante
    calle: Optional[str] = None
    numero: Optional[str] = None
    sector: Optional[str] = None
    comuna: Optional[str] = None
    domicilio_estudiante: Optional[str] = None
    
    # 2. Apoderado Titular
    rut_apoderado: Optional[str] = None
    nombres_apoderado: Optional[str] = None
    apellido_paterno_apoderado: Optional[str] = None
    apellido_materno_apoderado: Optional[str] = None
    domicilio_apoderado: Optional[str] = None
    # Domicilio del apoderado desglosado (georreferenciable). Si vienen, se
    # componen a 'domicilio_apoderado'. Retrocompatible: si no vienen, se usa
    # domicilio_apoderado tal cual.
    calle_apoderado: Optional[str] = None
    numero_apoderado: Optional[str] = None
    sector_apoderado: Optional[str] = None
    comuna_apoderado: Optional[str] = None
    telefono_apoderado: Optional[str] = None
    telefono_fijo_apoderado: Optional[str] = None  # None = no se modifica
    correo_apoderado: Optional[str] = None
    relacion_apoderado: Optional[str] = None

    # 3. Apoderado Suplente
    modificar_suplente: Optional[bool] = False
    tiene_suplente: Optional[bool] = None
    rut_suplente: Optional[str] = None
    nombres_suplente: Optional[str] = None
    apellido_paterno_suplente: Optional[str] = None
    apellido_materno_suplente: Optional[str] = None
    domicilio_suplente: Optional[str] = None
    calle_suplente: Optional[str] = None
    numero_suplente: Optional[str] = None
    sector_suplente: Optional[str] = None
    comuna_suplente: Optional[str] = None
    telefono_suplente: Optional[str] = None
    correo_suplente: Optional[str] = None
    relacion_suplente: Optional[str] = None

    # 1b. Correo del estudiante (None = no se modifica)
    correo_personal: Optional[str] = None
    correo_institucional: Optional[str] = None

    # 4. Ficha Médica
    actualizar_salud: Optional[bool] = False
    sistema_salud: Optional[str] = None
    letra_fonasa: Optional[str] = None
    cesfam: Optional[str] = None
    centro_emergencia: Optional[str] = None
    alergias: Optional[str] = None
    diagnostico_medico: Optional[str] = None
    medico_tratante: Optional[str] = None
    medicamento: Optional[str] = None
    nee: Optional[str] = None
    nee_tipo: Optional[str] = None

@router.get("/buscar")
def buscar_estudiantes(
    q: str, 
    establecimiento_id: Optional[int] = None, 
    buscar_global: Optional[bool] = False,
    usuario_actual: dict = Depends(obtener_usuario_actual)
):
    if not es_usuario_slep(usuario_actual) and not buscar_global:
        establecimiento_id = usuario_actual.get("id_establecimiento")
    elif buscar_global:
        establecimiento_id = None

    return estudiante_service.buscar_estudiantes_db(
        q, establecimiento_id, alcance=usuario_actual.get("alcance_cursos")
    )

@router.get("")
def obtener_estudiantes(
    q: Optional[str] = None, 
    establecimiento_id: Optional[int] = None, 
    buscar_global: Optional[bool] = False,
    page: int = 1,
    page_size: int = 50,
    anio: Optional[int] = None,
    codigo: Optional[int] = None,
    curso: Optional[str] = None,
    estado: Optional[str] = None,
    usuario_actual: dict = Depends(obtener_usuario_actual)
):
    alcance = usuario_actual.get("alcance_cursos")
    if alcance is not None:
        # Con alcance por curso no hay listado global: siempre su colegio y solo sus cursos.
        establecimiento_id = usuario_actual.get("id_establecimiento")
    elif not es_usuario_slep(usuario_actual) and not buscar_global:
        establecimiento_id = usuario_actual.get("id_establecimiento")
    elif not buscar_global and establecimiento_id is not None:
        establecimiento_id = establecimiento_id
    elif buscar_global:
        establecimiento_id = None
        
    return estudiante_service.obtener_estudiantes_db(
        establecimiento_id=establecimiento_id,
        q=q,
        page=page,
        page_size=page_size,
        anio=anio,
        codigo=codigo,
        curso=curso,
        estado=estado,
        alcance=alcance,
    )

@router.get("/apoderado/buscar/{rut_apoderado}")
def buscar_apoderado(rut_apoderado: str, usuario_actual: dict = Depends(obtener_usuario_actual)):
    return estudiante_service.buscar_apoderado_por_rut_db(rut_apoderado)

@router.get("/{rut}/ficha-pdf")
def ficha_pdf(rut: str, anio: Optional[int] = None, usuario_actual: dict = Depends(obtener_usuario_actual)):
    """PDF imprimible de la ficha (sin datos de salud, restricciones ni encuestas de retiro). Cada impresion queda auditada."""
    buffer, datos = ficha_imprimible_service.generar_ficha_estudiante(rut, anio, usuario_actual)
    return StreamingResponse(buffer, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="Ficha_estudiante_{datos["anio"]}.pdf"', "Cache-Control": "no-store"})
@router.get("/{rut}")
def obtener_ficha_estudiante(rut: str, usuario_actual: dict = Depends(obtener_usuario_actual)):
    return estudiante_service.obtener_ficha_estudiante_db(rut, usuario_actual)

@router.post("")
def crear_estudiante(payload: CrearEstudianteRequest, usuario_actual: dict = Depends(verificar_escritura)):
    datos = payload.model_dump()
    if not es_usuario_slep(usuario_actual):
        datos["id_establecimiento"] = usuario_actual.get("id_establecimiento")
    return estudiante_service.crear_estudiante_db(datos)

@router.put("/{rut}")
def actualizar_datos_estudiante(rut: str, req: ActualizarEstudianteRequest, usuario_actual: dict = Depends(verificar_escritura)):
    id_usuario = usuario_actual.get("id_usuario")
    return estudiante_service.actualizar_datos_estudiante_db(rut, req, id_usuario, usuario_actual)

@router.post("/{rut}/documento-tutor")
async def subir_documento_tutor(
    rut: str,
    archivo: UploadFile = File(...),
    usuario_actual: dict = Depends(verificar_escritura)
):
    """
    Sube el archivo PDF de la resolución/acreditación de tutor legal al almacenamiento de objetos o local.
    """
    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo enviado está vacío.")
    
    # Validar tamaño máximo permitido (5 MB)
    validar_tamano_archivo(contenido, archivo.filename)

    return estudiante_service.guardar_documento_tutor_db(
        rut, contenido, archivo.filename, usuario_actual
    )
