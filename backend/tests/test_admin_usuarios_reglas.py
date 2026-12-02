"""Reglas y permisos de la API /admin (sin BD): validaciones puras + TestClient con servicios simulados."""
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import roles
import security
from routers import admin_usuarios as router_admin
from routers import auth as router_auth
from services import admin_usuarios_service as svc


def _codigo(fn, *args, **kw):
    with pytest.raises(HTTPException) as e:
        fn(*args, **kw)
    return e.value.status_code


# ------------------------------------------------------------------ reglas puras
def test_correo_institucional_ok_y_normalizado():
    assert svc.normalizar_correo("  Ana.Perez@SlepValparaiso.cl ") == "ana.perez@slepvalparaiso.cl"


@pytest.mark.parametrize("correo", ["", None, "ana@gmail.com", "ana@slepvalparaiso.cl.evil.com", "sin-arroba", "@slepvalparaiso.cl"])
def test_correo_fuera_de_dominio_422(correo):
    assert _codigo(svc.normalizar_correo, correo) == 422


def test_uatp_no_puede_asignar_roles_slep():
    for rol in (roles.ADMIN_SLEP, roles.UATP, roles.VISUALIZADOR_SLEP):
        assert _codigo(svc.validar_rol_colegio, roles.UATP, rol) == 403


def test_uatp_asigna_roles_de_colegio():
    for rol in roles.ROLES_COLEGIO_ASIGNABLES:
        assert svc.validar_rol_colegio(roles.UATP, rol) == rol
    assert svc.validar_rol_colegio(roles.UATP, "profesor_jefe") == roles.DOCENTE_JEFE  # alias


def test_rol_desconocido_422_y_ti_no_usa_rol_slep_como_acceso_de_colegio():
    assert _codigo(svc.validar_rol_colegio, roles.UATP, "Superman") == 422
    assert _codigo(svc.validar_rol_colegio, roles.ADMIN_SLEP, roles.UATP) == 422


def test_roles_sin_permiso_no_asignan_nada():
    for actor in (roles.MATRICULADOR, roles.DOCENTE_JEFE, roles.COLEGIO, roles.VISUALIZADOR_COLEGIO, roles.VISUALIZADOR_SLEP):
        assert _codigo(svc.validar_rol_colegio, actor, roles.COLEGIO) == 403


def test_solo_ti_asigna_roles_slep():
    assert svc.validar_rol_slep(roles.ADMIN_SLEP, "uatp") == roles.UATP
    assert _codigo(svc.validar_rol_slep, roles.UATP, roles.UATP) == 403
    assert _codigo(svc.validar_rol_slep, roles.ADMIN_SLEP, roles.COLEGIO) == 422


def test_docente_jefe_exige_al_menos_un_curso():
    assert _codigo(svc.validar_cursos_para_rol, roles.DOCENTE_JEFE, []) == 422
    svc.validar_cursos_para_rol(roles.DOCENTE_JEFE, [{"anio": 2027, "curso": "1° Medio A"}])
    svc.validar_cursos_para_rol(roles.DOCENTE_JEFE, [], exigir_si_docente=False)


def test_matriculador_acepta_cursos_pero_colegio_y_visualizador_no():
    cursos = [{"anio": 2027, "curso": "1° Medio A"}]
    svc.validar_cursos_para_rol(roles.MATRICULADOR, cursos)
    svc.validar_cursos_para_rol(roles.MATRICULADOR, [])
    assert _codigo(svc.validar_cursos_para_rol, roles.COLEGIO, cursos) == 422
    assert _codigo(svc.validar_cursos_para_rol, roles.VISUALIZADOR_COLEGIO, cursos) == 422


def test_resolver_cursos_normaliza_y_rechaza_inexistentes():
    existentes = [(2027, "1° Medio A", 310), (2027, "1° Medio B", 310)]
    res = svc.resolver_cursos([{"anio": 2027, "curso": "1º MEDIO  a"}, {"anio": 2027, "curso": "1° Medio A"}], existentes)
    assert len(res) == 1 and res[0][0] == 2027 and res[0][2] == "1° Medio A" and res[0][3] == 310
    assert _codigo(svc.resolver_cursos, [{"anio": 2027, "curso": "2° Medio A"}], existentes) == 422
    assert _codigo(svc.resolver_cursos, [{"anio": 2026, "curso": "1° Medio A"}], existentes) == 422


