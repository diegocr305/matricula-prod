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
