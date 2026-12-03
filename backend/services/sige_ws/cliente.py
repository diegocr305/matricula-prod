# services/sige_ws/cliente.py
"""Cliente SOAP del web service SIGE (Mineduc). Semilla en memoria, renovación automática una vez ante
código "semilla caducada", timeouts y reintento acotado solo ante errores de red o HTTP 5xx.
Credenciales y semillas jamás se escriben en logs, excepciones ni respuestas de la API."""
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import requests

from services.sige_ws import codigos, xml_builders, xml_parsers
from services.sige_ws.errores import (
    SigeHttp, SigeNoConfigurado, SigeRed, SigeSemillaCaducada,
)

logger = logging.getLogger(__name__)

AMBIENTES = ("certificacion", "produccion")
SERVICIOS = ("semilla", "valida_alumno", "tipo_ensenanza", "curso", "asistencia", "reporte_asistencia")
# URLs de certificación del documento 2017 (el reporte comparte la URL de asistencia). Producción: sin valor por defecto.
URLS_CERTIFICACION = {
    "semilla": "http://certificacion.mineduc.cl/semilla",
    "valida_alumno": "http://certificacion.mineduc.cl/validaAlumno",
    "tipo_ensenanza": "http://certificacion.mineduc.cl/tipoEnsenanzaSige",
    "curso": "http://certificacion.mineduc.cl/cursoSige",
    "asistencia": "http://certificacion.mineduc.cl/asistencia",
    "reporte_asistencia": "http://certificacion.mineduc.cl/asistencia",
}
REINTENTOS_MAX = 2          # reintentos adicionales al primer intento
BACKOFF_BASE_S = 0.5


@dataclass(frozen=True)
class SigeConfig:
    ambiente: str = "certificacion"
    cliente_id: str = ""
    convenio_id: str = ""
    convenio_token: str = field(default="", repr=False)
    urls: tuple = ()            # ((servicio, url), ...) ya resueltas
    ns_fs: str = xml_builders.NS_FS_DEFECTO
    ns_dido: str = xml_builders.NS_DIDO_DEFECTO
    timeout_s: float = 20.0
    pausa_s: float = 0.5

    def url(self, servicio: str) -> str:
        return dict(self.urls).get(servicio, "")

    def faltantes(self) -> list:
        """Nombres de las variables que faltan (nunca valores)."""
        falta = []
        if self.ambiente not in AMBIENTES:
            falta.append("SIGE_WS_AMBIENTE")
        if not self.cliente_id.isdigit() or int(self.cliente_id) <= 0:
            falta.append("SIGE_WS_CLIENTE_ID")
        if not self.convenio_id.isdigit() or int(self.convenio_id) <= 0:
            falta.append("SIGE_WS_CONVENIO_ID")
        if not self.convenio_token.strip():
            falta.append("SIGE_WS_CONVENIO_TOKEN")
        for servicio in SERVICIOS:
            if not self.url(servicio):
                falta.append(f"SIGE_WS_URL_{servicio.upper()}")
        return falta

    @property
    def configurado(self) -> bool:
        return not self.faltantes()


def cargar_config() -> SigeConfig:
    """Lee `config` en cada llamada (permite cambiar el entorno en pruebas sin reiniciar)."""
    import config as c

    ambiente = (c.SIGE_WS_AMBIENTE or "certificacion").strip().lower()
    overrides = {
        "semilla": c.SIGE_WS_URL_SEMILLA, "valida_alumno": c.SIGE_WS_URL_VALIDA_ALUMNO,
        "tipo_ensenanza": c.SIGE_WS_URL_TIPO_ENSENANZA, "curso": c.SIGE_WS_URL_CURSO,
        "asistencia": c.SIGE_WS_URL_ASISTENCIA, "reporte_asistencia": c.SIGE_WS_URL_REPORTE_ASISTENCIA,
    }
    base = URLS_CERTIFICACION if ambiente == "certificacion" else {}
    urls = tuple((s, (overrides.get(s) or base.get(s, "")).strip()) for s in SERVICIOS)
    return SigeConfig(
        ambiente=ambiente, cliente_id=c.SIGE_WS_CLIENTE_ID, convenio_id=c.SIGE_WS_CONVENIO_ID,
        convenio_token=c.SIGE_WS_CONVENIO_TOKEN, urls=urls,
        ns_fs=c.SIGE_WS_NS_FS or xml_builders.NS_FS_DEFECTO,
        ns_dido=c.SIGE_WS_NS_DIDO or xml_builders.NS_DIDO_DEFECTO,
        timeout_s=c.SIGE_WS_TIMEOUT_S, pausa_s=c.SIGE_WS_PAUSA_S,
    )


def sige_configurado() -> bool:
    return cargar_config().configurado


