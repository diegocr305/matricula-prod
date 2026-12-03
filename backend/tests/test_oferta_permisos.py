"""Permisos de /oferta: quien escribe, multi-tenant, monitoreo SLEP y curso-destino. Sin BD (servicios simulados)."""
import io
import pytest
from fastapi.testclient import TestClient
import security
from services import oferta_service

FILA = {"cod_tipo_ensenanza": 110, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1 basico A",
        "reconocimiento_oficial": True, "rex_reconocimiento_numero": "REX 5", "capacidad_autorizada": 40, "cupos_ofrecidos": 35}
CUERPO = {"anio": 2027, "filas": [FILA]}
ROLES_QUE_NO_ESCRIBEN = ["UATP", "Planificacion_SLEP", "Visualizador_SLEP", "Visualizador_Colegio", "Matriculador", "Docente_Jefe"]
ROLES_MONITOREO = ["admin_slep", "UATP", "Planificacion_SLEP", "Visualizador_SLEP"]
ROLES_CENTRALES = ROLES_MONITOREO


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    llamadas = []

    def registrar(nombre, resultado):
        def falso(*a, **k):
            llamadas.append((nombre, a, k))
            return resultado
        return falso

    monkeypatch.setattr(oferta_service, "listar_oferta", registrar("listar", []))
    monkeypatch.setattr(oferta_service, "guardar_oferta", registrar("guardar", {"guardadas": 1}))
    monkeypatch.setattr(oferta_service, "copiar_anio_anterior", registrar("copiar", {"copiadas": 0, "anio_origen": 2026}))
    monkeypatch.setattr(oferta_service, "monitoreo", registrar("monitoreo", {"anio": 2027, "filas": [], "colegios": [], "conteos": {}}))
    monkeypatch.setattr(oferta_service, "generar_excel_monitoreo", lambda d, m: (io.BytesIO(b"PK"), 0))
    monkeypatch.setattr(oferta_service, "estado_curso_destino", registrar("destino", {"estado": "sin_datos", "avisos": []}))
    import routers.oferta as router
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


def test_director_guarda_en_su_colegio_y_el_usuario_sale_del_jwt(cliente):
    r = cliente.como("Colegio").put("/oferta", json=CUERPO)
    assert r.status_code == 200
    nombre, args, _ = cliente.llamadas[-1]
    assert nombre == "guardar" and args[0] == 17 and args[1] == 2027 and args[-1] == 9


def test_director_no_guarda_en_otro_colegio(cliente):
    r = cliente.como("Colegio").put("/oferta?establecimiento_id=99", json=CUERPO)
    assert r.status_code == 403 and not cliente.llamadas


def test_ti_guarda_en_cualquier_colegio(cliente):
    r = cliente.como("admin_slep", id_est=None).put("/oferta?establecimiento_id=99", json=CUERPO)
    assert r.status_code == 200 and cliente.llamadas[-1][1][0] == 99


def test_ti_sin_establecimiento_recibe_422(cliente):
    assert cliente.como("admin_slep", id_est=None).put("/oferta", json=CUERPO).status_code == 422


@pytest.mark.parametrize("rol", ROLES_QUE_NO_ESCRIBEN)
def test_los_demas_perfiles_no_escriben(cliente, rol):
    c = cliente.como(rol)
    assert c.put("/oferta?establecimiento_id=17", json=CUERPO).status_code == 403
    assert c.post("/oferta/copiar-anio-anterior?establecimiento_id=17", json={"anio": 2027}).status_code == 403
    assert not [x for x in cliente.llamadas if x[0] in ("guardar", "copiar")]


def test_director_copia_anio_anterior(cliente):
    assert cliente.como("Colegio").post("/oferta/copiar-anio-anterior", json={"anio": 2027}).status_code == 200
    assert cliente.llamadas[-1][0] == "copiar"


def test_visualizador_colegio_lee_su_colegio_en_solo_lectura(cliente):
    r = cliente.como("Visualizador_Colegio").get("/oferta?anio=2027")
    assert r.status_code == 200 and r.json()["puede_escribir"] is False
    assert cliente.como("Visualizador_Colegio").get("/oferta?anio=2027&establecimiento_id=99").status_code == 403


def test_director_lee_y_puede_escribir(cliente):
    assert cliente.como("Colegio").get("/oferta?anio=2027").json()["puede_escribir"] is True


@pytest.mark.parametrize("rol", ["Matriculador", "Docente_Jefe"])
def test_matriculador_y_docente_jefe_no_ven_oferta(cliente, rol):
    assert cliente.como(rol).get("/oferta?anio=2027").status_code == 403


@pytest.mark.parametrize("rol", ROLES_MONITOREO)
def test_perfiles_centrales_ven_y_exportan_monitoreo_sin_escribir(cliente, rol):
    c = cliente.como(rol, id_est=None)
    assert c.get("/oferta/monitoreo?anio=2027").status_code == 200
    assert c.get("/oferta/monitoreo/exportar?anio=2027").status_code == 200
    assert cliente.llamadas[-1][0] == "exportacion"
    if rol != "admin_slep":
        assert c.put("/oferta?establecimiento_id=17", json=CUERPO).status_code == 403


@pytest.mark.parametrize("rol", ["Colegio", "Visualizador_Colegio", "Matriculador", "Docente_Jefe"])
def test_perfiles_de_colegio_no_acceden_al_monitoreo(cliente, rol):
    c = cliente.como(rol)
    assert c.get("/oferta/monitoreo?anio=2027").status_code == 403
    assert c.get("/oferta/monitoreo/exportar?anio=2027").status_code == 403
    assert not cliente.llamadas


def test_semaforo_invalido_da_422(cliente):
    assert cliente.como("UATP", id_est=None).get("/oferta/monitoreo?anio=2027&semaforo=azul").status_code == 422


def test_curso_destino_accesible_a_matriculador_de_su_colegio(cliente):
    r = cliente.como("Matriculador").get("/oferta/curso-destino?anio=2027&curso=1%C2%B0%20Basico%20A")
    assert r.status_code == 200
    assert cliente.llamadas[-1][1][0] == 17


def test_curso_destino_403_en_otro_colegio(cliente):
    r = cliente.como("Matriculador").get("/oferta/curso-destino?anio=2027&curso=1A&establecimiento_id=99")
    assert r.status_code == 403 and not cliente.llamadas


def test_curso_destino_con_docente_jefe_acotado_funciona(cliente):
    r = cliente.como("Docente_Jefe", alcance=frozenset({(2027, "1 basico a")})).get("/oferta/curso-destino?anio=2027&curso=1A")
    assert r.status_code == 200


def test_curso_destino_para_slep_exige_establecimiento(cliente):
    c = cliente.como("admin_slep", id_est=None)
    assert c.get("/oferta/curso-destino?anio=2027&curso=1A").status_code == 422
    assert c.get("/oferta/curso-destino?anio=2027&curso=1A&establecimiento_id=17").status_code == 200
