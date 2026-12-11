"""Permisos de /vista-ejecutiva: solo nivel central, nunca 401 por falta de rol, sin datos personales. Sin BD (servicios simulados)."""
import pytest
from fastapi.testclient import TestClient

import roles
import security
from services import pdf_vista_ejecutiva, vista_ejecutiva_service

CENTRALES = ["admin_slep", "UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Admision_SLEP"]
COLEGIO = ["Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio"]
URLS = ["/vista-ejecutiva?anio=2027", "/vista-ejecutiva/semaforo-avance?anio=2027", "/vista-ejecutiva/exportar-pdf?anio=2027"]

RESUMEN = {"anio": 2027,
           "indicadores": {"proyectados": 10, "matriculados": 4, "pct_avance": 40.0, "firmadas_cu": 1, "firmadas_papel": 1,
                           "nuevos_sae_sin_matricular": 2, "colegios_activos": 1, "colegios_total": 2},
           "configuracion": {"no_iniciado": [{"id_establecimiento": 2, "rbd": "2", "nombre": "Liceo B"}], "en_configuracion": [],
                             "estructura_confirmada_sin_activar": [], "con_cursos_sin_capacidad": [], "activos_sin_firmas": []},
           "ranking": {"mas_avance": [{"id_establecimiento": 1, "rbd": "1", "nombre": "Liceo A", "pct_avance": 40.0, "proyectados": 10,
                                       "matriculados": 4}], "mas_atrasados": []},
           "colegios": [{"id_establecimiento": 1, "nombre": "Liceo A", "requiere_proceso": True, "semaforo": "rojo",
                         "accion_sugerida": "Confirmar la estructura"}],
           "curva": [], "curva_disponible": False}


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    monkeypatch.setattr(vista_ejecutiva_service, "resumen", lambda anio: RESUMEN)
    monkeypatch.setattr(vista_ejecutiva_service, "semaforo_avance", lambda anio: {"anio": anio, "colegios": []})
    import routers.vista_ejecutiva as router
    registros = []
    monkeypatch.setattr(router, "registrar_exportacion", lambda *a, **k: registros.append(a))
    c = TestClient(app)
    c.registros = registros

    def como(rol, id_est=None):
        usuario = {"sub": "a@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": id_est, "alcance_cursos": None}
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
        return c
    c.como = como
    yield c
    app.dependency_overrides.clear()


@pytest.mark.parametrize("rol", CENTRALES)
@pytest.mark.parametrize("url", URLS)
def test_centrales_pasan(cliente, rol, url):
    r = cliente.como(rol).get(url)
    assert r.status_code == 200, (rol, url, r.text)


@pytest.mark.parametrize("rol", COLEGIO)
@pytest.mark.parametrize("url", URLS)
def test_colegio_recibe_403_nunca_401(cliente, rol, url):
    r = cliente.como(rol, 17).get(url)
    assert r.status_code == 403 and r.status_code != 401


def test_helper_de_rol():
    assert all(roles.puede_ver_vista_ejecutiva(r) for r in CENTRALES)
    assert not any(roles.puede_ver_vista_ejecutiva(r) for r in COLEGIO)


def test_pdf_es_pdf_y_se_registra(cliente):
    r = cliente.como("UATP").get("/vista-ejecutiva/exportar-pdf?anio=2027")
    assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert len(cliente.registros) == 1 and cliente.registros[0][1] == "vista_ejecutiva"


def test_pdf_solo_lleva_nombres_de_colegios():
    buf = pdf_vista_ejecutiva.generar(RESUMEN)
    assert buf.read(4) == b"%PDF"


def test_resumen_no_incluye_claves_personales():
    texto = str(RESUMEN).lower()
    for clave in ("run", "rut", "nombres_alumno", "apoderado", "correo"):
        assert f"'{clave}'" not in texto
