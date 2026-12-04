"""Distribucion de memorandum: sensible solo interno y sin adjunto, no sensible con PDF adjunto, y todo correo
sale por correo_limitador (simulado: no se envia nada real)."""
import pytest
from fastapi import HTTPException

from fake_documental import mundo, usuario  # noqa: F401  (fixture)
from services import correo_limitador, email_service
from services import documento_gestion_service as svc

DIRECTOR = usuario(1, "Colegio")
JEFE = usuario(2, "Docente_Jefe")
MATRICULADOR = usuario(3, "Matriculador")

EXTERNO = {"correo": "Externo@Dominio.cl", "nombre": "Proveedor", "tipo": "para"}
INTERNO = {"id_usuario": 3, "tipo": "para"}


@pytest.fixture
def correos(monkeypatch):
    enviados = []
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "clave")
    monkeypatch.setattr(correo_limitador, "enviar", lambda msg, urgente=False: enviados.append((msg, urgente)))

    def sin_smtp(*a, **k):
        raise AssertionError("no debe abrir conexion SMTP: todo pasa por correo_limitador")
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", sin_smtp)
    return enviados


def memo_firmado(mundo, **kw):
    d = mundo.crear_y_enviar(JEFE, "memorandum", **kw)
    mundo.firmar_todos(d["id"])
    return d["id"]


class Tareas:
    def __init__(self):
        self.pendientes = []

    def add_task(self, fn, *a, **k):
        self.pendientes.append((fn, a, k))

    def correr(self):
        for fn, a, k in self.pendientes:
            fn(*a, **k)


def http(fn, *a, **k):
    with pytest.raises(HTTPException) as e:
        fn(*a, **k)
    return e.value.status_code


def test_no_sensible_envia_el_pdf_adjunto_a_internos_y_externos(mundo, correos):
    id_doc = memo_firmado(mundo, destinatarios=[INTERNO, EXTERNO])
    r = svc.distribuir_memorandum(DIRECTOR, id_doc)
    assert r == {"ok": True, "encolados": 2, "adjunto": True}
    assert len(correos) == 2
    para = sorted(m["To"] for m, _ in correos)
    assert para == ["externo@dominio.cl", "u3@slepvalparaiso.cl"]
    for msg, urgente in correos:
        assert urgente is False
        adjuntos = list(msg.iter_attachments())
        assert len(adjuntos) == 1 and adjuntos[0].get_content_type() == "application/pdf"
        assert adjuntos[0].get_content().startswith(b"%PDF")
        assert adjuntos[0].get_filename() == "MEM-1520-2027-0001.pdf"
        assert msg.get_body(("plain",)) is not None and msg.get_body(("html",)) is not None  # multipart con HTML
    assert set(mundo.envios.values()) == {None}  # todos registrados como enviados
    assert mundo.eventos_de(id_doc, "distribuir")[0]["detalle"] == {"destinatarios": 2, "adjunto": True}


def test_cada_destinatario_recibe_su_propio_correo(mundo, correos):
    id_doc = memo_firmado(mundo, destinatarios=[INTERNO, EXTERNO])
    svc.distribuir_memorandum(DIRECTOR, id_doc)
    for msg, _ in correos:
        assert "," not in msg["To"]  # nadie ve los correos de los demas


def test_sensible_con_destinatario_externo_es_422(mundo, correos):
    id_doc = memo_firmado(mundo, sensible=True, destinatarios=[INTERNO, EXTERNO])
    assert http(svc.distribuir_memorandum, DIRECTOR, id_doc) == 422
    assert correos == []


def test_sensible_interno_va_sin_adjunto_y_pide_ingresar(mundo, correos):
    id_doc = memo_firmado(mundo, sensible=True, destinatarios=[INTERNO])
    r = svc.distribuir_memorandum(DIRECTOR, id_doc)
    assert r["adjunto"] is False and len(correos) == 1
    msg = correos[0][0]
    assert list(msg.iter_attachments()) == []
    cuerpo = msg.get_body(("plain",)).get_content()
    assert "no se adjunta" in cuerpo and f"/documentos/{id_doc}" in cuerpo
    assert "Se informa que" not in cuerpo  # el contenido del memorandum no viaja en el correo
    html = msg.get_body(("html",)).get_content()
    assert "Ingresar al sistema" in html


def test_el_correo_pasa_por_correo_limitador_y_no_por_smtp(mundo, correos):
    id_doc = memo_firmado(mundo, destinatarios=[EXTERNO])
    svc.distribuir_memorandum(DIRECTOR, id_doc)
    assert len(correos) == 1  # sin_smtp habria fallado si hubiera abierto SMTP


