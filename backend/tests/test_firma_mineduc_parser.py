"""Verificador OTP de Mineduc: parser fail-closed y cliente (sin red)."""
import json
from datetime import datetime, timezone

import pytest
import requests

from services import firma_otp_mineduc as m

RUT = "12345678-9"
AHORA = datetime(2026, 12, 3, 15, 10, tzinfo=timezone.utc)


def _cuerpo(veredicto, rut=RUT, status=200, como_string=True):
    elementos = [{"RUT": rut, "OTPVERIFY": veredicto}]
    body = json.dumps(elementos) if como_string else elementos
    return json.dumps({"statusCode": status, "body": body})


@pytest.fixture(autouse=True)
def _entorno(monkeypatch):
    for v in ("FIRMA_MINEDUC_VALIDOS", "FIRMA_MINEDUC_INVALIDOS", "FIRMA_MINEDUC_URL", "FIRMA_MINEDUC_TIMEOUT_S"):
        monkeypatch.delenv(v, raising=False)


def test_valido_solo_con_valor_configurado():
    assert m.parsear_respuesta(200, _cuerpo("OTP_VALIDO"), RUT) == "valido"
    assert m.parsear_respuesta(200, _cuerpo("otp_valido", como_string=False), RUT) == "valido"


def test_valor_configurado_en_entorno(monkeypatch):
    assert m.parsear_respuesta(200, _cuerpo("TRUE"), RUT) == "desconocido"
    monkeypatch.setenv("FIRMA_MINEDUC_VALIDOS", "TRUE")
    assert m.parsear_respuesta(200, _cuerpo("TRUE"), RUT) == "valido"


def test_rut_no_existe_es_invalido():
    assert m.parsear_respuesta(200, _cuerpo("RUT_NO_EXISTE"), RUT) == "invalido"
    assert m.parsear_respuesta(200, _cuerpo("OTP_INVALIDO"), RUT) == "invalido"


@pytest.mark.parametrize("texto", [
    _cuerpo("ALGO_NUEVO"),
    _cuerpo("OTP_VALIDO", rut="99999999-9"),
    _cuerpo("OTP_VALIDO", status=404),
    json.dumps({"statusCode": 200, "body": "[]"}),
    json.dumps({"statusCode": 200, "body": json.dumps([{"RUT": RUT, "OTPVERIFY": "OTP_VALIDO"}] * 2)}),
    json.dumps({"statusCode": 200, "body": "no es json"}),
    json.dumps({"statusCode": 200, "body": json.dumps([{"RUT": RUT}])}),
    json.dumps({"body": json.dumps([{"RUT": RUT, "OTPVERIFY": "OTP_VALIDO"}])}),
    json.dumps([{"RUT": RUT, "OTPVERIFY": "OTP_VALIDO"}]),
    "{roto",
    "",
])
def test_respuestas_ambiguas_son_desconocido(texto):
    assert m.parsear_respuesta(200, texto, RUT) == "desconocido"


def test_http_4xx_es_desconocido_y_5xx_error_red():
    assert m.parsear_respuesta(400, "Invalid request body", RUT) == "desconocido"
    assert m.parsear_respuesta(500, "", RUT) == "error_red"
    assert m.parsear_respuesta(503, "", RUT) == "error_red"
    assert m.parsear_respuesta(200, _cuerpo("OTP_VALIDO", status=502), RUT) == "error_red"


class _Resp:
    def __init__(self, status, text):
        self.status_code, self.text = status, text


def test_verificar_envia_params_y_redacta_el_otp(monkeypatch):
    visto = {}

    def falso(url, params=None, timeout=None):
        visto.update(url=url, params=params, timeout=timeout)
        return _Resp(200, json.dumps({"statusCode": 200, "body": json.dumps([{"RUT": RUT, "OTPVERIFY": "OTP_VALIDO", "OTP": "482913"}])}))

    monkeypatch.setattr(m.requests, "get", falso)
    r = m.verificar(RUT, "482913", AHORA)
    assert r.resultado == "valido" and r.http_status == 200
    assert "482913" not in r.respuesta_cruda_sin_otp and "******" in r.respuesta_cruda_sin_otp
    assert visto["url"] == m.URL_DEFECTO and visto["timeout"] == 8.0
    assert visto["params"]["rut"] == RUT and visto["params"]["otp"] == "482913"
    assert visto["params"]["DateWithTimeZone"] == "2026-12-03T12:10:00-03:00"


def test_respuesta_cruda_se_trunca():
    assert len(m.redactar("x" * 5000, "123456")) == 2000


@pytest.mark.parametrize("exc", [requests.Timeout(), requests.ConnectionError()])
def test_timeout_y_conexion_son_error_red(monkeypatch, exc):
    def falla(*a, **k):
        raise exc
    monkeypatch.setattr(m.requests, "get", falla)
    r = m.verificar(RUT, "482913", AHORA)
    assert r.resultado == "error_red" and r.http_status is None


def test_url_y_timeout_configurables(monkeypatch):
    visto = {}
    monkeypatch.setenv("FIRMA_MINEDUC_URL", "https://prueba.invalid/otp")
    monkeypatch.setenv("FIRMA_MINEDUC_TIMEOUT_S", "3")
    monkeypatch.setattr(m.requests, "get", lambda url, params=None, timeout=None: visto.update(u=url, t=timeout) or _Resp(500, ""))
    assert m.verificar(RUT, "482913", AHORA).resultado == "error_red"
    assert visto == {"u": "https://prueba.invalid/otp", "t": 3.0}

def test_408_y_429_son_error_de_red_y_otros_4xx_siguen_desconocidos():
    assert m.parsear_respuesta(408, "", RUT) == "error_red"
    assert m.parsear_respuesta(429, "Too Many Requests", RUT) == "error_red"
    assert m.parsear_respuesta(403, "WAF", RUT) == "desconocido"
