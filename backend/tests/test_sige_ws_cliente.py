"""Cliente SOAP SIGE: builders, parsers, semilla, reintentos y secretos. Sin red ni BD (transporte simulado)."""
import logging
from datetime import date

import pytest
import requests
from lxml import etree

import config
from services.sige_ws import cliente as cliente_mod
from services.sige_ws import codigos, xml_builders as xb, xml_parsers as xp
from services.sige_ws.cliente import SigeClient, SigeConfig
from services.sige_ws.errores import (
    SigeHttp, SigeNoConfigurado, SigeRed, SigeRespuestaInvalida, SigeSemillaCaducada,
)
import sige_fixtures as fx

TOKEN = "token-secreto-7nhlsCABKjtu"
NS = {"s": xb.NS_SOAP, "sch": xb.NS_DIDO_DEFECTO, "fs": xb.NS_FS_DEFECTO}


def cfg(**kw):
    base = dict(cliente_id="93", convenio_id="188", convenio_token=TOKEN, urls=tuple(
        (s, f"http://prueba.invalid/{s}") for s in cliente_mod.SERVICIOS))
    base.update(kw)
    return SigeConfig(**base)


class Respuesta:
    def __init__(self, contenido=b"", estado=200):
        self.content, self.status_code = contenido, estado


class SesionFalsa:
    """Responde en orden lo que se le encole (bytes, Respuesta o excepción) y registra cada POST."""
    def __init__(self, *respuestas):
        self.cola = list(respuestas)
        self.llamadas = []

    def post(self, url, data=None, headers=None, timeout=None):
        self.llamadas.append({"url": url, "data": data, "headers": headers, "timeout": timeout})
        r = self.cola.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, Respuesta) else Respuesta(r)


def cliente(*respuestas, **kw):
    sesion = SesionFalsa(*respuestas)
    c = SigeClient(cfg(**kw), session=sesion, sleep=lambda s: None)
    return c, sesion


def raiz(xml: bytes):
    return etree.fromstring(xml)


# ------------------------------------------------------------------ builders (nombres según el PDF)
def test_semilla_usa_los_elementos_del_pdf():
    r = raiz(xb.construir_semilla(93, 188, "tok"))
    op = r.find("s:Body/fs:EntradaSemillaServicios", NS)
    assert [etree.QName(h).localname for h in op] == ["ClienteId", "ConvenioId", "ConvenioToken"]
    assert [h.text for h in op] == ["93", "188", "tok"]


def test_valida_alumno_estructura_del_pdf():
    r = raiz(xb.construir_valida_alumno((20167845, "5"), "JISSELA ANGELICA", "ARIAS", "ARAYA", "SEM"))
    op = r.find("s:Body/fs:EntradaValidaAlumnoSige", NS)
    assert [etree.QName(h).localname for h in op] == ["Run", "Nombres", "ApellidoPaterno", "ApellidoMaterno", "Semilla"]
    assert op.find("fs:Run/fs:numero", NS).text == "20167845" and op.find("fs:Run/fs:dv", NS).text == "5"


def test_tipo_ensenanza_estructura_del_pdf():
    r = raiz(xb.construir_tipo_ensenanza({
        "anio": 2017, "rbd": 13496, "cod_tipo_ensenanza": 510, "numero_autorizacion": 100,
        "fecha_autorizacion": date(2017, 3, 10), "tiene_centro_padres": True, "tiene_personalidad_juridica": False,
        "numero_grupos_diferenciales": 0, "inicio_manana": "08:30:00", "termino_manana": "13:00:00",
    }, "SEM"))
    rec = r.find("s:Body/sch:EntradaAddTipoEnsenanzaSige/sch:RecordTipoEnsenanzaSige", NS)
    nombres = [etree.QName(h).localname for h in rec]
    assert nombres[:2] == ["PKTipoEnsenanzaSige", "EstadoTipoEnsenanza"] and "HorarioTerminoVespertino" in nombres
    assert rec.find("sch:FechaAutorizacion", NS).text == "2017-03-10"
    assert rec.find("sch:TieneCentroPadres", NS).text == "true" and rec.find("sch:TienePersonalidadJuridica", NS).text == "false"
    assert rec.find("sch:HorarioInicioManana", NS).text == "08:30:00"
    assert rec.find("sch:HorarioInicioTarde", NS).text == "00:00:00"
    assert rec.find("sch:PKTipoEnsenanzaSige/sch:RBD", NS).text == "13496"