def test_deduplicar_cursos_por_clave():
    res = svc.deduplicar_cursos([("1° Medio B", 310), ("1° medio a", 310), ("1º MEDIO A", 310)])
    assert [c["etiqueta"] for c in res] == ["1° Medio A", "1° Medio B"]


def test_no_autodesactivacion_ni_autocambio_de_rol():
    assert _codigo(svc.validar_no_autoedicion, "Yo@x.cl", "yo@x.cl", desactiva=True) == 409
    assert _codigo(svc.validar_no_autoedicion, "yo@x.cl", "yo@x.cl", cambia_rol=True) == 409
    svc.validar_no_autoedicion("yo@x.cl", "otro@x.cl", desactiva=True, cambia_rol=True)
    svc.validar_no_autoedicion("yo@x.cl", "yo@x.cl")


def test_ultimo_admin_activo():
    assert _codigo(svc.validar_no_ultimo_admin, []) == 409
    assert _codigo(svc.validar_no_ultimo_admin, ["UATP", "Colegio"]) == 409
    svc.validar_no_ultimo_admin(["UATP", "admin_slep"])
    svc.validar_no_ultimo_admin(["SLEP"])  # alias legado de admin_slep


def test_correo_con_perfil_slep_no_es_acceso_de_colegio():
    assert _codigo(svc.validar_correo_no_es_slep, "Visualizador_SLEP") == 409
    assert _codigo(svc.validar_correo_no_es_slep, "admin_slep") == 409
    svc.validar_correo_no_es_slep("Colegio")
    svc.validar_correo_no_es_slep(None)


def test_campos_cambiados():
    assert svc.campos_cambiados({"rol": "a", "x": 1}, {"rol": "b", "x": 1}) == ["rol"]
    assert svc.campos_cambiados(None, {"rol": "b"}) == ["rol"]


# ------------------------------------------------------------------ permisos por router
def _usuario(rol, sub="actor@slepvalparaiso.cl", id_est=None):
    return {"sub": sub, "rol": rol, "id_usuario": 1, "id_establecimiento": id_est, "alcance_cursos": None}


def _cliente(usuario):
    app = FastAPI()
    app.include_router(router_admin.router)
    app.include_router(router_auth.router)
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
    return TestClient(app)


@pytest.fixture
def servicios(monkeypatch):
    """Simula todas las operaciones de BD: ningún test abre una conexión."""
    vacio = {"items": [], "total": 0, "page": 1, "page_size": 50}
    monkeypatch.setattr(svc, "listar_accesos", lambda *a, **k: vacio)
    monkeypatch.setattr(svc, "obtener_catalogo", lambda actor: {"roles_asignables": []})
    monkeypatch.setattr(svc, "listar_usuarios_slep", lambda q=None: [])
    monkeypatch.setattr(svc, "listar_cursos", lambda *a, **k: [])
    monkeypatch.setattr(svc, "obtener_historial", lambda *a, **k: [])
    monkeypatch.setattr(svc, "crear_acceso", lambda actor, datos: {"id": 1, "datos": datos})
    monkeypatch.setattr(svc, "obtener_cursos_alcance", lambda u: {"cursos": None})
    monkeypatch.setattr(router_admin.email_service, "enviar_correo_prueba", lambda d: (True, "ok"))


SOLO_TI = [("get", "/admin/usuarios-slep"), ("get", "/admin/estado-correo"), ("post", "/admin/correo-prueba")]
GESTION = [("get", "/admin/accesos"), ("get", "/admin/catalogo"), ("get", "/admin/historial?correo=a@slepvalparaiso.cl"),
           ("get", "/admin/cursos?id_establecimiento=17&anio=2027")]


def _llamar(c, metodo, ruta):
    return c.request(metodo.upper(), ruta, json={} if metodo == "post" else None)


