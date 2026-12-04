"""Sin la migracion aplicada, el modulo documental responde 503 nombrando el script. Sin BD ni red."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import security
from fake_documental import mundo, usuario  # noqa: F401  (fixture)
from services import documento_gestion_service as svc
from services import documento_repo as repo
from services import modulo_academico

SCRIPT = "apply_gestion_documental_migration.py"


class _CursorSinTablas:
    def execute(self, sql, params=None):
        self._p = params

    def fetchone(self):
        return (False,)  # to_regclass(...) IS NOT NULL -> False

    def close(self):
        pass


class _ConexionSinTablas:
    def cursor(self):
        return _CursorSinTablas()

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def test_exigir_tablas_real_responde_503_nombrando_el_script(monkeypatch):
    monkeypatch.setattr(repo, "get_db_connection", lambda: _ConexionSinTablas())
    monkeypatch.setattr(modulo_academico, "_TABLAS_EXISTENTES", set())
    with pytest.raises(HTTPException) as e:
        repo.exigir_tablas()
    assert e.value.status_code == 503 and SCRIPT in e.value.detail


def test_cada_operacion_del_servicio_responde_503(mundo):
    mundo.tablas_ok = False
    u = usuario(2, "Docente_Jefe")
    llamadas = [
        lambda: svc.listar(u, {}), lambda: svc.obtener(u, 1), lambda: svc.crear_borrador(u, "memorandum", {}),
        lambda: svc.editar_borrador(u, 1, {}), lambda: svc.eliminar_borrador(u, 1), lambda: svc.enviar_a_firma(u, 1),
        lambda: svc.retirar_de_firma(u, 1), lambda: svc.firmar(u, 1, "mineduc", "123456"), lambda: svc.rechazar(u, 1, "x"),
        lambda: svc.anular(u, 1, "x"), lambda: svc.crear_adenda(u, 1, "x"), lambda: svc.compartir(u, 1, 5, None, None),
        lambda: svc.descargar_pdf(u, 1), lambda: svc.eventos(u, 1), lambda: svc.distribuir_memorandum(u, 1),
        lambda: svc.firmantes_posibles(u), lambda: svc.destinatarios_internos(u), lambda: svc.acuerdos_pendientes(u),
        lambda: svc.marcar_cumplido(u, 1),
    ]
    for llamada in llamadas:
        with pytest.raises(HTTPException) as e:
            llamada()
        assert e.value.status_code == 503 and SCRIPT in e.value.detail
    assert mundo.verificaciones == []  # ni siquiera se consulto el OTP


def test_endpoints_responden_503(mundo):
    from main import app
    mundo.tablas_ok = False
    u = {"sub": "a@slepvalparaiso.cl", "rol": "Docente_Jefe", "id_usuario": 2, "id_establecimiento": 17, "alcance_cursos": None}
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: u
    try:
        c = TestClient(app)
        for r in (c.get("/gestion-documental"), c.get("/gestion-documental/1"), c.post("/gestion-documental", json={"tipo": "memorandum", "contenido": {}}),
                  c.post("/gestion-documental/1/firmar", json={"codigo": "123456"}), c.get("/gestion-documental/acuerdos"),
                  c.get("/gestion-documental/firmantes-posibles")):
            assert r.status_code == 503 and SCRIPT in r.json()["detail"]
        assert c.get("/gestion-documental/tipos").status_code == 200  # el catalogo no usa tablas
    finally:
        app.dependency_overrides.clear()


def test_codigo_de_firma_no_se_loguea_ni_viaja_en_repr():
    from routers.gestion_documental import FirmaIn
    assert "123456" not in repr(FirmaIn(codigo="123456"))
