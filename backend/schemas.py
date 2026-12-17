from pydantic import BaseModel
from typing import Literal, Optional
from datetime import date

class DeclaracionAdmision(BaseModel):
    # Declaracion del colegio sin lista SAE (steering 27). La identidad de quien acepta sale del JWT, no de aqui.
    opcion: str
    motivo: Optional[str] = None
    version: str


class MatriculaCreate(BaseModel):
    numero_correlativo: int
    anio_escolar: int
    id_estudiante: int
    id_establecimiento: int
    fecha_matricula: date
    nivel_ensenanza: str
    curso: str
    id_usuario_ejecutor: int
    cod_tipo_ensenanza: Optional[int] = None
    cod_grado: Optional[int] = None
    letra_curso: Optional[str] = None
    es_excedente: bool = False
    numero_resolucion_excedente: Optional[str] = None
    fecha_resolucion_excedente: Optional[date] = None
    es_alumno_practica: Optional[bool] = False
    opcion_religion: str
    acepta_compromiso: bool
    autoriza_entrevista: bool
    autoriza_imagen: bool
    metodo_firma: str
    # Circular 0030: matrícula Definitiva o Provisoria (ej. migrante con documentos pendientes)
    tipo_matricula: Literal["Definitiva", "Provisoria"] = "Definitiva"
    # Si el documento de respaldo no se presentó: tipo (clave de TIPOS_DOCUMENTO) y motivo (mín. 5 caracteres).
    # Se deja constancia en las observaciones de la matrícula; no crea fila de documento.
    documento_pendiente_tipo: Optional[str] = None
    documento_pendiente_motivo: Optional[str] = None
    # Declaracion de admision (steering 27): solo se exige en colegios sin lista SAE y alumno nuevo.
    declaracion_admision: Optional[DeclaracionAdmision] = None

class MatriculaUpdate(BaseModel):
    estado: str
    fecha_retiro: Optional[date] = None
    motivo_retiro: Optional[str] = None
    observaciones: Optional[str] = None
    id_usuario_ejecutor: int 
    correo_destino: Optional[str] = None

class CuestionarioRetiro(BaseModel):
    rut_estudiante: str 
    motivo_real: str    

class LoginRequest(BaseModel):
    email: str
    password: str
    rol: str