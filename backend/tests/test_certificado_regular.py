"""Certificado de alumno regular: regla de inicio de clases, RBD, sello, logo E02 arriba y envio por correo."""
from datetime import date

import pytest

import reglas_certificado_regular as r
from services import certificado_regular_service as srv
from services import documento_service, pdf_institucional as inst

pymupdf = pytest.importorskip("pymupdf")
from services.pdf_service import generar_certificado_pdf  # noqa: E402

INICIO_2027 = date(2027, 3, 3)


# ------------------------------------------------------------------ regla pura
def test_antes_del_inicio_emite_certificado_de_matricula():
    ev = r.evaluar(2027, date(2027, 2, 10), INICIO_2027)
    assert ev["variante"] == r.VARIANTE_ANTICIPADA and ev["habilitado_desde"] == INICIO_2027
    assert ev["fuente"] == r.FUENTE_CALENDARIO and ev["aviso"] is None


def test_desde_el_inicio_es_alumno_regular():
    assert r.evaluar(2027, INICIO_2027, INICIO_2027)["variante"] == r.VARIANTE_REGULAR
    assert r.evaluar(2027, date(2027, 6, 1), INICIO_2027)["variante"] == r.VARIANTE_REGULAR


def test_politica_bloquear_antes_del_inicio():
    ev = r.evaluar(2027, date(2027, 2, 10), INICIO_2027, None, r.ANTES_BLOQUEAR)
    assert ev["variante"] == r.VARIANTE_BLOQUEADA and "03/03/2027" in ev["mensaje"]


def test_fecha_del_colegio_manda_sobre_el_calendario():
    ev = r.evaluar(2027, date(2027, 3, 5), INICIO_2027, date(2027, 3, 10))
    assert ev["variante"] == r.VARIANTE_ANTICIPADA and ev["fuente"] == r.FUENTE_CONFIG
    assert r.evaluar(2027, date(2027, 3, 10), INICIO_2027, date(2027, 3, 10))["variante"] == r.VARIANTE_REGULAR


def test_anio_anterior_siempre_regular():
    assert r.evaluar(2026, date(2027, 1, 5), None, None, r.ANTES_BLOQUEAR)["variante"] == r.VARIANTE_REGULAR


def test_sin_calendario_anio_futuro_es_anticipado_con_aviso_y_anio_en_curso_regular_con_aviso():
    fut = r.evaluar(2027, date(2026, 12, 5), None)
    assert fut["variante"] == r.VARIANTE_ANTICIPADA and fut["aviso"]
    cur = r.evaluar(2026, date(2026, 12, 5), None)
    assert cur["variante"] == r.VARIANTE_REGULAR and cur["aviso"]


def test_politica_invalida_se_trata_como_certificado_de_matricula_y_validar_rechaza():
    assert r.evaluar(2027, date(2027, 2, 1), INICIO_2027, None, "otra")["variante"] == r.VARIANTE_ANTICIPADA
    with pytest.raises(ValueError):
        r.validar_politica("otra")


# ------------------------------------------------------------------ aplicar_regla (sin BD)
class _Cur:
    def close(self): pass


class _Conn:
    def cursor(self): return _Cur()
    def close(self): pass


def _evaluacion(variante, desde=INICIO_2027, auto=None):
    return {"variante": variante, "habilitado_desde": desde, "fuente": "calendario", "aviso": None, "mensaje": "m",
            "inicio_clases_calendario": desde,
            "config": {"configurado": False, "fecha_habilitacion": None, "antes_de_inicio": r.ANTES_CERTIFICADO_MATRICULA,
                       "envio_automatico": auto}}


def _parchear(monkeypatch, ev):
    monkeypatch.setattr(srv, "get_db_connection", lambda: _Conn())
    monkeypatch.setattr(srv, "evaluar_en_cursor", lambda cur, e, a, h=None: ev)


def test_aplicar_regla_marca_variante_anticipada(monkeypatch):
    _parchear(monkeypatch, _evaluacion(r.VARIANTE_ANTICIPADA))
    datos = {"id_establecimiento": 17, "anio": 2027}
    srv.aplicar_regla(datos, "MATRICULA")
    assert datos["certificado_variante"] == r.VARIANTE_ANTICIPADA and datos["alumno_regular_desde"] == "03/03/2027"


def test_aplicar_regla_bloqueado_responde_409(monkeypatch):
    from fastapi import HTTPException
    _parchear(monkeypatch, _evaluacion(r.VARIANTE_BLOQUEADA))
    with pytest.raises(HTTPException) as e:
        srv.aplicar_regla({"id_establecimiento": 17, "anio": 2027}, "MATRICULA")
    assert e.value.status_code == 409


def test_aplicar_regla_no_afecta_otros_tipos(monkeypatch):
    _parchear(monkeypatch, _evaluacion(r.VARIANTE_BLOQUEADA))
    datos = {"id_establecimiento": 17, "anio": 2027}
    assert srv.aplicar_regla(datos, "RETIRO") is None and "certificado_variante" not in datos


