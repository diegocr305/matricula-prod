"""Respuestas SOAP simuladas del web service SIGE, tomadas de los ejemplos de Especificaciones WS SIGE (Mineduc 2017)."""
NS_FS = "http://wwwfs.mineduc.cl/Archivos/Schemas/"
NS_DIDO = "http://dido.mineduc.cl/Archivos/Schemas/"

_ENV = ('<soapenv:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
        '<soapenv:Body>{cuerpo}</soapenv:Body></soapenv:Envelope>')


def _sobre(cuerpo: str) -> bytes:
    return _ENV.format(cuerpo=cuerpo).encode("utf-8")


SEMILLA = "8KgDjwExIVkjsahvXgVYP8bSnHIBmzdx"
SEMILLA_2 = "OXNNqGGYGNA9KVCAwnd2LpjsFasPFnWC"


def semilla(valor: str = SEMILLA) -> bytes:
    return _sobre(f'<SemillaServicios xmlns="{NS_FS}"><ValorSemilla>{valor}</ValorSemilla></SemillaServicios>')


def valida_alumno(codigo: int) -> bytes:
    return _sobre(f'<SalidaValidaAlumnoSige xmlns="{NS_FS}"><ExisteFichaAlumno>{codigo}</ExisteFichaAlumno></SalidaValidaAlumnoSige>')


def tipo_ensenanza(codigo: int, mensajes=()) -> bytes:
    m = "".join(f"<Mensaje>{x}</Mensaje>" for x in mensajes)
    return _sobre(f'<SalidaAddTipoEnsenanzaSige xmlns="{NS_DIDO}"><CodigoRespuestaTipoEnsenanza>{codigo}'
                  f'</CodigoRespuestaTipoEnsenanza>{m}</SalidaAddTipoEnsenanzaSige>')


def curso(codigo: int) -> bytes:
    """El ejemplo del PDF (pág. 16) muestra justamente el código 6."""
    return _sobre(f'<SalidaAddCursoSige xmlns="{NS_DIDO}"><CodigoRespuestaCurso>{codigo}</CodigoRespuestaCurso></SalidaAddCursoSige>')


def asistencia(codigo: int, codigo_envio: str = "20170529175153307727000000", mensajes=()) -> bytes:
    m = "".join(f"<Mensaje>{x}</Mensaje>" for x in mensajes)
    return _sobre(f'<SalidaAddAsistenciaSige xmlns="{NS_DIDO}"><CodigoRespuestaAsistencia>{codigo}</CodigoRespuestaAsistencia>'
                  f'<CodigoEnvioAsistencia>{codigo_envio}</CodigoEnvioAsistencia>{m}</SalidaAddAsistenciaSige>')


def reporte(codigo: int) -> bytes:
    """El ejemplo del PDF (pág. 23) muestra el código 9 (semilla caducada)."""
    return _sobre(f'<SalidaGetReporteEnvioAsistenciaSige xmlns="{NS_DIDO}">'
                  f'<CodigoRespuestaReporteEnvioAsistencia>{codigo}</CodigoRespuestaReporteEnvioAsistencia>'
                  f'</SalidaGetReporteEnvioAsistenciaSige>')


FAULT = _sobre('<soapenv:Fault><faultcode>Server</faultcode><faultstring>boom</faultstring></soapenv:Fault>')
XML_ROTO = b"<soapenv:Envelope><no cierra"
XML_CON_ENTIDAD = (b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
                   b'<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"><soapenv:Body>'
                   b'<SalidaValidaAlumnoSige><ExisteFichaAlumno>&e;</ExisteFichaAlumno></SalidaValidaAlumnoSige>'
                   b'</soapenv:Body></soapenv:Envelope>')