@pytest.mark.parametrize("metodo,ruta", SOLO_TI)
def test_uatp_recibe_403_en_rutas_solo_ti(servicios, metodo, ruta):
    assert _llamar(_cliente(_usuario(roles.UATP)), metodo, ruta).status_code == 403


@pytest.mark.parametrize("metodo,ruta", SOLO_TI)
def test_ti_recibe_200_en_rutas_solo_ti(servicios, metodo, ruta):
    assert _llamar(_cliente(_usuario(roles.ADMIN_SLEP)), metodo, ruta).status_code == 200


@pytest.mark.parametrize("metodo,ruta", GESTION)
@pytest.mark.parametrize("rol", [roles.ADMIN_SLEP, roles.UATP])
def test_ti_y_uatp_gestionan_accesos(servicios, metodo, ruta, rol):
    assert _llamar(_cliente(_usuario(rol)), metodo, ruta).status_code == 200


@pytest.mark.parametrize("metodo,ruta", GESTION)
@pytest.mark.parametrize("rol", [roles.MATRICULADOR, roles.DOCENTE_JEFE, roles.COLEGIO,
                                 roles.VISUALIZADOR_COLEGIO, roles.VISUALIZADOR_SLEP])
def test_otros_perfiles_reciben_403_en_accesos(servicios, metodo, ruta, rol):
    assert _llamar(_cliente(_usuario(rol, id_est=17)), metodo, ruta).status_code == 403


def test_post_accesos_403_para_matriculador_y_200_para_uatp(servicios):
    cuerpo = {"correo": "a@slepvalparaiso.cl", "id_establecimiento": 17, "rol": "Colegio"}
    assert _cliente(_usuario(roles.MATRICULADOR, id_est=17)).post("/admin/accesos", json=cuerpo).status_code == 403
    r = _cliente(_usuario(roles.UATP)).post("/admin/accesos", json=cuerpo)
    assert r.status_code == 200 and r.json()["datos"]["rol"] == "Colegio"


def test_uatp_creando_admin_slep_como_acceso_recibe_403_real(monkeypatch):
    """Sin simular el servicio: la regla corta antes de abrir cualquier conexión."""
    cuerpo = {"correo": "a@slepvalparaiso.cl", "id_establecimiento": 17, "rol": "admin_slep"}
    assert _cliente(_usuario(roles.UATP)).post("/admin/accesos", json=cuerpo).status_code == 403


def test_correo_fuera_de_dominio_es_422_real():
    cuerpo = {"correo": "a@gmail.com", "id_establecimiento": 17, "rol": "Colegio"}
    assert _cliente(_usuario(roles.UATP)).post("/admin/accesos", json=cuerpo).status_code == 422


def test_docente_jefe_sin_cursos_es_422_real():
    cuerpo = {"correo": "a@slepvalparaiso.cl", "id_establecimiento": 17, "rol": "Docente_Jefe", "cursos": []}
    assert _cliente(_usuario(roles.UATP)).post("/admin/accesos", json=cuerpo).status_code == 422


def test_colegio_con_cursos_es_422_real():
    cuerpo = {"correo": "a@slepvalparaiso.cl", "id_establecimiento": 17, "rol": "Colegio",
              "cursos": [{"anio": 2027, "curso": "1° Medio A"}]}
    assert _cliente(_usuario(roles.UATP)).post("/admin/accesos", json=cuerpo).status_code == 422


def test_uatp_no_crea_usuarios_slep_ni_con_servicio_real():
    cuerpo = {"correo": "a@slepvalparaiso.cl", "nombre": "Ana Pérez", "rol": "UATP"}
    assert _cliente(_usuario(roles.UATP)).post("/admin/usuarios-slep", json=cuerpo).status_code == 403


def test_correo_prueba_rechaza_destino_externo():
    c = _cliente(_usuario(roles.ADMIN_SLEP))
    assert c.post("/admin/correo-prueba", json={"destino": "alguien@gmail.com"}).status_code == 422


def test_auth_alcance_disponible_para_cualquier_autenticado(servicios):
    assert _cliente(_usuario(roles.DOCENTE_JEFE, id_est=17)).get("/auth/alcance").json() == {"cursos": None}