def test_en_segundo_plano_con_background_tasks(mundo, correos):
    id_doc = memo_firmado(mundo, destinatarios=[EXTERNO])
    tareas = Tareas()
    r = svc.distribuir_memorandum(DIRECTOR, id_doc, tareas)
    assert r["encolados"] == 1 and correos == [] and len(tareas.pendientes) == 1  # aun no sale
    tareas.correr()
    assert len(correos) == 1


def test_error_de_envio_se_registra_por_destinatario(mundo, monkeypatch):
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "clave")

    def falla(msg, urgente=False):
        if msg["To"].startswith("externo"):
            raise OSError("rechazado por el servidor")
    monkeypatch.setattr(correo_limitador, "enviar", falla)
    id_doc = memo_firmado(mundo, destinatarios=[INTERNO, EXTERNO])
    svc.distribuir_memorandum(DIRECTOR, id_doc)
    errores = {k: v for k, v in mundo.envios.items() if v}
    assert len(errores) == 1 and "rechazado" in next(iter(errores.values()))
    assert sum(1 for v in mundo.envios.values() if v is None) == 1  # el otro si salio


def test_sin_credenciales_smtp_no_envia_y_lo_registra(mundo, monkeypatch):
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "")
    monkeypatch.setattr(correo_limitador, "enviar", lambda *a, **k: pytest.fail("no debe enviar"))
    id_doc = memo_firmado(mundo, destinatarios=[EXTERNO])
    svc.distribuir_memorandum(DIRECTOR, id_doc)
    assert "Credenciales SMTP" in next(iter(mundo.envios.values()))


def test_solo_firmado_y_solo_memorandum(mundo, correos):
    en_firma = mundo.crear_y_enviar(JEFE, "memorandum")
    assert http(svc.distribuir_memorandum, DIRECTOR, en_firma["id"]) == 409
    acta = mundo.crear_y_enviar(JEFE)
    mundo.firmar_todos(acta["id"])
    assert http(svc.distribuir_memorandum, DIRECTOR, acta["id"]) == 422
    assert correos == []


def test_solo_redactor_o_director_distribuyen(mundo, correos):
    id_doc = memo_firmado(mundo, destinatarios=[INTERNO, EXTERNO])
    assert http(svc.distribuir_memorandum, MATRICULADOR, id_doc) == 403  # destinatario, pero no redactor ni Director/a
    assert http(svc.distribuir_memorandum, usuario(60, "Colegio", colegio=99), id_doc) == 404
    assert svc.distribuir_memorandum(JEFE, id_doc)["ok"]  # redactor


def test_destinatarios_validados_al_crear(mundo):
    assert http(svc.crear_borrador, JEFE, "memorandum", mundo.memo_valido(), False, [{"correo": "no-es-correo"}]) == 422
    assert http(svc.crear_borrador, JEFE, "memorandum", mundo.memo_valido(), False, [{"id_usuario": 60}]) == 422  # de otro colegio
    d = svc.crear_borrador(JEFE, "memorandum", mundo.memo_valido(), False, [INTERNO, EXTERNO, EXTERNO, {"correo": "cc@x.cl", "tipo": "copia"}])
    assert [x["correo"] for x in d["destinatarios"]] == ["u3@slepvalparaiso.cl", "externo@dominio.cl", "cc@x.cl"]  # sin duplicados, normalizados
    assert d["contenido"]["destinatarios"] == ["Usuario 3", "Proveedor"] and d["contenido"]["copias"] == ["cc@x.cl"]


def test_las_actas_no_llevan_destinatarios(mundo):
    d = svc.crear_borrador(JEFE, "acta_compromiso", mundo.acta_valida(), False, [EXTERNO], 2027)
    assert d["destinatarios"] == []


def test_sensible_el_correo_no_lleva_materia_cuerpo_ni_codigo(mundo, correos):
    id_doc = memo_firmado(mundo, sensible=True, destinatarios=[INTERNO])
    svc.distribuir_memorandum(DIRECTOR, id_doc)
    msg = correos[0][0]
    texto = msg.get_body(("plain",)).get_content() + msg.get_body(("html",)).get_content() + str(msg["Subject"])
    assert "Suspensión de clases" not in texto and "Materia" not in texto and "Se informa que" not in texto
    assert "verificar" not in texto.lower()
    assert "MEM-1520-2027-0001" in texto and f"/documentos/{id_doc}" in texto


def test_no_sensible_si_lleva_la_materia(mundo, correos):
    id_doc = memo_firmado(mundo, destinatarios=[EXTERNO])
    svc.distribuir_memorandum(DIRECTOR, id_doc)
    assert "Suspensión de clases" in correos[0][0].get_body(("plain",)).get_content()