import asyncio
import logging
from services import firma_otp_mineduc
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from contextlib import asynccontextmanager
from config import CORS_ORIGINS, CORREO_ESTADO_AUTOMATICO, CORREO_ESTADO_BARRIDO_SEGUNDOS, ACTIVAR_FIRMADAS_BARRIDO_SEGUNDOS, FOTO_DIARIA_BARRIDO_SEGUNDOS, INFORME_UATP_ACTIVO, INFORME_DIRECTOR_ACTIVO
from database import get_db_pool, close_db_pool
from contexto_auditoria import MiddlewareContextoAuditoria

# Importamos los enrutadores que acabamos de crear
from routers import auth, dashboard, estudiantes, matriculas, reportes, documentos
from routers import establecimientos, asistencia, carga_sige, seguridad, respaldos, admin_usuarios, academico, sige_ws, suspensiones, oferta, firma, gestion_documental, publico, avisos, anulacion_matricula, alertas_matricula, sae, proceso_anual, certificado_regular, solicitudes_acceso, restricciones, config_adultos, vista_ejecutiva

def _advertir_configuracion_correo():
    """Deja en el log (journalctl) los problemas de configuración de correo; nunca impide arrancar."""
    try:
        from services.estado_correo import estado_correo_actual
        for aviso in estado_correo_actual()["advertencias"]:
            logging.getLogger("uvicorn.error").warning("[CORREO] %s", aviso)
    except Exception:
        pass


async def _bucle_correo_estado():
    """Barrido periodico del correo al quedar Firmada (steering 26). Nunca termina por un error."""
    from services import correo_estado_service
    while True:
        await asyncio.sleep(CORREO_ESTADO_BARRIDO_SEGUNDOS)
        try:
            await asyncio.to_thread(correo_estado_service.barrer)
        except Exception as e:
            logging.getLogger("uvicorn.error").warning("[CORREO_ESTADO] %s", e)


async def _bucle_activar_firmadas():
    """Barrido liviano: Pendiente Firma + Firmada pasa a Activa. Nunca termina por un error."""
    from services import activar_firmadas_service
    while True:
        try:
            await asyncio.to_thread(activar_firmadas_service.barrer)
        except Exception as e:
            logging.getLogger("uvicorn.error").warning("[ACTIVAR_FIRMADAS] %s", e)
        await asyncio.sleep(ACTIVAR_FIRMADAS_BARRIDO_SEGUNDOS)


async def _bucle_foto_diaria():
    """Foto diaria del proceso (vista ejecutiva). Espera inicial para no cargar el arranque. Nunca termina por un error."""
    from services import foto_diaria_service
    await asyncio.sleep(60)
    while True:
        try:
            await asyncio.to_thread(foto_diaria_service.barrer)
        except Exception as e:
            logging.getLogger("uvicorn.error").warning("[FOTO_DIARIA] %s", e)
        await asyncio.sleep(FOTO_DIARIA_BARRIDO_SEGUNDOS)
async def _bucle_informes():
    """Informes semanales por correo (UATP y Directores). Revisa cada hora; el registro semanal evita repetir. Nunca termina por un error."""
    from services import informe_service
    await asyncio.sleep(120)
    while True:
        try:
            r = await asyncio.to_thread(informe_service.enviar_semanal)
            if r.get("uatp") or r.get("directores"):
                logging.getLogger("uvicorn.error").info("[INFORMES] %s", r)
        except Exception as e:
            logging.getLogger("uvicorn.error").warning("[INFORMES] %s", e)
        await asyncio.sleep(3600)
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Inicializar pool de conexiones
    get_db_pool()
    firma_otp_mineduc.validar_configuracion()
    _advertir_configuracion_correo()
    tarea_correo = asyncio.create_task(_bucle_correo_estado()) if CORREO_ESTADO_AUTOMATICO else None
    tarea_activar = asyncio.create_task(_bucle_activar_firmadas())
    tarea_foto = asyncio.create_task(_bucle_foto_diaria())
    tarea_informes = asyncio.create_task(_bucle_informes()) if (INFORME_UATP_ACTIVO or INFORME_DIRECTOR_ACTIVO) else None
    yield
    if tarea_informes:
        tarea_informes.cancel()
    tarea_foto.cancel()
    tarea_activar.cancel()
    if tarea_correo:
        tarea_correo.cancel()
    # Shutdown: Cerrar conexiones del pool de manera limpia
    close_db_pool()

app = FastAPI(title="API Sistema RGM - SLEP Valparaíso", lifespan=lifespan)
# Contexto de auditoría (usuario/IP) para el trigger de la BD
app.add_middleware(MiddlewareContextoAuditoria)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS, 
    allow_credentials=True,
    allow_methods=["*"], 
    allow_headers=["*"],
)

# Conectamos las rutas
app.include_router(auth.router)
app.include_router(seguridad.router)
app.include_router(respaldos.router)
app.include_router(estudiantes.router)
app.include_router(matriculas.router)
app.include_router(dashboard.router)
app.include_router(establecimientos.router)
app.include_router(reportes.router)
app.include_router(documentos.router)
app.include_router(asistencia.router)
app.include_router(carga_sige.router)
app.include_router(admin_usuarios.router)
app.include_router(solicitudes_acceso.router)
app.include_router(academico.router)
app.include_router(sige_ws.router)
app.include_router(suspensiones.router)
app.include_router(oferta.router)
app.include_router(certificado_regular.router)
app.include_router(proceso_anual.router)
app.include_router(vista_ejecutiva.router)
app.include_router(firma.router)
app.include_router(gestion_documental.router)
app.include_router(publico.router)
app.include_router(avisos.router)
app.include_router(anulacion_matricula.router)
app.include_router(alertas_matricula.router)
app.include_router(sae.router)
app.include_router(restricciones.router)
app.include_router(config_adultos.router)

@app.get("/")
def estado_servidor():
    return {"status": "En línea", "mensaje": "API RGM funcionando de forma modular"}