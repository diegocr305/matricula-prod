"""Diagnóstico de correo: sin BD, sin red."""
import config
from services import estado_correo as ec


def test_localhost_y_vacio_son_advertencia():
    for url in ("http://localhost:5173", "", None, "http://127.0.0.1:5173", "localhost:5173"):
        est = ec.evaluar_estado_correo(url, "rem@gmail.com", "clave")
        assert est["frontend_url_es_localhost"] is True
        assert any("FRONTEND_URL" in a for a in est["advertencias"])


def test_produccion_configurada_sin_advertencias():
    est = ec.evaluar_estado_correo("https://matricula.slepvalparaiso.gob.cl", "tecnologia@slepvalparaiso.cl", "clave",
                                   ["https://matricula.slepvalparaiso.gob.cl"], "smtp.gmail.com", 465)
    assert est["advertencias"] == []
    assert est["remitente_configurado"] and est["password_configurado"]


def test_sin_credenciales_advierte():
    est = ec.evaluar_estado_correo("https://matricula.slepvalparaiso.gob.cl", "", "")
    assert len(est["advertencias"]) == 2
    assert est["remitente_configurado"] is False and est["password_configurado"] is False


def test_nunca_expone_la_contrasena_y_enmascara_el_remitente():
    est = ec.evaluar_estado_correo("https://x.cl", "tecnologia@slepvalparaiso.cl", "SuperSecreta123")
    assert "SuperSecreta123" not in str(est)
    assert est["remitente"] == "te***@slepvalparaiso.cl"
    assert "tecnologia@" not in est["remitente"]


def test_cors_solo_localhost_en_produccion_advierte():
    est = ec.evaluar_estado_correo("https://matricula.slepvalparaiso.gob.cl", "a@b.cl", "x", ["http://localhost:5173"])
    assert any("CORS_ORIGINS" in a for a in est["advertencias"])


def test_endpoint_estado_correo_no_incluye_password(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import security
    from routers import admin_usuarios as router_admin

    monkeypatch.setattr(config, "PASSWORD_APP", "ClaveDeAppMuySecreta")
    monkeypatch.setattr(config, "FRONTEND_URL", "http://localhost:5173")
    app = FastAPI()
    app.include_router(router_admin.router)
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: {
        "sub": "ti@slepvalparaiso.cl", "rol": "admin_slep", "id_usuario": 1, "id_establecimiento": None}
    r = TestClient(app).get("/admin/estado-correo")
    assert r.status_code == 200
    assert "ClaveDeAppMuySecreta" not in r.text
    assert r.json()["frontend_url_es_localhost"] is True
    assert r.json()["password_configurado"] is True


def test_frontend_url_se_normaliza_sin_barra_final(monkeypatch):
    import importlib
    monkeypatch.setenv("FRONTEND_URL", "https://matricula.slepvalparaiso.gob.cl/")
    try:
        recargado = importlib.reload(config)
        assert recargado.FRONTEND_URL == "https://matricula.slepvalparaiso.gob.cl"
    finally:
        monkeypatch.undo()
        importlib.reload(config)
