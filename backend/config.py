import logging
import os
from pathlib import Path
from dotenv import load_dotenv

# Ubicar y cargar el archivo .env
BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)
else:
    load_dotenv()

# ==============================================================================
# BASE DE DATOS
# ==============================================================================
DB_NAME = os.getenv("DB_NAME", "sistema_matriculas_sleep")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "admin")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_CLIENT_ENCODING = os.getenv("DB_CLIENT_ENCODING", "utf8")

DB_CONFIG = {
    "dbname": DB_NAME,
    "user": DB_USER,
    "password": DB_PASSWORD,
    "host": DB_HOST,
    "port": DB_PORT,
    "client_encoding": DB_CLIENT_ENCODING
}

# Conexión por URL directa (pooler de Supabase en producción).
# Si está definida, database.py la usa en lugar de DB_CONFIG (host/user/pass sueltos).
DATABASE_URL = os.getenv("DATABASE_URL", None)

# Esquema a fijar en el search_path (producción usa "matriculas").
# Si es None, no se altera el search_path (útil en local sin el esquema creado).
DB_SCHEMA = os.getenv("DB_SCHEMA", None)

DB_POOL_MIN = int(os.getenv("DB_POOL_MIN", "2"))
DB_POOL_MAX = int(os.getenv("DB_POOL_MAX", "20"))
DB_POOL_TIMEOUT = float(os.getenv("DB_POOL_TIMEOUT", "10.0"))

# ==============================================================================
# MATRÍCULA: PERÍODO ABIERTO
# ==============================================================================
# Año escolar actual = año calendario. Con "true" también se puede matricular en el año siguiente
# (período de admisión abierto). Cerrado por defecto; se cambia en backend/.env y se reinicia el backend.
ANIO_MATRICULA_SIGUIENTE_ABIERTO = os.getenv("ANIO_MATRICULA_SIGUIENTE_ABIERTO", "false").strip().lower() in ("1", "true", "si", "sí", "yes")

# ==============================================================================
# SEGURIDAD JWT
# ==============================================================================
# Acepta JWT_SECRET_KEY (nombre usado en el .env de producción) o SECRET_KEY.
SECRET_KEY = os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY", "slep_valparaiso_clave_secreta_super_segura")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120"))

# ==============================================================================
# CORREO ELECTRÓNICO (SMTP)
# ==============================================================================
EMAIL_REMITENTE = os.getenv("EMAIL_REMITENTE", "")
PASSWORD_APP = os.getenv("PASSWORD_APP", "")
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))

# ==============================================================================
# FRONTEND Y CORS
# ==============================================================================
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").strip().rstrip("/")  # sin barra final: los enlaces se arman con f"{FRONTEND_URL}/..."
# Interruptor del correo de confirmacion al apoderado al crear una matricula (apagar con false en .env).
CORREO_CONFIRMACION_MATRICULA = os.getenv("CORREO_CONFIRMACION_MATRICULA", "false").strip().lower() in ("1", "true", "si", "yes")
# Correo automatico al apoderado cuando la matricula queda Firmada (barrido periodico, steering 26). Apagado por defecto.
# Etapa «Anótate en la lista» (steering 27): con true (defecto) un alumno que no figura en la lista SAE de su colegio
# se matricula con la declaración del colegio en vez de bloquearse. Con false rige el bloqueo SAE de siempre.
ANOTATE_LISTA_ACTIVO = os.getenv("ANOTATE_LISTA_ACTIVO", "true").strip().lower() in ("1", "true", "si", "yes")
# Cierre del periodo principal del SAE (hora de Chile). Desde esa fecha todo ingreso NUEVO a un colegio con lista SAE es por
# «Anótate en la lista» (declaracion del colegio); la asignacion SAE ya no habilita por si sola. Vacio = sin cierre.
SAE_CIERRE_FECHA = os.getenv("SAE_CIERRE_FECHA", "2026-12-23").strip()
# Tolerancia de sobrecupo: Matriculador y Docente_Jefe pueden matricular hasta N alumnos sobre los cupos del curso
# (el Director/a recibe aviso); sobre eso solo el Director/a, TI y Admision SLEP.
try:
    SOBRECUPO_TOLERANCIA = max(0, int(os.getenv("SOBRECUPO_TOLERANCIA", "10")))
except ValueError:
    SOBRECUPO_TOLERANCIA = 10


def sae_cerrado(ahora=None) -> bool:
    """True si ya paso la fecha de cierre del SAE (fecha de Chile)."""
    if not SAE_CIERRE_FECHA:
        return False
    from datetime import date, datetime
    try:
        from zoneinfo import ZoneInfo
        hoy = (ahora or datetime.now(ZoneInfo("America/Santiago"))).date()
    except Exception:
        hoy = (ahora or datetime.now()).date()
    try:
        return hoy >= date.fromisoformat(SAE_CIERRE_FECHA)
    except ValueError:
        return False