# ------------------------------------------------------------------ envio
def test_envio_automatico_apagado_por_defecto():
    assert srv.envio_automatico_efectivo({"envio_automatico": None}) is False
    assert srv.envio_automatico_efectivo({"envio_automatico": True}) is True
    assert srv.envio_automatico_efectivo({"envio_automatico": False}) is False


def test_normalizar_destinatarios_titular_otro_correo_y_automatico():
    assert srv.normalizar_destinatarios(["otro@x.cl"], "titular@x.cl", False) == ["otro@x.cl"]
    assert srv.normalizar_destinatarios(["otro@x.cl"], "titular@x.cl", True) == ["otro@x.cl", "titular@x.cl"]
    assert srv.normalizar_destinatarios([], "titular@x.cl", True) == ["titular@x.cl"]
    assert srv.normalizar_destinatarios(["A@x.cl", "a@X.cl"], None, False) == ["A@x.cl"]
    assert srv.normalizar_destinatarios([], "Sin registro", True) == []


def test_normalizar_destinatarios_invalido_422():
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as e:
        srv.normalizar_destinatarios(["no-es-correo"])
    assert e.value.status_code == 422


class _Tareas:
    def __init__(self): self.lista = []
    def add_task(self, fn, *a, **k): self.lista.append((fn, a, k))


def _datos_bd():
    return {"id_matricula": 5, "id_establecimiento": 17, "anio": 2027, "rut": "1-9", "nombre_completo": "Ana Perez",
            "nombre_colegio": "Liceo X", "rbd_colegio": "1520", "correo_apoderado": "titular@x.cl", "curso": "1 Medio A",
            "domicilio": "d", "nombre_apoderado": "n", "rut_apoderado": "r"}


def _parchear_emision(monkeypatch, auto):
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: _datos_bd())
    monkeypatch.setattr(srv, "aplicar_regla", lambda d, t, h=None: {"envio_automatico": auto})
    monkeypatch.setattr(srv, "ya_enviado_hoy", lambda *a: False)
    monkeypatch.setattr(documento_service.verificacion_publica_service, "registrar_certificado", lambda *a: "RGM-AAAA-BBBB-CCCC")


def test_emitir_a_otro_correo_sin_automatico_no_agrega_titular(monkeypatch):
    _parchear_emision(monkeypatch, False)
    t = _Tareas()
    out = documento_service.emitir_documento_service(5, "MATRICULA", ["otro@x.cl"], t, {"id_usuario": 1})
    assert out["destinatarios"] == ["otro@x.cl"] and len(t.lista) == 1


def test_emitir_sin_destinatarios_y_sin_automatico_422(monkeypatch):
    from fastapi import HTTPException
    _parchear_emision(monkeypatch, False)
    with pytest.raises(HTTPException) as e:
        documento_service.emitir_documento_service(5, "MATRICULA", [], _Tareas(), {})
    assert e.value.status_code == 422


def test_emitir_con_automatico_envia_al_titular_aunque_no_se_indique(monkeypatch):
    _parchear_emision(monkeypatch, True)
    t = _Tareas()
    out = documento_service.emitir_documento_service(5, "MATRICULA", [], t, {"id_usuario": 1})
    assert out["destinatarios"] == ["titular@x.cl"]
    fn, args, _ = t.lista[0]
    assert fn is srv.enviar_y_registrar and args[-1] is True  # automatico


def test_emitir_automatico_no_duplica_envio_del_dia(monkeypatch):
    _parchear_emision(monkeypatch, True)
    monkeypatch.setattr(srv, "ya_enviado_hoy", lambda *a: True)
    t = _Tareas()
    out = documento_service.emitir_documento_service(5, "MATRICULA", [], t, {})
    assert out["destinatarios"] == [] and t.lista == []


def test_enviar_y_registrar_deja_bitacora_con_destino_y_usuario(monkeypatch):
    registros = []
    monkeypatch.setattr("services.email_service.enviar_certificado_matricula", lambda *a: (True, "ok"))
    monkeypatch.setattr("services.auditoria_exportacion_service.registrar_exportacion",
                        lambda *a: registros.append(a))
    usuario = {"id_usuario": 9, "sub": "dir@slepvalparaiso.cl"}
    srv.enviar_y_registrar(_datos_bd(), "MATRICULA", ["Titular@x.cl"], b"%PDF", "Certificado de matrícula", "RGM-1", usuario, False)
    u, tipo, formato, id_est, filtros, cantidad = registros[0]
    assert u is usuario and tipo == "envio_certificado" and formato == "correo" and id_est == 17
    assert filtros["destinatarios"] == ["titular@x.cl"] and filtros["resultado"] == "enviado" and cantidad == 1