def test_curso_opcionales_tp_solo_si_vienen():
    base = {"anio": 2017, "rbd": 13497, "cod_tipo_ensenanza": 510, "cod_grado": 1, "letra": "A",
            "run_profesor_jefe": (5910397, "0"), "cod_tipo_jornada": 1}
    sin_tp = raiz(xb.construir_curso(base, "S")).find("s:Body/sch:EntradaAddCursoSige/sch:RecordCursoSige", NS)
    assert sin_tp.find("sch:CodigoSectorEconomico", NS) is None and sin_tp.find("sch:Run/sch:numero", NS).text == "5910397"
    assert sin_tp.find("sch:CursoCombinado", NS).text == "false"
    con_tp = raiz(xb.construir_curso({**base, "cod_sector_economico": 410, "cod_alternativa_desarrollo": 1,
                                      "tiene_infraestructura_especialidad": False}, "S"))
    rec = con_tp.find("s:Body/sch:EntradaAddCursoSige/sch:RecordCursoSige", NS)
    assert rec.find("sch:CodigoSectorEconomico", NS).text == "410"
    assert rec.find("sch:TieneInfraestructuraEspecialidad", NS).text == "false"


def test_asistencia_estructura_del_pdf():
    cursos = [{"letra": "A", "presentes": [(20167845, "5"), (20399212, "2")], "ausentes": [(20005701, "5"), (19139111, "K")]}]
    r = raiz(xb.construir_asistencia(2017, 13497, 310, 4, date(2017, 5, 22), cursos, "SEM"))
    rec = r.find("s:Body/sch:EntradaAddAsistenciaSige/sch:RecordAsistenciaSige", NS)
    assert [etree.QName(h).localname for h in rec] == [
        "AnioEscolar", "RBD", "CodigoTipoEnsenanza", "CodigoGrado", "FechaAsistencia", "Cursos"]
    curso = rec.find("sch:Cursos/sch:Curso", NS)
    assert curso.find("sch:LetraCurso", NS).text == "A"
    assert len(curso.findall("sch:Presentes/sch:Run", NS)) == 2 and len(curso.findall("sch:Ausentes/sch:Run", NS)) == 2
    assert curso.findall("sch:Ausentes/sch:Run/sch:dv", NS)[1].text == "K"
    assert r.find("s:Body/sch:EntradaAddAsistenciaSige/sch:Semilla", NS).text == "SEM"


def test_reporte_estructura_del_pdf():
    r = raiz(xb.construir_reporte_asistencia(13497, "20170529175153307727000000", "SEM"))
    op = r.find("s:Body/sch:EntradaGetReporteEnvioAsistenciaSige", NS)
    assert [etree.QName(h).localname for h in op] == ["RBD", "CodigoEnvioAsistencia", "Semilla"]


def test_formato_de_fecha_fijado():
    """El PDF imprime YYYY-MM-DD sin hora; el formato vive en una sola función."""
    assert xb.formatear_fecha(date(2017, 5, 22)) == "2017-05-22"
    assert xb.formatear_fecha(date(2027, 3, 1)) == "2027-03-01"


def test_valores_con_caracteres_xml_se_escapan():
    xml = xb.construir_valida_alumno((1234567, "4"), "A & B <script>", "O'Higgins \"X\"", "<>&", "S")
    assert b"<script>" not in xml and b"&amp;" in xml
    op = raiz(xml).find("s:Body/fs:EntradaValidaAlumnoSige", NS)
    assert op.find("fs:Nombres", NS).text == "A & B <script>"
    assert op.find("fs:ApellidoMaterno", NS).text == "<>&"


