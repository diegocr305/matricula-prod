"""Contexto de auditoría: IP real y usuario del JWT (lógica pura, sin BD)."""
from contexto_auditoria import ip_cliente, usuario_de_token, contexto, valores_actuales
from security import crear_token_acceso


def test_ip_prefiere_cloudflare_y_luego_proxy():
    assert ip_cliente({"cf-connecting-ip": "200.1.1.1", "x-real-ip": "10.0.0.1"}, ("127.0.0.1", 1)) == "200.1.1.1"
    assert ip_cliente({"x-real-ip": "10.0.0.1"}, ("127.0.0.1", 1)) == "10.0.0.1"
    assert ip_cliente({"x-forwarded-for": "190.2.2.2, 10.0.0.1"}, None) == "190.2.2.2"
    assert ip_cliente({}, ("127.0.0.1", 5000)) == "127.0.0.1"
    assert ip_cliente({}, None) == ""


def test_usuario_de_token_valido_e_invalido():
    t = crear_token_acceso({"sub": "diego.cabrera@slepvalparaiso.cl", "id_usuario": 7})
    assert usuario_de_token(t) == {"id_usuario": "7", "correo": "diego.cabrera@slepvalparaiso.cl"}
    assert usuario_de_token("basura") == {} and usuario_de_token("") == {}


def test_valores_por_defecto_son_de_script():
    assert valores_actuales() == ("", "", "", "script")
    marca = contexto.set({"id_usuario": "1", "correo": "a@b", "ip": "1.1.1.1", "origen": "api"})
    try:
        assert valores_actuales() == ("1", "a@b", "1.1.1.1", "api")
    finally:
        contexto.reset(marca)
