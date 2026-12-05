"""Permisos de /proceso-anual: quien activa, multi-tenant, monitoreo solo central y nunca 401. Sin BD (servicios simulados)."""
import io
import pytest
from fastapi.testclient import TestClient
import security
from services import proceso_anual_service as svc
from services import proyeccion_service
FILA = {"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1° Medio A",
        "capacidad_autorizada": 40, "cupos_ofrecidos": 35}
ESTRUCTURA = {"anio": 2027, "filas": [FILA], "confirmar": True}
ROLES_QUE_NO_ESCRIBEN = ["UATP", "Planificacion_SLEP", "Visualizador_SLEP", "Visualizador_Colegio", "Matriculador", "Docente_Jefe"]
ROLES_CENTRALES = ["admin_slep", "UATP", "Planificacion_SLEP", "Visualizador_SLEP"]
ESCRITURAS = [
    ("put", "/proceso-anual/estructura?establecimiento_id=17", ESTRUCTURA),
    ("post", "/proceso-anual/sae-no-aplica?establecimiento_id=17", {"anio": 2027, "motivo": "Colegio sin niveles con SAE"}),
    ("post", "/proceso-anual/iniciar?establecimiento_id=17", {"anio": 2027}),
    ("post", "/proceso-anual/activar?establecimiento_id=17", {"anio": 2027}),
    ("post", "/proceso-anual/reasignar?establecimiento_id=17", {"anio": 2027, "cod_tipo_ensenanza": 310, "cod_grado": 1, "letra_destino": "B"}),
    ("post", "/proceso-anual/matricula/5/repitente", None),
]
@pytest.fixture
def cliente(monkeypatch):
    from main import app
    llamadas = []
    def registrar(nombre, resultado):
        def falso(*a, **k):
            llamadas.append((nombre, a, k))
            return resultado
        return falso
    for nombre in ("guardar_estructura", "declarar_sae_no_aplica", "iniciar", "activar", "cerrar", "reasignar", "marcar_repitente",
                   "leer_estado", "propuesta_estructura"):
        monkeypatch.setattr(svc, nombre, registrar(nombre, {"ok": True}))
    monkeypatch.setattr(proyeccion_service, "proyeccion_colegio", registrar("proyeccion", {"grados": []}))
    monkeypatch.setattr(proyeccion_service, "alertas_colegio", registrar("alertas", {"alertas": []}))
    monkeypatch.setattr(proyeccion_service, "monitoreo_slep", registrar("monitoreo", {"anio": 2027, "colegios": []}))
    monkeypatch.setattr(proyeccion_service, "generar_excel_monitoreo", lambda d, m: (io.BytesIO(b"PK"), 0))
    import routers.proceso_anual as router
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
def enviar(c, metodo, url, cuerpo):
    return getattr(c, metodo)(url, json=cuerpo) if cuerpo is not None else getattr(c, metodo)(url)
@pytest.mark.parametrize("metodo,url,cuerpo", ESCRITURAS)
def test_director_escribe_y_activa_en_su_colegio(cliente, metodo, url, cuerpo):
    r = enviar(cliente.como("Colegio"), metodo, url, cuerpo)
    assert r.status_code == 200, r.text
@pytest.mark.parametrize("metodo,url,cuerpo", ESCRITURAS)
def test_ti_escribe_en_cualquier_colegio(cliente, metodo, url, cuerpo):
    r = enviar(cliente.como("admin_slep", id_est=None), metodo, url.replace("=17", "=99"), cuerpo)
    assert r.status_code == 200, r.text
@pytest.mark.parametrize("rol", ROLES_QUE_NO_ESCRIBEN)
@pytest.mark.parametrize("metodo,url,cuerpo", ESCRITURAS)
def test_los_demas_perfiles_reciben_403_al_escribir(cliente, rol, metodo, url, cuerpo):
    r = enviar(cliente.como(rol), metodo, url, cuerpo)
    assert r.status_code == 403
    assert not cliente.llamadas
@pytest.mark.parametrize("metodo,url,cuerpo", ESCRITURAS[:5])
def test_colegio_ajeno_da_403(cliente, metodo, url, cuerpo):
    r = enviar(cliente.como("Colegio"), metodo, url.replace("=17", "=99"), cuerpo)
    assert r.status_code == 403 and not cliente.llamadas
def test_ti_sin_establecimiento_recibe_422(cliente):
    assert cliente.como("admin_slep", id_est=None).post("/proceso-anual/activar", json={"anio": 2027}).status_code == 422
def test_el_usuario_sale_del_jwt(cliente):
    cliente.como("Colegio").post("/proceso-anual/activar", json={"anio": 2027})
    nombre, args, _ = cliente.llamadas[-1]
    assert nombre == "activar" and args[0]["id_usuario"] == 9 and args[1:] == (2027, 17)