def test_namespaces_configurables():
    xml = xb.construir_semilla(1, 2, "t", ns="http://nuevo.example/ns/")
    assert raiz(xml).find("s:Body/{http://nuevo.example/ns/}EntradaSemillaServicios", NS) is not None


def test_partir_run_acepta_run_y_rechaza_ipe_e_invalidos():
    assert xb.partir_run("12.345.678-5") == (12345678, "5")
    assert xb.partir_run("12345678-5") == (12345678, "5")
    assert xb.partir_run("19.139.111-k") == (19139111, "K")
    assert xb.partir_run("100123456789") is None      # IPE
    assert xb.partir_run("12345678-0") is None        # DV incorrecto
    assert xb.partir_run("") is None and xb.partir_run(None) is None


# ------------------------------------------------------------------ parsers
def test_parsear_semilla_del_ejemplo():
    r = xp.parsear_semilla(fx.semilla())
    assert r.valor == fx.SEMILLA and fx.SEMILLA not in repr(r)


def test_parsear_valida_alumno_todos_los_codigos_con_glosa():
    for c in range(1, 8):
        r = xp.parsear_valida_alumno(fx.valida_alumno(c))
        assert r.codigo == c and r.glosa
    assert xp.parsear_valida_alumno(fx.valida_alumno(2)).glosa.startswith("El RUN tiene ficha SIGE, pero")


def test_codigo_de_negocio_2_no_lanza():
    r = xp.parsear_valida_alumno(fx.valida_alumno(2))
    assert r.codigo == codigos.ExisteFichaAlumno.IDENTIFICACION_NO_CORRESPONDE
    op = xp.parsear_operacion(fx.asistencia(2, mensajes=["Alumno no pertenece al curso"]), "CodigoRespuestaAsistencia")
    assert op.codigo == 2 and op.mensajes == ["Alumno no pertenece al curso"]


def test_parsear_asistencia_con_codigo_de_envio_del_ejemplo():
    r = xp.parsear_operacion(fx.asistencia(1), "CodigoRespuestaAsistencia")
    assert r.codigo == 1 and r.codigo_envio == "20170529175153307727000000"


def test_parsear_reporte_y_tablas():
    assert xp.parsear_reporte(fx.reporte(9)).codigo == 9
    assert codigos.glosa("reporte", 4) == "La asistencia aún no ha sido procesada."
    assert "desconocido" in codigos.glosa("reporte", 99)
    assert len(codigos.EstadoReporteAsistencia) == 10 and len(codigos.RespuestaOperacion) == 7


@pytest.mark.parametrize("xml", [b"", b"   ", fx.XML_ROTO, fx.FAULT, fx.XML_CON_ENTIDAD, b"<a/>"])
def test_xml_malformado_o_ajeno_lanza_respuesta_invalida(xml):
    with pytest.raises(SigeRespuestaInvalida):
        xp.parsear_valida_alumno(xml)


def test_entidades_externas_no_se_resuelven():
    with pytest.raises(SigeRespuestaInvalida) as e:
        xp.parsear_valida_alumno(fx.XML_CON_ENTIDAD)
    assert "passwd" not in str(e.value)


def test_semilla_vacia_es_invalida():
    vacio = fx.semilla("")
    with pytest.raises(SigeRespuestaInvalida):
        xp.parsear_semilla(vacio)


# ------------------------------------------------------------------ cliente: semilla
def test_sin_credenciales_no_se_puede_construir():
    with pytest.raises(SigeNoConfigurado):
        SigeClient(SigeConfig())
    assert not SigeConfig().configurado


def test_semilla_en_cache_entre_dos_llamadas():
    c, s = cliente(fx.semilla(), fx.valida_alumno(1), fx.valida_alumno(4))
    assert c.valida_alumno((12345678, "5"), "A", "B", "C").codigo == 1
    assert c.valida_alumno((12345678, "5"), "A", "B", "C").codigo == 4
    assert [x["url"].rsplit("/", 1)[1] for x in s.llamadas] == ["semilla", "valida_alumno", "valida_alumno"]


