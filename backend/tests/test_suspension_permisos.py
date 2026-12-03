"""Permisos de /suspensiones: quien escribe, multi-tenant y seguimiento SLEP. Sin BD (servicios simulados + TestClient)."""
import pytest
from fastapi.testclient import TestClient

import roles
import security
from services import suspension_service

SUSPENSION = {
    "anio": 2027, "fecha": "2027-04-20", "motivo": "Corte de agua", "oficio_numero": "OF-12", "oficio_fecha": "2027-04-21",
}
REX = {"rex_numero": "REX 99"}
RECHAZO = {"motivo_rechazo": "No procede"}
RECUPERACION = {"fecha_recuperacion": "2027-05-08"}
ROLES_QUE_NO_ESCRIBEN = ["UATP", "Planificacion_SLEP", "Visualizador_SLEP", "Visualizador_Colegio", "Matriculador", "Docente_Jefe"]
ROLES_SEGUIMIENTO = ["admin_slep", "UATP", "Planificacion_SLEP", "Visualizador_SLEP"]


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    llamadas = []

    def registrar(nombre, resultado):
        def falso(*a, **k):
            llamadas.append((nombre, a, k))
            return resultado
        return falso

    monkeypatch.setattr(suspension_service, "listar_suspensiones", registrar("listar", []))
    monkeypatch.setattr(suspension_service, "registrar_suspension", registrar("registrar", {"id": 1}))
    monkeypatch.setattr(suspension_service, "completar_con_rex", registrar("rex", {"id": 1}))
    monkeypatch.setattr(suspension_service, "rechazar", registrar("rechazo", {"id": 1}))
    monkeypatch.setattr(suspension_service, "eliminar_suspension", registrar("eliminar", None))
    monkeypatch.setattr(suspension_service, "agregar_recuperacion", registrar("rec_agregar", {"id": 3}))
    monkeypatch.setattr(suspension_service, "marcar_recuperacion_realizada", registrar("rec_marcar", {"id": 3}))
    monkeypatch.setattr(suspension_service, "eliminar_recuperacion", registrar("rec_eliminar", None))
    monkeypatch.setattr(suspension_service, "establecimiento_de_suspension", lambda i: 17)
    monkeypatch.setattr(suspension_service, "establecimiento_de_recuperacion", lambda i: 17)
    monkeypatch.setattr(suspension_service, "seguimiento", registrar("seguimiento", {"anio": 2027, "colegios": [], "totales": {}}))
    monkeypatch.setattr(suspension_service, "generar_excel_seguimiento", lambda d, m: (__import__("io").BytesIO(b"PK"), 0))
    import routers.suspensiones as router
    monkeypatch.setattr(router, "registrar_exportacion", registrar("exportacion", None))
    c = TestClient(app)
    c.llamadas = llamadas

    def como(rol, id_est=17, alcance=None):
        usuario = {"sub": "a@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": id_est, "alcance_cursos": alcance}
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
        return c

    c.como = como
    yield c
    app.dependency_overrides.clear()


ESCRITURAS = [
    ("post", "/suspensiones?establecimiento_id=17", SUSPENSION),
    ("post", "/suspensiones/1/rex", REX),
    ("post", "/suspensiones/1/rechazo", RECHAZO),
    ("delete", "/suspensiones/1", None),
    ("post", "/suspensiones/1/recuperaciones", RECUPERACION),
    ("put", "/suspensiones/1/recuperaciones/3", {"realizada": True}),
    ("delete", "/suspensiones/1/recuperaciones/3", None),
]


def llamar(c, metodo, ruta, cuerpo):
    return getattr(c, metodo)(ruta, **({"json": cuerpo} if cuerpo is not None else {}))


def test_director_registra_en_su_colegio_y_el_usuario_sale_del_jwt(cliente):
    r = cliente.como("Colegio").post("/suspensiones", json=SUSPENSION)
    assert r.status_code == 200
    nombre, args, _ = cliente.llamadas[-1]
    assert nombre == "registrar" and args[0] == 17 and args[-1] == 9


def test_director_no_registra_en_otro_colegio(cliente):
    r = cliente.como("Colegio").post("/suspensiones?establecimiento_id=99", json=SUSPENSION)
    assert r.status_code == 403
    assert not cliente.llamadas


