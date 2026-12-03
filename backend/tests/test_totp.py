"""TOTP RFC 6238 (SHA-1, 6 dígitos) y cifrado Fernet del secreto."""
import base64

import pytest

from services import totp

SECRETO = base64.b32encode(b"12345678901234567890").decode()


@pytest.mark.parametrize("t,esperado", [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (2000000000, "279037")])
def test_vectores_rfc6238(t, esperado):
    assert totp.codigo(SECRETO, totp.contador_en(t)) == esperado


def test_ventana_mas_menos_un_paso():
    t = 1234567890
    c = totp.contador_en(t)
    assert totp.verificar(SECRETO, totp.codigo(SECRETO, c), t) == c
    assert totp.verificar(SECRETO, totp.codigo(SECRETO, c - 1), t) == c - 1
    assert totp.verificar(SECRETO, totp.codigo(SECRETO, c + 1), t) == c + 1
    assert totp.verificar(SECRETO, totp.codigo(SECRETO, c - 2), t) is None
    assert totp.verificar(SECRETO, totp.codigo(SECRETO, c + 2), t) is None


def test_rechaza_contador_repetido_o_menor():
    t = 1234567890
    c = totp.contador_en(t)
    cod = totp.codigo(SECRETO, c)
    assert totp.verificar(SECRETO, cod, t, ultimo_contador=c) is None
    assert totp.estado(SECRETO, cod, t, c) == ("reutilizado", c)
    assert totp.verificar(SECRETO, totp.codigo(SECRETO, c - 1), t, ultimo_contador=c) is None
    assert totp.verificar(SECRETO, cod, t, ultimo_contador=c - 1) == c
    assert totp.estado(SECRETO, "000000" if cod != "000000" else "111111", t)[0] == "invalido"


def test_generar_secreto_y_uri():
    s = totp.generar_secreto()
    assert len(base64.b32decode(s)) == 20
    uri = totp.uri_otpauth(s, "a@slepvalparaiso.cl")
    assert uri.startswith("otpauth://totp/") and f"secret={s}" in uri and "digits=6" in uri and "period=30" in uri


def test_cifrado_ida_y_vuelta(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv("FIRMA_CLAVE_CIFRADO", Fernet.generate_key().decode())
    token = totp.cifrar(SECRETO)
    assert SECRETO not in token and totp.descifrar(token) == SECRETO
    assert totp.configurado()


def test_sin_clave_lanza_firma_no_configurada(monkeypatch):
    monkeypatch.delenv("FIRMA_CLAVE_CIFRADO", raising=False)
    with pytest.raises(totp.FirmaNoConfigurada) as e:
        totp.cifrar(SECRETO)
    assert e.value.status_code == 503 and "FIRMA_CLAVE_CIFRADO" in e.value.detail
    assert not totp.configurado()
    monkeypatch.setenv("FIRMA_CLAVE_CIFRADO", "no-es-una-clave")
    with pytest.raises(totp.FirmaNoConfigurada):
        totp.cifrar(SECRETO)