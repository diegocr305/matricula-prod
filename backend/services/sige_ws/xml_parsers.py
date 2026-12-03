# services/sige_ws/xml_parsers.py
"""Lectura de las respuestas SOAP del web service SIGE. Parser endurecido (sin entidades ni red).
Un código de negocio NUNCA lanza: se devuelve para que el llamador decida. Solo el XML inválido lanza."""
from dataclasses import dataclass, field
from typing import List, Optional

from lxml import etree

from services.sige_ws import codigos
from services.sige_ws.errores import SigeRespuestaInvalida

_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, dtd_validation=False,
                          huge_tree=False, remove_comments=True)


@dataclass
class RespSemilla:
    valor: str = field(repr=False)  # la semilla es secreta: no sale en repr ni logs


@dataclass
class RespValidaAlumno:
    codigo: int
    glosa: str


@dataclass
class RespOperacion:
    """addTipoEnsenanza, addCurso o addAsistencia."""
    codigo: int
    glosa: str
    mensajes: List[str] = field(default_factory=list)
    codigo_envio: Optional[str] = None


@dataclass
class RespReporte:
    codigo: int
    glosa: str
    mensajes: List[str] = field(default_factory=list)


def _local(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def _contenido(xml: bytes):
    """Primer elemento dentro de Body. SOAP Fault o estructura ajena -> SigeRespuestaInvalida."""
    if not xml or not xml.strip():
        raise SigeRespuestaInvalida("La respuesta de SIGE está vacía.")
    try:
        raiz = etree.fromstring(xml, _PARSER)
    except etree.XMLSyntaxError:
        raise SigeRespuestaInvalida("La respuesta de SIGE no es un XML válido.") from None
    if _local(raiz) != "Envelope":
        raise SigeRespuestaInvalida("La respuesta de SIGE no es un sobre SOAP.")
    cuerpo = next((h for h in raiz if _local(h) == "Body"), None)
    if cuerpo is None or len(cuerpo) == 0:
        raise SigeRespuestaInvalida("La respuesta SOAP de SIGE no trae contenido.")
    primero = cuerpo[0]
    if _local(primero) == "Fault":
        raise SigeRespuestaInvalida("SIGE respondió un SOAP Fault.")
    return primero


def _texto(contenedor, nombre: str) -> Optional[str]:
    for el in contenedor.iter():
        if _local(el) == nombre and el.text is not None and el.text.strip():
            return el.text.strip()
    return None


def _entero(contenedor, nombre: str) -> int:
    valor = _texto(contenedor, nombre)
    if valor is None:
        raise SigeRespuestaInvalida(f"Falta el elemento {nombre} en la respuesta de SIGE.")
    try:
        return int(valor)
    except ValueError:
        raise SigeRespuestaInvalida(f"El elemento {nombre} no es un entero.") from None


def _mensajes(contenedor) -> List[str]:
    """Textos de los elementos cuyo nombre contiene 'Mensaje' (listado de mensajes de validación)."""
    salida = []
    for el in contenedor.iter():
        if "mensaje" in _local(el).lower():
            if el.text and el.text.strip():
                salida.append(el.text.strip()[:500])
    return salida[:50]


def parsear_semilla(xml: bytes) -> RespSemilla:
    valor = _texto(_contenido(xml), "ValorSemilla")
    if not valor:
        raise SigeRespuestaInvalida("SIGE no entregó una semilla (revise las credenciales del convenio).")
    return RespSemilla(valor=valor)


def parsear_valida_alumno(xml: bytes) -> RespValidaAlumno:
    codigo = _entero(_contenido(xml), "ExisteFichaAlumno")
    return RespValidaAlumno(codigo=codigo, glosa=codigos.glosa("valida_alumno", codigo))


def parsear_operacion(xml: bytes, elemento_codigo: str) -> RespOperacion:
    """elemento_codigo: CodigoRespuestaTipoEnsenanza | CodigoRespuestaCurso | CodigoRespuestaAsistencia."""
    cont = _contenido(xml)
    codigo = _entero(cont, elemento_codigo)
    return RespOperacion(codigo=codigo, glosa=codigos.glosa("operacion", codigo), mensajes=_mensajes(cont),
                         codigo_envio=_texto(cont, "CodigoEnvioAsistencia"))


def parsear_reporte(xml: bytes) -> RespReporte:
    cont = _contenido(xml)
    codigo = _entero(cont, "CodigoRespuestaReporteEnvioAsistencia")
    return RespReporte(codigo=codigo, glosa=codigos.glosa("reporte", codigo), mensajes=_mensajes(cont))