def test_semilla_caducada_codigo_6_renueva_una_vez_y_repite():
    c, s = cliente(fx.semilla(fx.SEMILLA), fx.valida_alumno(6), fx.semilla(fx.SEMILLA_2), fx.valida_alumno(1))
    assert c.valida_alumno((12345678, "5"), "A", "B", "C").codigo == 1
    assert [x["url"].rsplit("/", 1)[1] for x in s.llamadas] == ["semilla", "valida_alumno", "semilla", "valida_alumno"]
    assert fx.SEMILLA_2.encode() in s.llamadas[3]["data"] and fx.SEMILLA.encode() in s.llamadas[1]["data"]


def test_doble_codigo_6_lanza_semilla_caducada():
    c, _ = cliente(fx.semilla(), fx.valida_alumno(6), fx.semilla(fx.SEMILLA_2), fx.valida_alumno(6))
    with pytest.raises(SigeSemillaCaducada):
        c.valida_alumno((12345678, "5"), "A", "B", "C")


def test_curso_con_semilla_caducada_usa_el_codigo_6_de_su_tabla():
    c, s = cliente(fx.semilla(), fx.curso(6), fx.semilla(fx.SEMILLA_2), fx.curso(1))
    datos = {"anio": 2027, "rbd": "1520", "cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A",
             "run_profesor_jefe": (5910397, "0"), "cod_tipo_jornada": 1}
    assert c.add_curso(datos).codigo == 1


def test_reporte_con_semilla_caducada_codigo_9():
    c, _ = cliente(fx.semilla(), fx.reporte(9), fx.semilla(fx.SEMILLA_2), fx.reporte(1))
    assert c.reporte_asistencia("1520", "123").codigo == 1


def test_asistencia_negocio_2_se_devuelve_sin_renovar():
    c, s = cliente(fx.semilla(), fx.asistencia(2, mensajes=["x"]))
    r = c.add_asistencia(2027, "1520", 310, 1, date(2027, 4, 5), [{"letra": "A", "presentes": [(12345678, "5")], "ausentes": []}])
    assert r.codigo == 2 and len(s.llamadas) == 2


def test_probar_semilla():
    c, _ = cliente(fx.semilla())
    assert c.probar_semilla() is True


# ------------------------------------------------------------------ red y reintentos
def test_timeout_reintenta_hasta_el_limite_y_lanza_sigered():
    c, s = cliente(requests.Timeout("t"), requests.Timeout("t"), requests.Timeout("t"))
    with pytest.raises(SigeRed):
        c.probar_semilla()
    assert len(s.llamadas) == 1 + cliente_mod.REINTENTOS_MAX


def test_error_de_conexion_se_recupera_en_el_reintento():
    c, s = cliente(requests.ConnectionError("x"), fx.semilla())
    assert c.probar_semilla() is True and len(s.llamadas) == 2


def test_http_5xx_reintenta_y_luego_sigehttp():
    c, s = cliente(Respuesta(b"", 503), Respuesta(b"", 502), Respuesta(b"", 500))
    with pytest.raises(SigeHttp) as e:
        c.probar_semilla()
    assert e.value.estado == 500 and len(s.llamadas) == 3


def test_http_4xx_no_reintenta():
    c, s = cliente(Respuesta(b"", 401))
    with pytest.raises(SigeHttp):
        c.probar_semilla()
    assert len(s.llamadas) == 1


def test_timeout_configurado_se_pasa_a_requests():
    c, s = cliente(fx.semilla(), timeout_s=7.0)
    c.probar_semilla()
    assert s.llamadas[0]["timeout"] == (7.0, 7.0)


