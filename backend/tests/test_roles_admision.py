"""Rol Admision_SLEP (encargada del SAE del SLEP): matriz de permisos. Lógica pura y routers con servicios simulados, sin BD."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import apply_rol_admision_migration as mig_rol
import roles
import security
from services import admin_usuarios_service as adm
from services import anulacion_matricula_service as anul
from services import matricula_service
from services import proceso_anual_service as proceso
from services import sae_service
from services import seguridad_service

ROL = "Admision_SLEP"


class _Llego(Exception):
    """El permiso pasó y el código intentó abrir la BD (que en el test no existe)."""


def _sin_bd(monkeypatch, *modulos):
    def falsa(*a, **k):
        raise _Llego()
    for m in modulos:
        monkeypatch.setattr(m, "get_db_connection", falsa)


def usuario(rol=ROL, id_est=None):
    return {"sub": "angeline@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": id_est, "alcance_cursos": None}


# ------------------------------------------------------------------ catálogo
def test_es_nivel_central_que_escribe():
    assert roles.es_slep(ROL) and roles.puede_escribir(ROL)
    assert roles.canonico("admisión slep") == ROL
    assert roles.etiqueta_rol(ROL) == "Admisión SLEP"
    assert roles.descripcion_rol(ROL)


def test_pestanas_como_visualizador_slep_sin_usuarios():
    assert set(roles.pestanas_de(ROL)) == set(roles.pestanas_de("Visualizador_SLEP"))
    assert not roles.puede_ver_pestana(ROL, roles.TAB_USUARIOS)
    assert roles.puede_ver_pestana(ROL, roles.TAB_MATRICULAS)
    assert roles.puede_ver_pestana(ROL, roles.TAB_DOCUMENTOS)


def test_helpers_que_si_incluyen_al_rol():
    for f in (roles.puede_anular_matricula, roles.puede_cargar_lista_sae, roles.puede_ver_resumen_sae,
              roles.puede_autorizar_excepcion_sae, roles.puede_matricular_sobre_capacidad, roles.opera_en_cualquier_colegio):
        assert f(ROL) is True, f.__name__
    assert roles.puede_ver_oferta_global(ROL) is True  # lectura del monitoreo, como el resto del nivel central


def test_helpers_que_lo_excluyen():
    for f in (roles.puede_gestionar_accesos_colegio, roles.puede_gestionar_usuarios_slep, roles.es_ti,
              roles.puede_confirmar_proceso_anual, roles.puede_registrar_oferta, roles.puede_configurar_calendario,
              roles.puede_tomar_asistencia, roles.puede_solicitar_excepcion_sae, roles.puede_solicitar_anulacion,
              roles.puede_solicitar_acceso_equipo):
        assert f(ROL) is False, f.__name__
    assert roles.roles_asignables_por(ROL) == []


def test_uatp_y_otros_no_ganan_permisos():
    for r in ("UATP", "Visualizador_SLEP", "Planificacion_SLEP"):
        assert not roles.puede_anular_matricula(r)
        assert not roles.puede_autorizar_excepcion_sae(r)
        assert not roles.opera_en_cualquier_colegio(r)
    assert roles.puede_cargar_lista_sae("UATP")


# ------------------------------------------------------------------ asignación
def test_solo_ti_lo_asigna():
    assert ROL in roles.ROLES_SLEP_ASIGNABLES
    assert ROL not in roles.ROLES_COLEGIO_ASIGNABLES
    assert ROL in roles.roles_asignables_por("admin_slep")
    assert ROL not in roles.roles_asignables_por("UATP")
    assert adm.validar_rol_slep(roles.ADMIN_SLEP, "admision slep") == ROL
    with pytest.raises(HTTPException) as e:
        adm.validar_rol_slep(roles.UATP, ROL)
    assert e.value.status_code == 403


def test_no_es_acceso_de_colegio_ni_por_carga_masiva():
    for actor, esperado in ((roles.ADMIN_SLEP, 422), (roles.UATP, 403)):
        with pytest.raises(HTTPException) as e:
            adm.validar_rol_colegio(actor, ROL)
        assert e.value.status_code == esperado


def test_migracion_admite_el_rol():
    import apply_acceso_curso_migration as base
    assert "admision_slep" in base.valores_rol_permitidos()
    assert "admisión slep" in base.valores_rol_permitidos()
    assert mig_rol.definicion_admite_admision("CHECK (lower(rol) IN ('uatp','admision_slep'))")
    assert not mig_rol.definicion_admite_admision("CHECK (lower(rol) IN ('uatp'))")
    assert "admision_slep" in base.sql_check_rol("usuario")
    assert "admision_slep" in base.sql_check_rol("acceso_establecimiento")


def test_migracion_dry_run_por_defecto_y_sin_datos():
    import inspect
    fuente = inspect.getsource(mig_rol.main)
    assert '"--apply" in sys.argv' in fuente
    for prohibido in ("INSERT INTO", "UPDATE ", "DELETE FROM"):
        assert prohibido not in fuente.upper().replace("DROP CONSTRAINT", "")


def test_desactivar_accesos_no_apaga_al_usuario_central():
    import inspect
    assert "admision_slep" in inspect.getsource(adm._desactivar_usuario_sin_accesos)


# ------------------------------------------------------------------ multi-tenant
def test_no_queda_acotado_a_un_colegio():
    assert matricula_service._es_usuario_acotado(usuario()) is False
    assert matricula_service._es_usuario_acotado(usuario("Matriculador", 17)) is True
    assert security.validar_acceso_colegio(25, usuario()) == 25  # puede indicar cualquier colegio


def test_anulacion_opera_en_otro_colegio():
    fila = (1, 2, 99, 2027, "1° Medio A", "Activa")
    anul._validar_colegio(usuario(), fila)  # no lanza
    with pytest.raises(HTTPException) as e:
        anul._validar_colegio(usuario("Colegio", 17), fila)
    assert e.value.status_code == 403


def test_anular_pasa_el_permiso_y_uatp_recibe_403(monkeypatch):
    _sin_bd(monkeypatch, anul)
    with pytest.raises(_Llego):
        anul.anular_directo(5, "Error de digitación del registro", usuario())
    for r in ("UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Matriculador"):
        with pytest.raises(HTTPException) as e:
            anul.anular_directo(5, "Error de digitación del registro", usuario(r, 17))
        assert e.value.status_code == 403


def test_aprobar_y_rechazar_solicitudes_de_anulacion(monkeypatch):
    _sin_bd(monkeypatch, anul)
    with pytest.raises(_Llego):
        anul.aprobar(3, usuario(), None)
    with pytest.raises(_Llego):
        anul.rechazar(3, "No corresponde anular", usuario(), None)


def test_carga_sae_en_cualquier_colegio_exige_indicarlo(monkeypatch):
    with pytest.raises(HTTPException) as e:
        sae_service.cargar_lista(usuario(), None, b"x", "Lista.xlsx", False)
    assert e.value.status_code == 422  # pide establecimiento_id, como TI y UATP
    assert sae_service._colegio_efectivo(usuario(), 33) == 33
    assert sae_service._es_ti(usuario()) is True


def test_excepciones_sae_de_cualquier_colegio(monkeypatch):
    _sin_bd(monkeypatch, sae_service)
    with pytest.raises(_Llego):
        sae_service.aprobar_excepcion(4, usuario())
    with pytest.raises(_Llego):
        sae_service.rechazar_excepcion(4, usuario(), "No corresponde por el motivo indicado")
    with pytest.raises(_Llego):
        sae_service.crear_excepcion(usuario(), "12345678-5", 2027, "Fuera del SAE, caso autorizado", 33)
    with pytest.raises(HTTPException) as e:
        sae_service.aprobar_excepcion(4, usuario("UATP"))
    assert e.value.status_code == 403


def test_sobrecupo_no_bloquea_y_el_gate_del_proceso_anual_lo_exime(monkeypatch):
    from services import oferta_service

    class Cur:
        def execute(self, *a, **k):
            raise AssertionError("no debe consultar la oferta")
    oferta_service.exigir_vacante_curso(Cur(), usuario(), 17, 2027, "1° Medio A")
    monkeypatch.setattr(proceso.config, "PROCESO_ANUAL_EXIGE_ACTIVACION", True)
    monkeypatch.setattr(proceso.config, "PROCESO_ANUAL_ANIO_DESDE", 2027)
    proceso.exigir_proceso_activo(Cur(), usuario(), 2027, 17, 310, 1, "A")  # exento: no consulta


def test_reiniciar_pin_es_solo_ti():
    for r in (ROL, "UATP", "Visualizador_SLEP"):
        with pytest.raises(HTTPException) as e:
            seguridad_service.reiniciar_pin(usuario(r), "x@slepvalparaiso.cl")
        assert e.value.status_code == 403


# ------------------------------------------------------------------ rutas
@pytest.fixture
def cliente():
    from main import app
    c = TestClient(app)

    def como(rol=ROL, id_est=None):
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario(rol, id_est)
        return c
    c.como = como
    yield c
    app.dependency_overrides.clear()


RECHAZADAS = [
    ("get", "/admin/accesos", None),
    ("post", "/admin/accesos", {"correo": "x@slepvalparaiso.cl"}),
    ("post", "/admin/accesos/carga-masiva", None),
    ("get", "/admin/usuarios-slep", None),
    ("post", "/admin/usuarios-slep", {"correo": "x@slepvalparaiso.cl", "rol": "UATP"}),
    ("post", "/admin/correo-prueba", {}),
    ("get", "/sige/estado", None),
    ("post", "/sige/probar-semilla", None),
    ("post", "/sige/asistencia/enviar", {}),
    ("post", "/proceso-anual/cerrar?establecimiento_id=17", {"anio": 2027}),
    ("post", "/proceso-anual/activar?establecimiento_id=17", {"anio": 2027}),
    ("post", "/proceso-anual/iniciar?establecimiento_id=17", {"anio": 2027}),
    ("put", "/proceso-anual/estructura?establecimiento_id=17", {"anio": 2027, "filas": [], "confirmar": True}),
    ("post", "/proceso-anual/sae-no-aplica?establecimiento_id=17", {"anio": 2027, "motivo": "Colegio sin niveles con SAE"}),
    ("put", "/oferta?establecimiento_id=17", {"anio": 2027, "filas": []}),
    ("post", "/oferta/copiar-anio-anterior?establecimiento_id=17", {"anio": 2027}),
    ("put", "/academico/asistencia/dia", {"curso_id": 1, "fecha": "2027-03-10", "alumnos": []}),
    ("put", "/academico/regimen?anio=2027&establecimiento_id=17", {"regimen": "semestral", "con_jec": False, "epja": False, "receso_invierno_trimestral": False, "rex_numero": "1"}),
]


@pytest.mark.parametrize("metodo,url,cuerpo", RECHAZADAS)
def test_rutas_rechazadas_con_403(cliente, metodo, url, cuerpo):
    c = cliente.como()
    r = getattr(c, metodo)(url, json=cuerpo) if cuerpo is not None else getattr(c, metodo)(url)
    assert r.status_code != 401, (url, r.text)
    assert r.status_code in (403, 422), (url, r.status_code, r.text)  # 422: el cuerpo se valida antes del permiso


def test_admin_y_sige_y_cierre_son_403_exactos(cliente):
    c = cliente.como()
    assert c.get("/admin/accesos").status_code == 403
    assert c.get("/admin/usuarios-slep").status_code == 403
    assert c.get("/sige/estado").status_code == 403
    assert c.post("/proceso-anual/cerrar?establecimiento_id=17", json={"anio": 2027}).status_code == 403
    assert c.post("/proceso-anual/activar?establecimiento_id=17", json={"anio": 2027}).status_code == 403
    assert c.put("/oferta?establecimiento_id=17", json={"anio": 2027, "filas": []}).status_code == 403


def test_carga_historica_sige_y_capacidades_son_solo_ti(cliente):
    c = cliente.como()
    r = c.post("/matriculas/carga-masiva", files=[("archivos", ("a.xlsx", b"x"))])
    assert r.status_code == 403
    r = c.post("/establecimientos/cargar-capacidades", data={"anio_escolar": 2027}, files={"archivo": ("a.xlsx", b"x")})
    assert r.status_code == 403


def test_rutas_permitidas_llegan_al_servicio(cliente, monkeypatch):
    from routers import anulacion_matricula, sae
    vistos = []
    monkeypatch.setattr(anulacion_matricula.servicio, "anular_directo", lambda *a, **k: vistos.append("anular") or {"ok": True})
    monkeypatch.setattr(sae.servicio, "cargar_lista", lambda *a, **k: vistos.append("cargar") or {"ok": True})
    monkeypatch.setattr(sae.servicio, "crear_excepcion", lambda *a, **k: vistos.append("excepcion") or {"ok": True})
    c = cliente.como()
    assert c.post("/anulaciones/matricula/5", json={"motivo": "Error de digitación del registro"}).status_code == 200
    assert c.post("/sae/carga?establecimiento_id=17", files={"archivo": ("a.xlsx", b"x")}).status_code == 200
    assert c.post("/sae/excepciones", json={"run": "12345678-5", "anio": 2027, "motivo": "Caso autorizado fuera del SAE",
                                            "establecimiento_id": 17}).status_code == 200
    assert vistos == ["anular", "cargar", "excepcion"]
