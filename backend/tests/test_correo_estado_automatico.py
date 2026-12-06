"""Correo automatico por estado (steering 26): reglas puras, barrido atomico, certificado con codigo RGM- y QR,
invitacion a firmar en SIMPLE y reenvio manual. SMTP y BD simulados: no se envia nada real."""
import io
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import reglas_correo_estado as reglas
import security
from routers import matriculas as router_matriculas
from services import correo_estado_service as svc
from services import email_service, matricula_service
from services.pdf_service import generar_certificado_pdf

CODIGO = "RGM-ABCD-EFGH-JKMN"
DATOS_PDF = dict(anio=2027, nombre_colegio="Liceo Marítimo (RBD 1520)", nombre_completo="Ana Pérez Soto",
                 rut="12.345.678-5", curso="1° Medio A", domicilio="Calle Falsa 123", nombre_apoderado="Luisa Soto",
                 rut_apoderado="9.876.543-2", rbd_colegio="1520", folio=1, nivel="Media", fecha_matricula="2027-03-01",
                 sexo="F", estado="Activa", fecha_retiro=None, motivo_cambio=None)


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


@pytest.fixture(autouse=True)
def _smtp(monkeypatch):
    _SMTPFalso.enviados = []
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "clave")
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", _SMTPFalso)
    # El limitador real pausa entre envios: aqui solo entrega el mensaje.
    monkeypatch.setattr(email_service.correo_limitador, "enviar", lambda msg, urgente=False: _SMTPFalso().send_message(msg))


# ---------------------------------------------------------------- reglas puras
def test_debe_enviar_solo_firmada_con_correo_sin_envio_previo():
    assert reglas.debe_enviar("Firmada", "Activa", None, "a@b.cl") is True
    assert reglas.debe_enviar("Pendiente firma", "Activa", None, "a@b.cl") is False
    assert reglas.debe_enviar("Firmada", "Anulada", None, "a@b.cl") is False
    assert reglas.debe_enviar("Firmada", "Activa", "2027-01-01", "a@b.cl") is False
    assert reglas.debe_enviar("Firmada", "Activa", None, "") is False
    assert reglas.debe_enviar("Firmada", "Activa", None, "sin-arroba") is False
    assert reglas.debe_enviar("Firmada", "Activa", None, "a@b.cl", intentos=reglas.TOPE_INTENTOS) is False


def test_puede_invitar_y_destinos():
    assert reglas.puede_invitar("Pendiente firma", "Activa") is True
    assert reglas.puede_invitar(None, "Pendiente Firma", "Digital") is True
    assert reglas.puede_invitar(None, "Pendiente Firma", "Manual") is False
    assert reglas.puede_invitar("Pendiente firma", "Anulada") is False
    assert reglas.puede_invitar("Firmada", "Activa") is False
    assert reglas.destinos_validos("a@b.cl", "A@B.cl", "malo", None, "c@d.cl") == ["a@b.cl", "c@d.cl"]


# ---------------------------------------------------------------- barrido
class _CursorFalso:
    def __init__(self, estado):
        self.estado = estado
        self.ultimo = None
        self.rowcount = 0

    def execute(self, sql, params=None):
        self.ultimo = sql
        self.estado["sql"].append(sql)

    def fetchone(self):
        return (1,) if "information_schema" in self.ultimo else None

    def fetchall(self):
        return []

    def close(self):
        pass


class _ConexionFalsa:
    def __init__(self, estado):
        self.estado = estado

    def cursor(self):
        return _CursorFalso(self.estado)

    def commit(self):
        pass

    def close(self):
        pass


@pytest.fixture
def bd(monkeypatch):
    estado = {"sql": [], "cola": [101, 102], "reclamadas": [], "liberadas": []}
    monkeypatch.setattr(svc, "get_db_connection", lambda: _ConexionFalsa(estado))
    monkeypatch.setattr(svc, "_COLUMNAS_OK", {"correo_estado_enviado_en", "correo_estado_intentos"})

    def reclamar(cur, lote):
        tomadas, estado["cola"] = estado["cola"][:lote], estado["cola"][lote:]  # el reclamo saca de la cola
        estado["reclamadas"] += tomadas
        return tomadas
    monkeypatch.setattr(svc, "reclamar_pendientes", reclamar)
    monkeypatch.setattr(svc, "_liberar", lambda id_m, error: estado["liberadas"].append((id_m, error)))
    monkeypatch.setattr(svc, "_datos_envio", lambda id_m: ("apoderado@correo.cl", "Ana", "Pérez", "Soto", "Liceo Marítimo", "1° Medio A", 2027))

    def pdf(id_m, tipo, usuario):
        buf, _ = generar_certificado_pdf(DATOS_PDF, tipo, CODIGO)
        return buf, "12.345.678-5", CODIGO
    monkeypatch.setattr(matricula_service, "generar_pdf_certificado_con_codigo_db", pdf)
    return estado