def test_solo_ti_cierra(cliente):
    assert cliente.como("Colegio").post("/proceso-anual/cerrar?establecimiento_id=17", json={"anio": 2027}).status_code == 403
    assert cliente.como("UATP").post("/proceso-anual/cerrar?establecimiento_id=17", json={"anio": 2027}).status_code == 403
    assert cliente.como("admin_slep", id_est=None).post("/proceso-anual/cerrar?establecimiento_id=17", json={"anio": 2027}).status_code == 200
@pytest.mark.parametrize("rol", ["Colegio", "Visualizador_Colegio", "Matriculador", "Docente_Jefe"])
def test_perfiles_de_colegio_leen_el_estado_de_su_colegio(cliente, rol):
    assert cliente.como(rol).get("/proceso-anual/estado?anio=2027").status_code == 200
    assert cliente.como(rol).get("/proceso-anual/estado?anio=2027&establecimiento_id=99").status_code == 403
def test_perfil_acotado_por_curso_solo_ve_estado(cliente):
    c = cliente.como("Docente_Jefe", alcance=frozenset({(2027, "1 medio a")}))
    assert c.get("/proceso-anual/estado?anio=2027").status_code == 200
    for url in ("/proceso-anual/proyeccion?anio=2027", "/proceso-anual/alertas?anio=2027", "/proceso-anual/propuesta?anio=2027"):
        assert c.get(url).status_code == 403, url
    assert c.post("/proceso-anual/reasignar", json={"anio": 2027, "cod_tipo_ensenanza": 310, "cod_grado": 1, "letra_destino": "B"}).status_code == 403
    assert not [x for x in cliente.llamadas if x[0] in ("proyeccion", "alertas", "propuesta_estructura", "reasignar")]
def test_matriculador_sin_alcance_y_visualizador_leen_proyeccion(cliente):
    assert cliente.como("Matriculador").get("/proceso-anual/proyeccion?anio=2027").status_code == 200
    assert cliente.como("Visualizador_Colegio").get("/proceso-anual/alertas?anio=2027").status_code == 200
def test_director_lee_proyeccion_y_propuesta(cliente):
    c = cliente.como("Colegio")
    assert c.get("/proceso-anual/proyeccion?anio=2027").status_code == 200
    assert c.get("/proceso-anual/propuesta?anio=2027").status_code == 200
def test_nivel_central_lee_un_colegio_indicandolo(cliente):
    assert cliente.como("UATP", id_est=None).get("/proceso-anual/proyeccion?anio=2027&establecimiento_id=17").status_code == 200
    assert cliente.como("UATP", id_est=None).get("/proceso-anual/proyeccion?anio=2027").status_code == 422
@pytest.mark.parametrize("rol", ROLES_CENTRALES)
def test_perfiles_centrales_ven_y_exportan_monitoreo(cliente, rol):
    c = cliente.como(rol, id_est=None)
    assert c.get("/proceso-anual/monitoreo?anio=2027").status_code == 200
    assert c.get("/proceso-anual/monitoreo/exportar?anio=2027").status_code == 200
    assert cliente.llamadas[-1][0] == "exportacion" and cliente.llamadas[-1][1][1] == "monitoreo_proceso_anual"
@pytest.mark.parametrize("rol", ["Colegio", "Visualizador_Colegio", "Matriculador", "Docente_Jefe"])
def test_perfiles_de_colegio_no_acceden_al_monitoreo(cliente, rol):
    c = cliente.como(rol)
    assert c.get("/proceso-anual/monitoreo?anio=2027").status_code == 403
    assert c.get("/proceso-anual/monitoreo/exportar?anio=2027").status_code == 403
    assert not cliente.llamadas
def test_nunca_401_con_sesion_valida(cliente):
    for rol in ROLES_CENTRALES + ROLES_QUE_NO_ESCRIBEN + ["Colegio"]:
        c = cliente.como(rol, id_est=17 if rol not in ROLES_CENTRALES else None)
        for metodo, url, cuerpo in ESCRITURAS:
            assert enviar(c, metodo, url, cuerpo).status_code != 401
        for url in ("/proceso-anual/estado?anio=2027", "/proceso-anual/monitoreo?anio=2027", "/proceso-anual/proyeccion?anio=2027"):
            assert c.get(url).status_code != 401
def test_helper_de_rol_y_espejo_de_roles():
    import roles
    assert roles.puede_confirmar_proceso_anual("Colegio") and roles.puede_confirmar_proceso_anual("admin_slep")
    assert roles.puede_confirmar_proceso_anual("COLEGIO") and roles.puede_confirmar_proceso_anual("Director")
    for r in ROLES_QUE_NO_ESCRIBEN:
        assert not roles.puede_confirmar_proceso_anual(r)
