"""PIN de segundo factor y token con mfa (lógica pura, sin BD)."""
import pytest
from fastapi import HTTPException

from security import crear_token_acceso, obtener_usuario_actual, obtener_usuario_pre_pin
from services.seguridad_service import _token_completo, validar_formato_pin


def test_formato_pin():
    assert validar_formato_pin("482913") is None
    assert validar_formato_pin("12345") and validar_formato_pin("1234567") and validar_formato_pin("12a456")
    assert validar_formato_pin("111111") and validar_formato_pin("123456") and validar_formato_pin("654321")


def test_token_del_login_no_sirve_sin_pin():
    t = crear_token_acceso({"sub": "a@slepvalparaiso.cl", "rol": "admin_slep"})
    with pytest.raises(HTTPException) as e:
        obtener_usuario_actual(t, None)
    assert e.value.status_code == 401 and "PIN_REQUERIDO" in e.value.detail
    assert obtener_usuario_pre_pin(t, None)["sub"] == "a@slepvalparaiso.cl"


def test_token_tras_pin_es_aceptado_y_conserva_datos(monkeypatch):
    # El rol de colegio consulta vigencia/alcance en BD: se simula para que el test no toque la base.
    monkeypatch.setattr("security.cargar_alcance", lambda *a, **k: {
        "existe": True, "activo": True, "rol": "Colegio", "alcance": None})
    pre = obtener_usuario_pre_pin(crear_token_acceso({"sub": "a@slepvalparaiso.cl", "rol": "Colegio",
                                                      "id_establecimiento": 17, "id_usuario": 5}), None)
    completo = obtener_usuario_actual(_token_completo(pre), None)
    assert completo["mfa"] is True and completo["id_establecimiento"] == 17 and completo["id_usuario"] == 5


def test_token_invalido():
    with pytest.raises(HTTPException):
        obtener_usuario_pre_pin("x.y.z", None)