def test_ti_registra_en_cualquier_colegio(cliente):
    r = cliente.como("admin_slep", id_est=None).post("/suspensiones?establecimiento_id=99", json=SUSPENSION)
    assert r.status_code == 200
    assert cliente.llamadas[-1][1][0] == 99


def test_ti_sin_establecimiento_recibe_422(cliente):
    assert cliente.como("admin_slep", id_est=None).post("/suspensiones", json=SUSPENSION).status_code == 422


@pytest.mark.parametrize("metodo,ruta,cuerpo", ESCRITURAS)
def test_director_y_ti_pueden_escribir_en_su_colegio(cliente, metodo, ruta, cuerpo):
    for rol in ("Colegio", "admin_slep"):
        assert llamar(cliente.como(rol), metodo, ruta, cuerpo).status_code == 200, (rol, ruta)


@pytest.mark.parametrize("rol", ROLES_QUE_NO_ESCRIBEN)
@pytest.mark.parametrize("metodo,ruta,cuerpo", ESCRITURAS)
def test_los_demas_roles_reciben_403_al_escribir(cliente, rol, metodo, ruta, cuerpo):
    r = llamar(cliente.como(rol), metodo, ruta, cuerpo)
    assert r.status_code == 403, (rol, ruta)
    assert not cliente.llamadas


@pytest.mark.parametrize("ruta_est", [17])
def test_director_de_otro_colegio_no_modifica_una_suspension_ajena(cliente, ruta_est):
    r = llamar(cliente.como("Colegio", id_est=5), "post", "/suspensiones/1/rex", REX)
    assert r.status_code == 403
    assert not cliente.llamadas


def test_el_listado_lo_ve_quien_ve_academico_en_su_colegio(cliente):
    for rol in ("Colegio", "Matriculador", "Visualizador_Colegio", "Docente_Jefe", "admin_slep"):
        assert cliente.como(rol).get("/suspensiones?anio=2027&establecimiento_id=17").status_code == 200, rol
    assert cliente.como("Colegio").get("/suspensiones?anio=2027&establecimiento_id=99").status_code == 403


@pytest.mark.parametrize("rol", ROLES_SEGUIMIENTO)
def test_seguimiento_lo_ven_los_perfiles_slep(cliente, rol):
    c = cliente.como(rol, id_est=None)
    assert c.get("/suspensiones/seguimiento?anio=2027").status_code == 200
    assert c.get("/suspensiones/seguimiento/exportar?anio=2027").status_code == 200


def test_seguimiento_exportado_queda_en_auditoria(cliente):
    cliente.como("UATP", id_est=None).get("/suspensiones/seguimiento/exportar?anio=2027")
    assert cliente.llamadas[-1][0] == "exportacion"
    assert cliente.llamadas[-1][1][1] == "seguimiento_suspensiones"


@pytest.mark.parametrize("rol", ["Colegio", "Visualizador_Colegio", "Matriculador", "Docente_Jefe"])
def test_seguimiento_da_403_a_los_perfiles_de_colegio(cliente, rol):
    c = cliente.como(rol)
    assert c.get("/suspensiones/seguimiento?anio=2027").status_code == 403
    assert c.get("/suspensiones/seguimiento/exportar?anio=2027").status_code == 403


def test_estado_invalido_en_el_filtro_da_422(cliente):
    assert cliente.como("UATP", id_est=None).get("/suspensiones/seguimiento?anio=2027&estado=otro").status_code == 422


def test_campos_obligatorios_vacios_dan_422(cliente):
    c = cliente.como("Colegio")
    assert c.post("/suspensiones", json={**SUSPENSION, "oficio_numero": ""}).status_code == 422
    assert c.post("/suspensiones", json={**SUSPENSION, "motivo": ""}).status_code == 422
    assert c.post("/suspensiones/1/rechazo", json={"motivo_rechazo": ""}).status_code == 422
    assert c.post("/suspensiones/1/rex", json={"rex_numero": ""}).status_code == 422


def test_quien_escribe_coincide_con_quien_configura_el_calendario():
    todos = ("admin_slep", "UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Colegio", "Matriculador",
             "Visualizador_Colegio", "Docente_Jefe")
    assert {r for r in todos if roles.puede_configurar_calendario(r)} == {"Colegio", "admin_slep"}