# --- Proceso anual de matricula (steering 28) ---
# Con false (defecto) la activacion por colegio NO bloquea ninguna matricula (marcha blanca del RBD 1520).
PROCESO_ANUAL_EXIGE_ACTIVACION = os.getenv("PROCESO_ANUAL_EXIGE_ACTIVACION", "false").strip().lower() in ("1", "true", "si", "yes")
# Con la bandera anterior encendida: false (defecto) = solo se validan los colegios que YA activaron su proceso;
# true = ademas un colegio sin proceso activo no puede matricular (409).
PROCESO_ANUAL_BLOQUEA_NO_ACTIVOS = os.getenv("PROCESO_ANUAL_BLOQUEA_NO_ACTIVOS", "false").strip().lower() in ("1", "true", "si", "yes")
# El gate solo aplica a matriculas con anio_escolar >= este valor.
try:
    PROCESO_ANUAL_ANIO_DESDE = int(os.getenv("PROCESO_ANUAL_ANIO_DESDE", "2027"))
except ValueError:
    PROCESO_ANUAL_ANIO_DESDE = 2027
CORREO_ESTADO_AUTOMATICO = os.getenv("CORREO_ESTADO_AUTOMATICO", "false").strip().lower() in ("1", "true", "si", "yes")
def _entero_env(nombre, defecto, minimo, maximo=None):
    try:
        v = int(os.getenv(nombre, str(defecto)).strip())
    except ValueError:
        v = defecto
    v = max(minimo, v)
    return min(v, maximo) if maximo else v
CORREO_ESTADO_BARRIDO_SEGUNDOS = _entero_env("CORREO_ESTADO_BARRIDO_SEGUNDOS", 300, 60)
CORREO_ESTADO_LOTE = _entero_env("CORREO_ESTADO_LOTE", 20, 1, 200)
# Barrido que pasa 'Pendiente Firma' + estado_firma 'Firmada' a 'Activa' (independiente del correo). Segundos entre barridos.
ACTIVAR_FIRMADAS_BARRIDO_SEGUNDOS = _entero_env("ACTIVAR_FIRMADAS_BARRIDO_SEGUNDOS", 120, 30)
# Foto diaria del proceso de matricula (vista ejecutiva). Segundos entre barridos (minimo 600).
FOTO_DIARIA_BARRIDO_SEGUNDOS = _entero_env("FOTO_DIARIA_BARRIDO_SEGUNDOS", 3600, 600)
# Invitacion a firmar en SIMPLE al pasar a 'Pendiente firma'. Apagada por defecto; el reenvio manual siempre funciona.
# Envio automatico del certificado de matricula al titular al emitirlo (por colegio y ano se puede
# sobrescribir en la configuracion; apagado por defecto)
CERTIFICADO_ENVIO_AUTOMATICO = os.getenv("CERTIFICADO_ENVIO_AUTOMATICO", "false").strip().lower() in ("1", "true", "si", "yes")
CORREO_INVITACION_FIRMA = os.getenv("CORREO_INVITACION_FIRMA", "false").strip().lower() in ("1", "true", "si", "yes")
SIMPLE_URL_FIRMA = os.getenv("SIMPLE_URL_FIRMA", "https://tramites.slepvalparaiso.gob.cl/login/claveunica?redirect=https://tramites.slepvalparaiso.gob.cl/tramites/iniciar/59").strip()
_cors_raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
CORS_ORIGINS = [origin.strip() for origin in _cors_raw.split(",") if origin.strip()]

# ==============================================================================
# GOOGLE OAUTH
# ==============================================================================
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")

# ==============================================================================
# ALMACENAMIENTO DE OBJETOS (S3 / CLOUDFLARE R2 / MINIO / LOCAL)
# ==============================================================================
STORAGE_PROVIDER = os.getenv("STORAGE_PROVIDER", "local")  # "s3" o "local"
S3_ENDPOINT_URL = os.getenv("S3_ENDPOINT_URL", None)       # Ej: https://<id>.r2.cloudflarestorage.com o http://localhost:9000
S3_ACCESS_KEY_ID = os.getenv("S3_ACCESS_KEY_ID", "")
S3_SECRET_ACCESS_KEY = os.getenv("S3_SECRET_ACCESS_KEY", "")
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "matriculas-documentos")
S3_REGION_NAME = os.getenv("S3_REGION_NAME", "us-east-1")
STORAGE_LOCAL_DIR = os.getenv("STORAGE_LOCAL_DIR", str(BASE_DIR / "uploads"))

# ==============================================================================
# LÍMITES DE SUBIDA DE ARCHIVOS (5 MB por defecto)
# ==============================================================================
MAX_FILE_SIZE_BYTES = int(os.getenv("MAX_FILE_SIZE_BYTES", str(5 * 1024 * 1024)))
MAX_FILE_SIZE_MB = int(MAX_FILE_SIZE_BYTES / (1024 * 1024))