# ------------------------------------------------------------------ secretos
def test_ningun_secreto_en_errores_ni_logs(caplog):
    caplog.set_level(logging.DEBUG)
    errores = []
    for resp in ([requests.Timeout(TOKEN)] * 3, [Respuesta(TOKEN.encode(), 500)] * 3, [Respuesta(TOKEN.encode(), 400)],
                 [Respuesta(fx.FAULT.replace(b"boom", TOKEN.encode()))]):
        c, _ = cliente(*resp)
        with pytest.raises(Exception) as e:
            c.probar_semilla()
        errores.append(str(e.value) + repr(e.value))
    assert all(TOKEN not in t for t in errores)
    assert TOKEN not in caplog.text and fx.SEMILLA not in caplog.text
    assert TOKEN not in repr(cfg())


def test_la_semilla_no_aparece_en_logs_tras_una_operacion(caplog):
    caplog.set_level(logging.DEBUG)
    c, _ = cliente(fx.semilla(), fx.valida_alumno(1))
    c.valida_alumno((12345678, "5"), "A", "B", "C")
    assert fx.SEMILLA not in caplog.text and TOKEN not in caplog.text


# ------------------------------------------------------------------ configuración
VARIABLES = ["SIGE_WS_AMBIENTE", "SIGE_WS_CLIENTE_ID", "SIGE_WS_CONVENIO_ID", "SIGE_WS_CONVENIO_TOKEN",
             "SIGE_WS_URL_SEMILLA", "SIGE_WS_URL_VALIDA_ALUMNO", "SIGE_WS_URL_TIPO_ENSENANZA", "SIGE_WS_URL_CURSO",
             "SIGE_WS_URL_ASISTENCIA", "SIGE_WS_URL_REPORTE_ASISTENCIA", "SIGE_WS_NS_FS", "SIGE_WS_NS_DIDO"]


@pytest.fixture
def entorno_limpio(monkeypatch):
    for v in VARIABLES:
        monkeypatch.setattr(config, v, "" if v != "SIGE_WS_AMBIENTE" else "certificacion", raising=False)
    return monkeypatch


def test_certificacion_usa_las_urls_del_pdf_pero_exige_credenciales(entorno_limpio):
    c = cliente_mod.cargar_config()
    assert c.url("semilla") == "http://certificacion.mineduc.cl/semilla"
    assert c.url("reporte_asistencia") == "http://certificacion.mineduc.cl/asistencia"
    assert not c.configurado and "SIGE_WS_CONVENIO_TOKEN" in c.faltantes()
    assert not cliente_mod.sige_configurado()
    with pytest.raises(SigeNoConfigurado):
        cliente_mod.obtener_cliente()


def test_con_credenciales_queda_configurado(entorno_limpio):
    entorno_limpio.setattr(config, "SIGE_WS_CLIENTE_ID", "93")
    entorno_limpio.setattr(config, "SIGE_WS_CONVENIO_ID", "188")
    entorno_limpio.setattr(config, "SIGE_WS_CONVENIO_TOKEN", "x")
    assert cliente_mod.sige_configurado()
    assert cliente_mod.obtener_cliente() is cliente_mod.obtener_cliente()  # misma instancia: conserva la semilla


def test_produccion_sin_urls_no_esta_configurada(entorno_limpio):
    entorno_limpio.setattr(config, "SIGE_WS_AMBIENTE", "produccion")
    for v, x in (("SIGE_WS_CLIENTE_ID", "93"), ("SIGE_WS_CONVENIO_ID", "188"), ("SIGE_WS_CONVENIO_TOKEN", "x")):
        entorno_limpio.setattr(config, v, x)
    assert not cliente_mod.sige_configurado()
    entorno_limpio.setattr(config, "SIGE_WS_URL_SEMILLA", "https://s.example/semilla")
    for sv in ("VALIDA_ALUMNO", "TIPO_ENSENANZA", "CURSO", "ASISTENCIA", "REPORTE_ASISTENCIA"):
        entorno_limpio.setattr(config, f"SIGE_WS_URL_{sv}", f"https://s.example/{sv.lower()}")
    assert cliente_mod.sige_configurado()


def test_ambiente_invalido_no_configurado(entorno_limpio):
    entorno_limpio.setattr(config, "SIGE_WS_AMBIENTE", "otro")
    assert "SIGE_WS_AMBIENTE" in cliente_mod.cargar_config().faltantes()