def test_correo_html_con_logo_adjunto_y_sin_datos_de_salud(monkeypatch):
    from services import email_service
    enviados = []
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "a@b.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "x")
    monkeypatch.setattr(email_service.correo_limitador, "enviar", lambda msg, urgente=False: enviados.append(msg))
    ok, _ = email_service.enviar_certificado_matricula(["t@x.cl"], b"%PDF-1.4", "Certificado de matrícula", _datos_bd(), "RGM-AAAA-BBBB-CCCC")
    assert ok
    msg = enviados[0]
    html = msg.get_body(("html",)).get_content()
    assert "RGM-AAAA-BBBB-CCCC" in html and "RBD 1520" in html and "salud" not in html.lower()
    nombres = [p.get_filename() for p in msg.iter_attachments()]
    assert any(n and n.endswith(".pdf") for n in nombres)


# ------------------------------------------------------------------ PDF
DATOS = dict(anio=2027, nombre_colegio="Liceo Bicentenario Marítimo (RBD 1520)", nombre_completo="Ana Pérez Soto",
             rut="12.345.678-5", curso="1° Medio A", domicilio="Calle Falsa 123", nombre_apoderado="Luisa Soto",
             rut_apoderado="9.876.543-2", fecha_nacimiento="2010-05-01", telefono_apoderado="1", correo_apoderado="a@b.cl",
             rbd_colegio="1520")


def _texto(datos, tipo="MATRICULA"):
    buf, _ = generar_certificado_pdf(datos, tipo, "RGM-ABCD-EFGH-JKMN")
    doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    return doc, " ".join(doc[0].get_text().split())


def test_rbd_en_titulo_cuerpo_y_firma():
    _, t = _texto(DATOS)
    assert t.count("RBD 1520") >= 4  # titulo, cuerpo, ficha y bloque de firma
    assert "LICEO BICENTENARIO MARÍTIMO · RBD 1520" in t
    assert "Dirección - Liceo Bicentenario Marítimo · RBD 1520" in t  # recuadro de firma electrónica


def test_variante_anticipada_no_dice_alumno_regular():
    datos = dict(DATOS, certificado_variante=r.VARIANTE_ANTICIPADA, alumno_regular_desde="03/03/2027")
    _, t = _texto(datos)
    assert "Alumno (a) Regular" not in t and "matriculado (a) para el año escolar 2027" in t and "03/03/2027" in t
    _, t2 = _texto(DATOS)
    assert "Alumno (a) Regular" in t2


def test_sello_logo_e02_arriba_a_la_derecha_y_sin_texto_duplicado():
    doc, t = _texto(DATOS)
    assert "SERVICIO LOCAL DE EDUCACIÓN PÚBLICA VALPARAÍSO" not in t and "Gobierno de Chile" not in t
    infos = doc[0].get_image_info()
    assert len(infos) == 3
    ancho, alto = doc[0].rect.width, doc[0].rect.height
    e02 = [i for i in infos if i["width"] == 3862][0]["bbox"]
    assert e02[0] > ancho / 2 and e02[3] < alto * 0.2  # arriba a la derecha
    sello = [i for i in infos if i["width"] == 600][0]["bbox"]
    assert abs((sello[0] + sello[2]) / 2 - ancho / 2) < 2  # centrado sobre "Dirección"
    assert 85 < sello[2] - sello[0] < 100  # unos 3,3 cm
    # el sello queda sobre el texto "Dirección", sin taparlo
    direccion = sorted(doc[0].search_for("Dirección"), key=lambda rect: rect.y0)[0]
    assert sello[3] <= direccion.y0 + 12


def test_actas_y_memorandum_llevan_sello_y_rbd():
    from produccion.generar_muestras_documentos import generar
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as carpeta:
        for ruta in generar(carpeta):
            if ruta.endswith("certificado.pdf"):
                continue
            with open(ruta, "rb") as f:
                doc = pymupdf.open(stream=f.read(), filetype="pdf")
            assert len(doc) == 1
            assert any(i["width"] == 600 for i in doc[0].get_image_info())
            assert "RBD 1520" in " ".join(doc[0].get_text().split())


def test_huella_cambia_con_la_variante_y_no_cambia_sin_ella():
    base = inst.huella_datos(DATOS, "MATRICULA", "RGM-1")
    assert base == inst.huella_datos(dict(DATOS), "MATRICULA", "RGM-1")
    assert base != inst.huella_datos(dict(DATOS, certificado_variante=r.VARIANTE_ANTICIPADA), "MATRICULA", "RGM-1")


# ------------------------------------------------------------------ correo del titular para el modal
def test_correo_titular_endpoint(monkeypatch):
    from routers import certificado_regular as rt
    from services import matricula_service
    monkeypatch.setattr(matricula_service, "verificar_acceso_matricula_db", lambda i, u: None)
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: {"correo_apoderado": " dfalconquiroz@yahoo.es "})
    assert rt.correo_titular(1, {"rol": "Colegio"}) == {"correo_titular": "dfalconquiroz@yahoo.es"}
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: {"correo_apoderado": "Sin registro"})
    assert rt.correo_titular(1, {"rol": "Colegio"}) == {"correo_titular": None}