def test_barrido_apagado_no_consulta_la_bd(monkeypatch):
    monkeypatch.setattr(svc, "CORREO_ESTADO_AUTOMATICO", False)

    def prohibido():
        raise AssertionError("no debe abrir conexion")
    monkeypatch.setattr(svc, "get_db_connection", prohibido)
    assert svc.barrer() == 0
    assert _SMTPFalso.enviados == []


def test_barrido_sin_smtp_no_hace_nada(monkeypatch, bd):
    monkeypatch.setattr(svc, "CORREO_ESTADO_AUTOMATICO", True)
    monkeypatch.setattr(svc, "EMAIL_REMITENTE", "")
    assert svc.barrer() == 0 and bd["sql"] == []


def test_barrido_sin_columnas_no_envia(monkeypatch, bd):
    monkeypatch.setattr(svc, "CORREO_ESTADO_AUTOMATICO", True)
    monkeypatch.setattr(svc, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(svc, "PASSWORD_APP", "clave")
    monkeypatch.setattr(svc, "_COLUMNAS_OK", set())
    monkeypatch.setattr(_CursorFalso, "fetchone", lambda self: None)
    assert svc.barrer() == 0 and _SMTPFalso.enviados == []


def test_envia_una_sola_vez_y_dos_barridos_no_duplican(monkeypatch, bd):
    monkeypatch.setattr(svc, "CORREO_ESTADO_AUTOMATICO", True)
    monkeypatch.setattr(svc, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(svc, "PASSWORD_APP", "clave")
    assert svc.barrer() == 2
    assert svc.barrer() == 0
    assert len(_SMTPFalso.enviados) == 2
    assert bd["liberadas"] == []


def test_mensaje_institucional_con_logo_pdf_codigo_y_qr(monkeypatch, bd):
    pymupdf = pytest.importorskip("pymupdf")
    monkeypatch.setattr(svc, "CORREO_ESTADO_AUTOMATICO", True)
    monkeypatch.setattr(svc, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(svc, "PASSWORD_APP", "clave")
    ok, _ = svc.enviar_para(101)
    assert ok is True
    msg = _SMTPFalso.enviados[0]
    assert msg["To"] == "apoderado@correo.cl"
    html = msg.get_body(("html",)).get_content()
    assert "cid:" in html and CODIGO in html and "/verificar?c=" + CODIGO in html
    adjuntos = [p for p in msg.iter_attachments() if p.get_content_type() == "application/pdf"]
    assert len(adjuntos) == 1 and adjuntos[0].get_filename() == "Certificado_Matricula_101.pdf"
    doc = pymupdf.open(stream=adjuntos[0].get_content(), filetype="pdf")
    assert CODIGO in doc[0].get_text()
    assert len(doc[0].get_drawings()) > 100  # el QR del verificador se dibuja
    cuerpo = msg.get_body(("plain",)).get_content()
    for prohibido in ("RUN", "RUT", "12.345.678", "Calle Falsa", "salud"):
        assert prohibido not in cuerpo


def test_fallo_smtp_no_lanza_y_libera_el_reclamo(monkeypatch, bd):
    class _Roto(_SMTPFalso):
        def send_message(self, msg):
            raise OSError("sin red")
    monkeypatch.setattr(email_service.correo_limitador, "enviar", lambda msg, urgente=False: _Roto().send_message(msg))
    ok, msg = svc.enviar_para(101)
    assert ok is False and "sin red" in msg
    assert bd["liberadas"] and bd["liberadas"][0][0] == 101


def test_sin_correo_valido_no_envia_y_libera(monkeypatch, bd):
    monkeypatch.setattr(svc, "_datos_envio", lambda id_m: ("", "Ana", "P", "S", "L", "C", 2027))
    ok, _ = svc.enviar_para(101)
    assert ok is False and _SMTPFalso.enviados == [] and bd["liberadas"]


def test_sql_de_reclamo_es_atomico_y_omite_anuladas():
    class _Cur:
        sql = ""

        def execute(self, sql, params=None):
            _Cur.sql = sql

        def fetchall(self):
            return []
    svc.reclamar_pendientes(_Cur(), 5)
    sql = _Cur.sql
    assert "FOR UPDATE OF m2 SKIP LOCKED" in sql and "RETURNING m.id_matricula" in sql
    assert "estado NOT IN ('Anulada', 'Retirado', 'Trasladado')" in sql and "correo_estado_enviado_en IS NULL" in sql
    assert "estado_renovacion = 'Firmada'" in sql


# ---------------------------------------------------------------- confirmacion Manual
def test_confirmacion_manual_ya_activa_usa_el_certificado(monkeypatch, bd):
    monkeypatch.setattr(svc, "CORREO_ESTADO_AUTOMATICO", True)
    monkeypatch.setattr(svc, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(svc, "PASSWORD_APP", "clave")
    monkeypatch.setattr(svc, "reclamar_una", lambda cur, id_m: True)
    ok, _ = svc.enviar_registrada_bg(55)
    assert ok is True
    assert "registrada" in _SMTPFalso.enviados[0]["Subject"]
    assert any(p.get_content_type() == "application/pdf" for p in _SMTPFalso.enviados[0].iter_attachments())


def test_confirmacion_manual_ya_notificada_no_reenvia(monkeypatch, bd):
    monkeypatch.setattr(svc, "CORREO_ESTADO_AUTOMATICO", True)
    monkeypatch.setattr(svc, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(svc, "PASSWORD_APP", "clave")
    monkeypatch.setattr(svc, "reclamar_una", lambda cur, id_m: False)
    ok, _ = svc.enviar_registrada_bg(55)
    assert ok is False and _SMTPFalso.enviados == []


# ---------------------------------------------------------------- invitacion a firmar
class _CurInv:
    def __init__(self, fila, columnas=True):
        self.fila, self.columnas, self.ultimo = fila, columnas, ""

    def execute(self, sql, params=None):
        self.ultimo = sql

    def fetchone(self):
        if "information_schema" in self.ultimo:
            return (1,) if self.columnas else None
        return self.fila


@pytest.fixture(autouse=True)
def _limpiar_cache(monkeypatch):
    monkeypatch.setattr(svc, "_COLUMNAS_OK", set())


def test_preparar_invitacion_estados(monkeypatch):
    monkeypatch.setattr(svc, "CORREO_INVITACION_FIRMA", True)
    monkeypatch.setattr(svc, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(svc, "PASSWORD_APP", "clave")
    r = svc.preparar_invitacion(_CurInv(("t@b.cl", "s@b.cl", None)), 1)
    assert r == {"estado": "programada", "destinos": ["t@b.cl", "s@b.cl"]}
    assert svc.preparar_invitacion(_CurInv((None, "", None)), 1)["estado"] == "sin_correo"
    assert svc.preparar_invitacion(_CurInv(("t@b.cl", None, "2027-01-01")), 1)["estado"] == "ya_enviada"
    monkeypatch.setattr(svc, "_COLUMNAS_OK", set())
    assert svc.preparar_invitacion(_CurInv(("t@b.cl", None, None), columnas=False), 1)["estado"] == "no_disponible"
    monkeypatch.setattr(svc, "_COLUMNAS_OK", set())
    monkeypatch.setattr(svc, "CORREO_INVITACION_FIRMA", False)
    assert svc.preparar_invitacion(_CurInv(("t@b.cl", None, None)), 1)["estado"] == "desactivada"


def _invitacion_fila(estado_renov="Pendiente firma", estado="Activa", metodo=None):
    return ("Ana", "Pérez", "Soto", "12.345.678-5", "Liceo Marítimo", "1° Medio A", 2027, estado, estado_renov, metodo)


def test_invitacion_automatica_se_envia_una_sola_vez(monkeypatch):
    marcas = {"reclamada": False}
    monkeypatch.setattr(svc, "_datos_invitacion", lambda id_m: _invitacion_fila())

    def reclamar(id_m, destinos):
        if marcas["reclamada"]:
            return False
        marcas["reclamada"] = True
        return True
    monkeypatch.setattr(svc, "_reclamar_invitacion", reclamar)
    ok1, _ = svc.enviar_invitacion_bg(9, ["t@b.cl", "s@b.cl"])
    ok2, _ = svc.enviar_invitacion_bg(9, ["t@b.cl", "s@b.cl"])
    assert ok1 is True and ok2 is False and len(_SMTPFalso.enviados) == 1
    msg = _SMTPFalso.enviados[0]
    assert msg["To"] == "t@b.cl, s@b.cl"
    html = msg.get_body(("html",)).get_content()
    assert "Firmar con Clave Única" in html and "tramites/iniciar/59" in html and "cid:" in html
    cuerpo = msg.get_body(("plain",)).get_content()
    # SIMPLE no precarga: el RUT del alumno y el año van en el correo; lo firmado se enumera.
    assert "12.345.678-5" in cuerpo and "2027" in cuerpo
    for esperado in ("religión", "Reglamento Interno", "entrevistas", "imagen"):
        assert esperado in cuerpo
    assert "Calle" not in cuerpo and "salud" not in cuerpo.lower()


def test_invitacion_fallida_libera_la_marca(monkeypatch):
    liberadas = []
    monkeypatch.setattr(svc, "_datos_invitacion", lambda id_m: _invitacion_fila())
    monkeypatch.setattr(svc, "_reclamar_invitacion", lambda i, d: True)
    monkeypatch.setattr(svc, "_liberar_invitacion", lambda i: liberadas.append(i))
    monkeypatch.setattr(email_service.correo_limitador, "enviar", lambda m, urgente=False: (_ for _ in ()).throw(OSError("x")))
    ok, _ = svc.enviar_invitacion_bg(9, ["t@b.cl"])
    assert ok is False and liberadas == [9]


def test_invitacion_no_aplica_si_ya_no_esta_pendiente(monkeypatch):
    monkeypatch.setattr(svc, "_datos_invitacion", lambda id_m: _invitacion_fila("Firmada"))
    ok, _ = svc.enviar_invitacion_bg(9, ["t@b.cl"])
    assert ok is False and _SMTPFalso.enviados == []


def test_reenvio_manual_no_exige_la_marca_y_actualiza(monkeypatch):
    marcado = []
    monkeypatch.setattr(svc, "_datos_invitacion", lambda id_m: _invitacion_fila())
    monkeypatch.setattr(svc, "_reclamar_invitacion", lambda i, d: (_ for _ in ()).throw(AssertionError("no reclama")))
    monkeypatch.setattr(svc, "_reclamar_marca_manual", lambda i, d: marcado.append((i, d)))
    ok, _ = svc.enviar_invitacion_bg(9, ["otro@b.cl"], manual=True)
    assert ok is True and marcado == [(9, ["otro@b.cl"])]


# ---------------------------------------------------------------- endpoint de reenvio
@pytest.fixture
def cliente(monkeypatch):
    app = FastAPI()
    app.include_router(router_matriculas.router)
    app.dependency_overrides[security.verificar_escritura] = lambda: {
        "rol": "Colegio", "id_establecimiento": 17, "id_usuario": 1, "email": "d@slepvalparaiso.cl"}
    monkeypatch.setattr(matricula_service, "verificar_acceso_matricula_db", lambda i, u: None)
    return TestClient(app)


def test_endpoint_reenvio_encola_y_responde_destinos(monkeypatch, cliente):
    llamadas = []
    monkeypatch.setattr(matricula_service, "estado_para_invitacion_db", lambda i: ("Pendiente firma", "Activa", None))
    monkeypatch.setattr(router_matriculas.correo_estado_service, "destinos_para_reenvio", lambda i, c=None: [c] if c else ["t@b.cl"])
    monkeypatch.setattr(router_matriculas.correo_estado_service, "enviar_invitacion_bg", lambda *a, **k: llamadas.append(a))
    r = cliente.post("/matriculas/9/invitacion-firma", json={"correo": None})
    assert r.status_code == 200 and r.json()["destinos"] == ["t@b.cl"]
    r = cliente.post("/matriculas/9/invitacion-firma", json={"correo": "otro@b.cl"})
    assert r.json()["destinos"] == ["otro@b.cl"]
    assert llamadas[0] == (9, ["t@b.cl"], True)


def test_endpoint_reenvio_errores_de_dato_no_son_401(monkeypatch, cliente):
    monkeypatch.setattr(matricula_service, "estado_para_invitacion_db", lambda i: ("Firmada", "Activa", None))
    assert cliente.post("/matriculas/9/invitacion-firma", json={}).status_code == 409
    assert cliente.post("/matriculas/9/invitacion-firma", json={"correo": "malo"}).status_code == 422
    monkeypatch.setattr(matricula_service, "estado_para_invitacion_db", lambda i: ("Pendiente firma", "Activa", None))
    monkeypatch.setattr(router_matriculas.correo_estado_service, "destinos_para_reenvio", lambda i, c=None: [])
    assert cliente.post("/matriculas/9/invitacion-firma", json={}).status_code == 422
