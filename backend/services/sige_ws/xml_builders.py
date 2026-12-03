# services/sige_ws/xml_builders.py
"""Construcción de los sobres SOAP del web service SIGE (Especificaciones WS SIGE 2017).
Funciones puras: sin red ni configuración. Todo valor pasa por lxml (que lo escapa); nunca se concatena texto XML.
Namespaces como parámetro: los de los ejemplos del PDF son los valores por defecto y pueden haber cambiado."""
from datetime import date
from typing import Iterable, Optional, Tuple

from lxml import etree

NS_SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
NS_FS_DEFECTO = "http://wwwfs.mineduc.cl/Archivos/Schemas/"    # semilla y valida alumno
NS_DIDO_DEFECTO = "http://dido.mineduc.cl/Archivos/Schemas/"   # tipo de enseñanza, curso, asistencia, reporte


def formatear_fecha(valor: date) -> str:
    """Formato de fecha del XML. El PDF imprime YYYY-MM-DD (p. ej. 2017-05-22) y sin hora.
    Único punto a cambiar si Mineduc pide otro formato."""
    return valor.strftime("%Y-%m-%d")


def formatear_hora(valor: Optional[str]) -> str:
    """Hora HH:MM:SS; sin dato, 00:00:00 (así lo muestra el ejemplo del PDF)."""
    return valor or "00:00:00"


def partir_run(run) -> Optional[Tuple[int, str]]:
    """(numero, dv) de un RUN 'cuerpo-DV' o 'cuerpo DV'; None si no es un RUN utilizable (p. ej. un IPE).
    El servicio solo define Run (numero + dv): un IPE no se envía nunca con un RUN inventado."""
    from services.utils import normalizar_rut, validar_rut
    from etl.rut import es_ipe

    texto = str(run or "").strip()
    if not texto:
        return None
    sin_formato = texto.replace(".", "").replace(" ", "")
    if "-" not in sin_formato and es_ipe(sin_formato):
        return None
    if not validar_rut(sin_formato):
        return None
    cuerpo, _, dv = normalizar_rut(sin_formato).rpartition("-")
    if not cuerpo.isdigit():
        return None
    return int(cuerpo), dv


def _sobre(ns: str, operacion: str):
    """(raíz, elemento de la operación) con prefijos soapenv y sch como en los ejemplos del PDF."""
    raiz = etree.Element(f"{{{NS_SOAP}}}Envelope", nsmap={"soapenv": NS_SOAP, "sch": ns})
    etree.SubElement(raiz, f"{{{NS_SOAP}}}Header")
    cuerpo = etree.SubElement(raiz, f"{{{NS_SOAP}}}Body")
    return raiz, etree.SubElement(cuerpo, f"{{{ns}}}{operacion}")


def _hijo(padre, ns: str, nombre: str, valor=None):
    el = etree.SubElement(padre, f"{{{ns}}}{nombre}")
    if valor is not None:
        el.text = str(valor)
    return el


def _booleano(valor) -> str:
    return "true" if valor else "false"


def _run(padre, ns: str, run: Tuple[int, str]):
    el = _hijo(padre, ns, "Run")
    _hijo(el, ns, "numero", run[0])
    _hijo(el, ns, "dv", run[1])


def _serializar(raiz) -> bytes:
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8")


def construir_semilla(cliente_id, convenio_id, convenio_token: str, ns: str = NS_FS_DEFECTO) -> bytes:
    """getSemillaServicios."""
    raiz, op = _sobre(ns, "EntradaSemillaServicios")
    _hijo(op, ns, "ClienteId", cliente_id)
    _hijo(op, ns, "ConvenioId", convenio_id)
    _hijo(op, ns, "ConvenioToken", convenio_token)
    return _serializar(raiz)


def construir_valida_alumno(run: Tuple[int, str], nombres: str, apellido_paterno: str, apellido_materno: str,
                            semilla: str, ns: str = NS_FS_DEFECTO) -> bytes:
    """getValidación."""
    raiz, op = _sobre(ns, "EntradaValidaAlumnoSige")
    _run(op, ns, run)
    _hijo(op, ns, "Nombres", nombres)
    _hijo(op, ns, "ApellidoPaterno", apellido_paterno)
    _hijo(op, ns, "ApellidoMaterno", apellido_materno)
    _hijo(op, ns, "Semilla", semilla)
    return _serializar(raiz)