# --- Módulo de carga SIGE (solo TI) ---
# Correos autorizados (separados por coma). Por defecto solo el encargado de la base de datos.
CARGA_SIGE_USUARIOS = {e.strip().lower() for e in os.getenv("CARGA_SIGE_USUARIOS", "diego.cabrera@slepvalparaiso.cl").split(",") if e.strip()}
# Carpeta temporal de los archivos subidos (se borran a las 48 h). Vacío = carpeta temporal del sistema.
CARGA_SIGE_DIR = os.getenv("CARGA_SIGE_DIR", "")

# --- Integración web service SIGE (Mineduc, interoperabilidad; steering 22) ---
# Credenciales del convenio: SOLO por entorno. Nunca se guardan en código, BD, logs ni respuestas de la API.
SIGE_WS_AMBIENTE = os.getenv("SIGE_WS_AMBIENTE", "certificacion").strip().lower()  # certificacion | produccion
SIGE_WS_CLIENTE_ID = os.getenv("SIGE_WS_CLIENTE_ID", "").strip()
SIGE_WS_CONVENIO_ID = os.getenv("SIGE_WS_CONVENIO_ID", "").strip()
SIGE_WS_CONVENIO_TOKEN = os.getenv("SIGE_WS_CONVENIO_TOKEN", "")
# URL por servicio (override). Vacío = valor por defecto del ambiente (certificación, documento 2017).
# En producción NO hay valor por defecto: deben venir del entorno (las entrega Mineduc con el convenio).
SIGE_WS_URL_SEMILLA = os.getenv("SIGE_WS_URL_SEMILLA", "").strip()
SIGE_WS_URL_VALIDA_ALUMNO = os.getenv("SIGE_WS_URL_VALIDA_ALUMNO", "").strip()
SIGE_WS_URL_TIPO_ENSENANZA = os.getenv("SIGE_WS_URL_TIPO_ENSENANZA", "").strip()
SIGE_WS_URL_CURSO = os.getenv("SIGE_WS_URL_CURSO", "").strip()
SIGE_WS_URL_ASISTENCIA = os.getenv("SIGE_WS_URL_ASISTENCIA", "").strip()
SIGE_WS_URL_REPORTE_ASISTENCIA = os.getenv("SIGE_WS_URL_REPORTE_ASISTENCIA", "").strip()
# Namespaces XML (override; los del documento 2017 pueden haber cambiado).
SIGE_WS_NS_FS = os.getenv("SIGE_WS_NS_FS", "").strip()      # semilla y valida alumno
SIGE_WS_NS_DIDO = os.getenv("SIGE_WS_NS_DIDO", "").strip()  # tipo de enseñanza, curso, asistencia, reporte
SIGE_WS_TIMEOUT_S = float(os.getenv("SIGE_WS_TIMEOUT_S", "20"))
SIGE_WS_PAUSA_S = float(os.getenv("SIGE_WS_PAUSA_S", "0.5"))  # pausa entre llamadas en lote
def _bool_env(nombre):
    return os.getenv(nombre, "false").strip().lower() in ("1", "true", "si", "yes")
# Informes semanales por correo (apagados por defecto). Hora local America/Santiago; requieren apply_foto_diaria_migration.py aplicada.
INFORME_UATP_ACTIVO = _bool_env("INFORME_UATP_ACTIVO")
INFORME_DIRECTOR_ACTIVO = _bool_env("INFORME_DIRECTOR_ACTIVO")
def parsear_dias_semana(texto, defecto=(0,)):
    """INFORME_DIA_SEMANA: lista separada por comas de dias (0 = lunes ... 6 = domingo), p. ej. "0,4" = lunes y viernes.
    Valores invalidos se ignoran con una advertencia; sin ninguno valido se usa `defecto` (lunes). Sin repetidos, ordenados."""
    dias = set()
    for parte in str(texto or "").split(","):
        parte = parte.strip()
        if not parte:
            continue
        if parte.isdigit() and 0 <= int(parte) <= 6:
            dias.add(int(parte))
        else:
            logging.getLogger(__name__).warning("INFORME_DIA_SEMANA: valor invalido %r ignorado (use 0 a 6 separados por coma).", parte)
    return tuple(sorted(dias)) or tuple(defecto)
INFORME_DIAS_SEMANA = parsear_dias_semana(os.getenv("INFORME_DIA_SEMANA", "0"))
INFORME_DIA_SEMANA = INFORME_DIAS_SEMANA[0]  # compatibilidad: primer dia configurado
INFORME_HORA = _entero_env("INFORME_HORA", 8, 0, 23)
# Plazo de renovación que se menciona al cierre del informe al Director/a (texto libre, p. ej. "22 de marzo"). Vacío = se omite la línea.
INFORME_FECHA_LIMITE_RENOVACION = os.getenv("INFORME_FECHA_LIMITE_RENOVACION", "").strip()[:60]
