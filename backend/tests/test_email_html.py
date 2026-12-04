"""Correos institucionales: multipart/alternative con logo incrustado, escape de HTML y paso por el limitador."""
import pytest

from services import email_html, email_service

PDF = b"%PDF-1.4 contenido de prueba"


@pytest.fixture
def enviados(monkeypatch):
    registro = []
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "clave")
    monkeypatch.setattr(email_html, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(email_service.correo_limitador, "enviar",
                        lambda msg, urgente=False: registro.append((msg, urgente)))
    return registro


def _tipos(msg):
    return [p.get_content_type() for p in msg.walk()]


def test_construir_correo_es_alternative_con_logo_cid():
    msg = email_html.construir_correo("Asunto", ["a@b.cl", "c@d.cl"], "Título", ["Hola", "Segundo"],
                                      boton=("Abrir", "https://x.cl/a?b=1&c=2"))
    tipos = _tipos(msg)
    assert "text/plain" in tipos and "text/html" in tipos and "image/png" in tipos
    html = msg.get_body(("html",)).get_content()
    assert "cid:" in html and "#25306B" in html and "#006BB9" in html and "#FF1D3D" in html
    assert "tecnologia@slepvalparaiso.cl" in html and "correo automático" in html
    assert "b=1&amp;c=2" in html
    assert msg["To"] == "a@b.cl, c@d.cl"
    plano = msg.get_body(("plain",)).get_content()
    assert "https://x.cl/a?b=1&c=2" in plano and "tecnologia@slepvalparaiso.cl" in plano


def test_escapa_html():
    msg = email_html.construir_correo("A", "a@b.cl", "<script>x</script>", ["<b>hola</b> & chao"])
    html = msg.get_body(("html",)).get_content()
    assert "<script>" not in html and "&lt;b&gt;hola&lt;/b&gt; &amp; chao" in html


def test_sin_logo_no_falla(monkeypatch):
    monkeypatch.setattr(email_html, "RUTA_LOGO", "/no/existe.png")
    msg = email_html.construir_correo("A", "a@b.cl", "T", ["x"])
    assert "image/png" not in _tipos(msg)
    assert "cid:" not in msg.get_body(("html",)).get_content()


def test_adjunto_pdf_intacto():
    msg = email_html.construir_correo("A", "a@b.cl", "T", ["x"], adjuntos=[(PDF, "c.pdf")])
    adj = [p for p in msg.iter_attachments()]
    assert len(adj) == 1 and adj[0].get_filename() == "c.pdf" and adj[0].get_payload(decode=True) == PDF


def test_certificado_pasa_por_limitador_con_adjunto(enviados):
    ok, _ = email_service.enviar_certificado_por_correo(["a@b.cl"], PDF, "Certificado de Matrícula", "Ana Pérez", "1-9")
    assert ok and len(enviados) == 1
    msg, urgente = enviados[0]
    assert urgente is False and msg["Subject"] == "Certificado de Matrícula - Ana Pérez"
    assert [a.get_payload(decode=True) for a in msg.iter_attachments()] == [PDF]
    assert msg.get_body(("html",)) is not None


@pytest.mark.parametrize("llamada, asunto, adjunta", [
    (lambda: email_service.enviar_correo_solicitud_retiro("a@b.cl", 5, "Ana", "2027-03-01"), "Solicitud de Retiro", False),
    (lambda: email_service.enviar_correo_confirmacion_retiro("a@b.cl", 5, "Ana", PDF), "Retiro Confirmado", True),
    (lambda: email_service.enviar_correo_solicitud_cambio_curso("a@b.cl", 5, "Ana", "2° A"), "Solicitud de Cambio de Curso", False),
    (lambda: email_service.enviar_correo_confirmacion_cambio_curso("a@b.cl", 5, "Ana", "2° A", PDF), "Traslado de Curso Confirmado", True),
    (lambda: email_service.enviar_correo_confirmacion_matricula("a@b.cl", "Ana", "Liceo", "1° A", 2027), "Confirmación de matrícula 2027", False),
])
def test_funciones_salen_multipart_y_por_limitador(enviados, llamada, asunto, adjunta):
    ok, _ = llamada()
    assert ok and len(enviados) == 1
    msg, urgente = enviados[0]
    assert asunto in msg["Subject"] and urgente is False
    assert msg.get_body(("plain",)) is not None and msg.get_body(("html",)) is not None
    assert "image/png" in _tipos(msg)
    assert (len(list(msg.iter_attachments())) == 1) is adjunta


def test_enlace_de_retiro_en_texto_y_boton(enviados):
    email_service.enviar_correo_solicitud_retiro("a@b.cl", 77, "Ana")
    msg, _ = enviados[0]
    assert "/encuesta-retiro/77" in msg.get_body(("plain",)).get_content()
    assert "/encuesta-retiro/77" in msg.get_body(("html",)).get_content()


def test_pin_y_prueba_son_urgentes(enviados):
    assert email_service.enviar_correo_codigo_pin("a@b.cl", "123456", 10)[0]
    assert email_service.enviar_correo_prueba("a@b.cl")[0]
    assert [u for _, u in enviados] == [True, True]
    assert "123456" in enviados[0][0].get_body(("plain",)).get_content()


def test_sin_credenciales_no_envia(monkeypatch):
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "")
    monkeypatch.setattr(email_service.correo_limitador, "enviar",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no debe enviar")))
    assert email_service.enviar_correo_prueba("a@b.cl")[0] is False