def construir_tipo_ensenanza(d: dict, semilla: str, ns: str = NS_DIDO_DEFECTO) -> bytes:
    """addTipoEnsenanza. d: anio, rbd, cod_tipo_ensenanza, numero_autorizacion, fecha_autorizacion (date),
    tiene_centro_padres, tiene_personalidad_juridica, numero_grupos_diferenciales y horarios opcionales
    (inicio_manana, termino_manana, inicio_tarde, termino_tarde, inicio_manana_tarde, termino_manana_tarde,
    inicio_vespertino, termino_vespertino)."""
    raiz, op = _sobre(ns, "EntradaAddTipoEnsenanzaSige")
    rec = _hijo(op, ns, "RecordTipoEnsenanzaSige")
    pk = _hijo(rec, ns, "PKTipoEnsenanzaSige")
    _hijo(pk, ns, "AnioEscolar", d["anio"])
    _hijo(pk, ns, "RBD", d["rbd"])
    _hijo(pk, ns, "CodigoTipoEnsenanza", d["cod_tipo_ensenanza"])
    _hijo(rec, ns, "EstadoTipoEnsenanza", 1)
    _hijo(rec, ns, "NumeroAutorizacion", d["numero_autorizacion"])
    _hijo(rec, ns, "FechaAutorizacion", formatear_fecha(d["fecha_autorizacion"]))
    _hijo(rec, ns, "TieneCentroPadres", _booleano(d.get("tiene_centro_padres")))
    _hijo(rec, ns, "TienePersonalidadJuridica", _booleano(d.get("tiene_personalidad_juridica")))
    _hijo(rec, ns, "NumeroGruposDiferenciales", d.get("numero_grupos_diferenciales", 0))
    for etiqueta, clave in (
        ("HorarioInicioManana", "inicio_manana"), ("HorarioTerminoManana", "termino_manana"),
        ("HorarioInicioTarde", "inicio_tarde"), ("HorarioTerminoTarde", "termino_tarde"),
        ("HorarioInicioMananaTarde", "inicio_manana_tarde"), ("HorarioTerminoMananaTarde", "termino_manana_tarde"),
        ("HorarioInicioVespertino", "inicio_vespertino"), ("HorarioTerminoVespertino", "termino_vespertino"),
    ):
        _hijo(rec, ns, etiqueta, formatear_hora(d.get(clave)))
    _hijo(op, ns, "Semilla", semilla)
    return _serializar(raiz)


def construir_curso(d: dict, semilla: str, ns: str = NS_DIDO_DEFECTO) -> bytes:
    """addCurso. d: anio, rbd, cod_tipo_ensenanza, cod_grado, letra, run_profesor_jefe ((numero, dv) o None),
    curso_combinado, numero_curso_combinado, cod_tipo_jornada (1..4) y, opcionales (TP): cod_sector_economico,
    cod_especialidad, cod_alternativa_desarrollo, tiene_infraestructura_especialidad."""
    raiz, op = _sobre(ns, "EntradaAddCursoSige")
    rec = _hijo(op, ns, "RecordCursoSige")
    pk = _hijo(rec, ns, "PKCursoSige")
    _hijo(pk, ns, "AnioEscolar", d["anio"])
    _hijo(pk, ns, "RBD", d["rbd"])
    _hijo(pk, ns, "CodigoTipoEnsenanza", d["cod_tipo_ensenanza"])
    _hijo(pk, ns, "CodigoGrado", d["cod_grado"])
    _hijo(pk, ns, "LetraCurso", d["letra"])
    if d.get("run_profesor_jefe"):
        _run(rec, ns, d["run_profesor_jefe"])
    _hijo(rec, ns, "CursoCombinado", _booleano(d.get("curso_combinado")))
    _hijo(rec, ns, "NumeroCursoCombinado", d.get("numero_curso_combinado", 0))
    _hijo(rec, ns, "CodigoTipoJornada", d["cod_tipo_jornada"])
    if d.get("cod_sector_economico") is not None:
        _hijo(rec, ns, "CodigoSectorEconomico", d["cod_sector_economico"])
    if d.get("cod_especialidad") is not None:
        _hijo(rec, ns, "CodigoEspecialidad", d["cod_especialidad"])
    if d.get("cod_alternativa_desarrollo") is not None:
        _hijo(rec, ns, "CodigoAlternativaDesarrolloCurricular", d["cod_alternativa_desarrollo"])
    if d.get("tiene_infraestructura_especialidad") is not None:
        _hijo(rec, ns, "TieneInfraestructuraEspecialidad", _booleano(d["tiene_infraestructura_especialidad"]))
    _hijo(op, ns, "Semilla", semilla)
    return _serializar(raiz)


def construir_asistencia(anio: int, rbd, cod_tipo_ensenanza: int, cod_grado: int, fecha: date,
                         cursos: Iterable[dict], semilla: str, ns: str = NS_DIDO_DEFECTO) -> bytes:
    """addAsistencia. cursos: [{letra, presentes: [(numero, dv)], ausentes: [(numero, dv)]}]."""
    raiz, op = _sobre(ns, "EntradaAddAsistenciaSige")
    rec = _hijo(op, ns, "RecordAsistenciaSige")
    _hijo(rec, ns, "AnioEscolar", anio)
    _hijo(rec, ns, "RBD", rbd)
    _hijo(rec, ns, "CodigoTipoEnsenanza", cod_tipo_ensenanza)
    _hijo(rec, ns, "CodigoGrado", cod_grado)
    _hijo(rec, ns, "FechaAsistencia", formatear_fecha(fecha))
    el_cursos = _hijo(rec, ns, "Cursos")
    for c in cursos:
        el_curso = _hijo(el_cursos, ns, "Curso")
        _hijo(el_curso, ns, "LetraCurso", c["letra"])
        pres = _hijo(el_curso, ns, "Presentes")
        for r in c.get("presentes", []):
            _run(pres, ns, r)
        aus = _hijo(el_curso, ns, "Ausentes")
        for r in c.get("ausentes", []):
            _run(aus, ns, r)
    _hijo(op, ns, "Semilla", semilla)
    return _serializar(raiz)


def construir_reporte_asistencia(rbd, codigo_envio: str, semilla: str, ns: str = NS_DIDO_DEFECTO) -> bytes:
    """getReporteEnvioAsistencia."""
    raiz, op = _sobre(ns, "EntradaGetReporteEnvioAsistenciaSige")
    _hijo(op, ns, "RBD", rbd)
    _hijo(op, ns, "CodigoEnvioAsistencia", codigo_envio)
    _hijo(op, ns, "Semilla", semilla)
    return _serializar(raiz)