class SigeClient:
    def __init__(self, config: SigeConfig, session: Optional[requests.Session] = None,
                 sleep: Callable[[float], None] = time.sleep):
        if not config.configurado:
            raise SigeNoConfigurado("Integración SIGE no configurada.")
        self.config = config
        self._session = session or requests.Session()
        self._sleep = sleep
        self._semilla: Optional[str] = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ transporte
    def _post(self, servicio: str, cuerpo: bytes) -> bytes:
        """POST SOAP con (connect, read) timeout. Reintenta solo red/5xx. Nunca incluye cuerpo ni URL en errores."""
        url = self.config.url(servicio)
        cabeceras = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '""'}
        ultimo: Exception = SigeRed("No se pudo contactar al servicio SIGE.")
        for intento in range(REINTENTOS_MAX + 1):
            if intento:
                self._sleep(BACKOFF_BASE_S * (2 ** (intento - 1)))
            try:
                r = self._session.post(url, data=cuerpo, headers=cabeceras,
                                       timeout=(min(10.0, self.config.timeout_s), self.config.timeout_s))
            except (requests.Timeout, requests.ConnectionError) as e:
                logger.warning("SIGE %s: error de red (%s), intento %d", servicio, type(e).__name__, intento + 1)
                ultimo = SigeRed("No se pudo contactar al servicio SIGE (tiempo agotado o sin conexión).")
                continue
            except requests.RequestException as e:
                logger.warning("SIGE %s: error de transporte (%s)", servicio, type(e).__name__)
                raise SigeRed("Error de comunicación con el servicio SIGE.") from None
            if r.status_code >= 500:
                logger.warning("SIGE %s: HTTP %s, intento %d", servicio, r.status_code, intento + 1)
                ultimo = SigeHttp(r.status_code)
                continue
            if r.status_code >= 400:
                raise SigeHttp(r.status_code)
            return r.content
        raise ultimo

    # ------------------------------------------------------------ semilla
    def _pedir_semilla(self) -> str:
        cfg = self.config
        cuerpo = xml_builders.construir_semilla(cfg.cliente_id, cfg.convenio_id, cfg.convenio_token, cfg.ns_fs)
        return xml_parsers.parsear_semilla(self._post("semilla", cuerpo)).valor

    def _obtener_semilla(self, renovar_si: Optional[str] = None) -> str:
        """Semilla en caché. `renovar_si`: semilla que acaba de caducar (solo se renueva si sigue siendo la vigente,
        así dos hilos que fallan a la vez piden una sola semilla nueva)."""
        with self._lock:
            if self._semilla is None or (renovar_si is not None and self._semilla == renovar_si):
                self._semilla = self._pedir_semilla()
            return self._semilla

    def probar_semilla(self) -> bool:
        """Pide una semilla nueva (valida credenciales y conectividad). True si Mineduc la entregó."""
        with self._lock:
            self._semilla = self._pedir_semilla()
        return True

    # ------------------------------------------------------------ operaciones con semilla
    def _con_semilla(self, servicio: str, construir: Callable[[str], bytes], parsear: Callable[[bytes], object],
                     tabla: str):
        """Ejecuta la operación; ante código de semilla caducada renueva UNA vez y repite."""
        caducada = codigos.CODIGO_SEMILLA_CADUCADA[tabla]
        semilla = self._obtener_semilla()
        resp = parsear(self._post(servicio, construir(semilla)))
        if resp.codigo != caducada:
            return resp
        semilla = self._obtener_semilla(renovar_si=semilla)
        resp = parsear(self._post(servicio, construir(semilla)))
        if resp.codigo == caducada:
            raise SigeSemillaCaducada("SIGE rechazó la semilla incluso después de renovarla.")
        return resp

    def valida_alumno(self, run, nombres: str, apellido_paterno: str, apellido_materno: str):
        """getValidación. run: (numero, dv). Devuelve RespValidaAlumno (códigos 1..7 sin lanzar)."""
        ns = self.config.ns_fs
        return self._con_semilla(
            "valida_alumno",
            lambda s: xml_builders.construir_valida_alumno(run, nombres, apellido_paterno, apellido_materno, s, ns),
            xml_parsers.parsear_valida_alumno, "valida_alumno",
        )

    def add_tipo_ensenanza(self, datos: dict):
        ns = self.config.ns_dido
        return self._con_semilla(
            "tipo_ensenanza", lambda s: xml_builders.construir_tipo_ensenanza(datos, s, ns),
            lambda x: xml_parsers.parsear_operacion(x, "CodigoRespuestaTipoEnsenanza"), "operacion",
        )

    def add_curso(self, datos: dict):
        ns = self.config.ns_dido
        return self._con_semilla(
            "curso", lambda s: xml_builders.construir_curso(datos, s, ns),
            lambda x: xml_parsers.parsear_operacion(x, "CodigoRespuestaCurso"), "operacion",
        )

    def add_asistencia(self, anio: int, rbd, cod_tipo_ensenanza: int, cod_grado: int, fecha, cursos: list):
        ns = self.config.ns_dido
        return self._con_semilla(
            "asistencia",
            lambda s: xml_builders.construir_asistencia(anio, rbd, cod_tipo_ensenanza, cod_grado, fecha, cursos, s, ns),
            lambda x: xml_parsers.parsear_operacion(x, "CodigoRespuestaAsistencia"), "operacion",
        )

    def reporte_asistencia(self, rbd, codigo_envio: str):
        ns = self.config.ns_dido
        return self._con_semilla(
            "reporte_asistencia", lambda s: xml_builders.construir_reporte_asistencia(rbd, codigo_envio, s, ns),
            xml_parsers.parsear_reporte, "reporte",
        )


# ---------------------------------------------------------------- instancia compartida (conserva la semilla)
_INSTANCIA: Optional[SigeClient] = None
_INSTANCIA_CLAVE = None
_LOCK_INSTANCIA = threading.Lock()


def obtener_cliente() -> SigeClient:
    """Cliente compartido del proceso. 503 (SigeNoConfigurado) si faltan credenciales o URLs."""
    global _INSTANCIA, _INSTANCIA_CLAVE
    cfg = cargar_config()
    if not cfg.configurado:
        raise SigeNoConfigurado("Integración SIGE no configurada.")
    with _LOCK_INSTANCIA:
        if _INSTANCIA is None or _INSTANCIA_CLAVE != cfg:
            _INSTANCIA = SigeClient(cfg)
            _INSTANCIA_CLAVE = cfg
        return _INSTANCIA
