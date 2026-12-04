"""Correo de confirmación de matrícula: texto sin datos sensibles y fallos que no rompen la matrícula."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

import security
from routers import matriculas as router_matriculas
from services import email_service, matricula_service

MATRICULA = {
    "numero_correlativo": 1, "anio_escolar": 2027, "id_estudiante": 10, "id_establecimiento": 17,
    "fecha_matricula": "2027-03-01", "nivel_ensenanza": "Media", "curso": "1° Medio A",
    "id_usuario_ejecutor": 1, "opcion_religion": "no_opta", "acepta_compromiso": True,
    "autoriza_entrevista": True, "autoriza_imagen": True, "metodo_firma": "Manual",
}


class _SMTPFalso:
    enviados = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, *a):
        pass

    def send_message(self, msg):
        _SMTPFalso.enviados.append(msg)


def _con_credenciales(monkeypatch):
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "clave")


def test_cuerpo_sin_datos_sensibles(monkeypatch):
    _con_credenciales(monkeypatch)
    _SMTPFalso.enviados = []
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", _SMTPFalso)
    ok, _ = email_service.enviar_correo_confirmacion_matricula("apoderado@correo.cl", "Ana Pérez Soto", "Liceo Marítimo", "1° Medio A", 2027)
    assert ok is True
    msg = _SMTPFalso.enviados[0]
    cuerpo = msg.get_body(('plain',)).get_content()
    for esperado in ("Ana Pérez Soto", "Liceo Marítimo", "1° Medio A", "2027"):
        assert esperado in cuerpo
    for prohibido in ("RUN", "RUT", "domicilio", "Domicilio", "salud", "Salud"):
        assert prohibido not in cuerpo
    assert msg["To"] == "apoderado@correo.cl"


def test_smtp_que_falla_devuelve_false_y_no_propaga(monkeypatch):
    _con_credenciales(monkeypatch)

    class _Roto(_SMTPFalso):
        def login(self, *a):
            raise OSError("sin red")

    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", _Roto)
    ok, msg = email_service.enviar_correo_confirmacion_matricula("a@b.cl", "Ana", "Liceo", "1° Medio A", 2027)
    assert ok is False and "sin red" in msg


def test_sin_credenciales_no_se_conecta(monkeypatch):
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "")

    def _no_debe_llamarse(*a, **k):
        raise AssertionError("no debe abrir conexión SMTP")

    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", _no_debe_llamarse)
    ok, _ = email_service.enviar_correo_confirmacion_matricula("a@b.cl", "Ana", "Liceo", "1° Medio A", 2027)
    assert ok is False


def test_sin_correo_de_destino_no_envia(monkeypatch):
    _con_credenciales(monkeypatch)
    assert email_service.enviar_correo_confirmacion_matricula("", "Ana", "L", "C", 2027)[0] is False


def test_tarea_en_segundo_plano_no_lanza_si_falla_la_bd(monkeypatch):
    def _boom():
        raise RuntimeError("bd caída")

    monkeypatch.setattr(matricula_service, "get_db_connection", _boom)
    ok, _ = matricula_service.enviar_confirmacion_matricula_bg(99)
    assert ok is False


def _cliente():
    app = FastAPI()
    app.include_router(router_matriculas.router)
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: {
        "sub": "cole@slepvalparaiso.cl", "rol": "Colegio", "id_usuario": 5, "id_establecimiento": 17, "alcance_cursos": None}
    return TestClient(app)


def test_crear_matricula_responde_200_aunque_falle_el_envio(monkeypatch):
    monkeypatch.setattr(matricula_service, "crear_nueva_matricula_db",
                        lambda m, u=None: {"mensaje": "ok", "id_matricula": 123, "correlativo_asignado": 1})

    # Se usa la tarea real: la BD y el SMTP fallan y la tarea lo absorbe (no propaga).
    def _bd_caida():
        raise RuntimeError("bd caída")

    monkeypatch.setattr(matricula_service, "get_db_connection", _bd_caida)
    monkeypatch.setattr(router_matriculas, "CORREO_CONFIRMACION_MATRICULA", True)
    r = _cliente().post("/matriculas", json=MATRICULA)
    assert r.status_code == 200 and r.json()["id_matricula"] == 123


def test_interruptor_apaga_el_envio(monkeypatch):
    llamadas = []
    monkeypatch.setattr(matricula_service, "crear_nueva_matricula_db", lambda m, u=None: {"mensaje": "ok", "id_matricula": 7})
    monkeypatch.setattr(matricula_service, "enviar_confirmacion_matricula_bg", lambda i: llamadas.append(i))
    monkeypatch.setattr(router_matriculas, "CORREO_CONFIRMACION_MATRICULA", False)
    assert _cliente().post("/matriculas", json=MATRICULA).status_code == 200
    assert llamadas == []
    monkeypatch.setattr(router_matriculas, "CORREO_CONFIRMACION_MATRICULA", True)
    assert _cliente().post("/matriculas", json=MATRICULA).status_code == 200
    assert llamadas == [7]
