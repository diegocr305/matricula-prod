"""Permisos de /academico: roles, multi-tenant y alcance por curso. Sin BD (servicios simulados + TestClient)."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

import roles
import security
from services import calendario_service, estructura_service

ALCANCE = frozenset({(2027, "1 medio a")})
ROLES_COLEGIO_SIN_EDICION = ["Matriculador", "Visualizador_Colegio", "Docente_Jefe"]
ROLES_SLEP_SIN_EDICION = ["UATP", "Visualizador_SLEP"]
REGIMEN = {"regimen": "trimestral", "con_jec": True, "epja": False, "receso_invierno_trimestral": True, "rex_numero": "55"}
MODIFICACION = {"anio": 2027, "fecha": "2027-04-20", "trabajado": False, "rex_numero": "123", "motivo": "Corte de agua"}


# ------------------------------------------------------------------ catálogo
def test_pestana_academico_por_rol():
    for rol in ("admin_slep", "UATP", "Visualizador_SLEP", "Colegio", "Matriculador", "Visualizador_Colegio", "Docente_Jefe"):
        assert roles.puede_ver_pestana(rol, roles.TAB_ACADEMICO), rol
    assert not roles.puede_ver_pestana("rol_inexistente", roles.TAB_ACADEMICO)


def test_el_tab_academico_no_se_rechaza_a_los_acotados_por_curso():
    assert roles.TAB_ACADEMICO not in security.PESTANAS_SIN_ALCANCE
    for rol in ("Matriculador", "Docente_Jefe"):
        u = {"rol": rol, "alcance_cursos": ALCANCE}
        assert security.requiere_pestana(roles.TAB_ACADEMICO)(usuario_actual=u) is u


def test_quien_toma_asistencia_y_quien_configura():
    assert {r for r in ("admin_slep", "UATP", "Visualizador_SLEP", "Colegio", "Matriculador", "Visualizador_Colegio", "Docente_Jefe")
            if roles.puede_tomar_asistencia(r)} == {"Colegio", "Matriculador", "Docente_Jefe"}
    assert {r for r in ("admin_slep", "UATP", "Visualizador_SLEP", "Colegio", "Matriculador", "Visualizador_Colegio", "Docente_Jefe")
            if roles.puede_configurar_calendario(r)} == {"Colegio", "admin_slep"}
    assert roles.puede_configurar_calendario("director") and not roles.puede_tomar_asistencia(None)


# ------------------------------------------------------------------ endpoints
@pytest.fixture
def cliente(monkeypatch):
    from main import app
    llamadas = []

    def registrar(nombre, resultado):
        def falso(*a, **k):
            llamadas.append((nombre, a, k))
            return resultado
        return falso

    monkeypatch.setattr(calendario_service, "obtener_calendario", registrar("calendario", {"dias": []}))
    monkeypatch.setattr(calendario_service, "obtener_regimen", registrar("regimen", {}))
    monkeypatch.setattr(calendario_service, "guardar_regimen", registrar("guardar_regimen", {"ok": True}))
    monkeypatch.setattr(calendario_service, "agregar_modificacion", registrar("agregar_mod", {"id": 1}))
    monkeypatch.setattr(calendario_service, "eliminar_modificacion", registrar("eliminar_mod", None))
    monkeypatch.setattr(calendario_service, "establecimiento_de_modificacion", lambda i: 17)
    monkeypatch.setattr(estructura_service, "listar_cursos", registrar("cursos", []))
    monkeypatch.setattr(estructura_service, "establecimiento_de_curso", lambda i: 17)
    monkeypatch.setattr(estructura_service, "actualizar_curso", registrar("actualizar_curso", {"id_curso": 5}))
    monkeypatch.setattr(estructura_service, "listar_asignaturas", registrar("asignaturas", []))
    c = TestClient(app)
    c.llamadas = llamadas

    def como(rol, id_est=17, alcance=None):
        usuario = {"sub": "a@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": id_est, "alcance_cursos": alcance}
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
        return c
    c.como = como
    yield c
    app.dependency_overrides.clear()


def test_director_configura_su_colegio(cliente):
    r = cliente.como("Colegio").put("/academico/regimen?anio=2027", json=REGIMEN)
    assert r.status_code == 200
    nombre, args, _ = cliente.llamadas[-1]
    assert nombre == "guardar_regimen" and args[0] == 17 and args[1] == 2027 and args[2] == "trimestral"
    assert args[-1] == 9  # id_usuario sale del JWT


def test_director_no_configura_otro_colegio(cliente):
    r = cliente.como("Colegio").put("/academico/regimen?anio=2027&establecimiento_id=18", json=REGIMEN)
    assert r.status_code == 403
    assert not cliente.llamadas


@pytest.mark.parametrize("rol", ROLES_COLEGIO_SIN_EDICION)
def test_roles_de_colegio_sin_permiso_no_editan(cliente, rol):
    c = cliente.como(rol, alcance=ALCANCE if rol != "Visualizador_Colegio" else None)
    assert c.put("/academico/regimen?anio=2027", json=REGIMEN).status_code == 403
    assert c.post("/academico/calendario/modificaciones", json=MODIFICACION).status_code == 403
    assert c.delete("/academico/calendario/modificaciones/3").status_code == 403
    assert c.put("/academico/cursos/5", json={"jornada": 1}).status_code == 403
    assert not cliente.llamadas


@pytest.mark.parametrize("rol", ROLES_SLEP_SIN_EDICION)
def test_uatp_y_visualizador_slep_no_editan(cliente, rol):
    c = cliente.como(rol, id_est=None)
    assert c.put("/academico/regimen?anio=2027&establecimiento_id=17", json=REGIMEN).status_code == 403
    assert c.put("/academico/cursos/5", json={"jornada": 1}).status_code == 403
    assert not cliente.llamadas


def test_ti_necesita_indicar_el_establecimiento(cliente):
    c = cliente.como("admin_slep", id_est=None)
    assert c.put("/academico/regimen?anio=2027", json=REGIMEN).status_code == 422
    assert c.put("/academico/regimen?anio=2027&establecimiento_id=18", json=REGIMEN).status_code == 200
    assert cliente.llamadas[-1][1][0] == 18


def test_modificacion_exige_rex(cliente):
    c = cliente.como("Colegio")
    sin_rex = {k: v for k, v in MODIFICACION.items() if k != "rex_numero"}
    assert c.post("/academico/calendario/modificaciones", json=sin_rex).status_code == 422
    assert c.post("/academico/calendario/modificaciones", json={**MODIFICACION, "rex_numero": ""}).status_code == 422
    assert not cliente.llamadas
    assert c.post("/academico/calendario/modificaciones", json=MODIFICACION).status_code == 201
    nombre, args, _ = cliente.llamadas[-1]
    assert nombre == "agregar_mod" and args[0] == 17 and args[1]["fecha"] == date(2027, 4, 20)


def test_no_se_elimina_modificacion_de_otro_colegio(cliente):
    assert cliente.como("Colegio", id_est=18).delete("/academico/calendario/modificaciones/3").status_code == 403
    assert not cliente.llamadas
    assert cliente.como("Colegio", id_est=17).delete("/academico/calendario/modificaciones/3").status_code == 204


def test_no_se_edita_curso_de_otro_colegio(cliente):
    assert cliente.como("Colegio", id_est=18).put("/academico/cursos/5", json={"jornada": 1}).status_code == 403
    assert cliente.como("Colegio", id_est=17).put("/academico/cursos/5", json={"jornada": 1}).status_code == 200


@pytest.mark.parametrize("rol", ["Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio"])
def test_usuario_de_colegio_no_lee_otro_colegio(cliente, rol):
    c = cliente.como(rol, alcance=ALCANCE if rol in ("Matriculador", "Docente_Jefe") else None)
    assert c.get("/academico/calendario?anio=2027&establecimiento_id=18").status_code == 403
    assert c.get("/academico/cursos?anio=2027&establecimiento_id=18").status_code == 403
    assert not cliente.llamadas


def test_cursos_se_filtran_con_el_alcance_del_usuario(cliente):
    cliente.como("Docente_Jefe", alcance=ALCANCE).get("/academico/cursos?anio=2027")
    assert cliente.llamadas[-1] == ("cursos", (17, 2027, ALCANCE), {})
    cliente.como("Docente_Jefe", alcance=frozenset()).get("/academico/cursos?anio=2027")
    assert cliente.llamadas[-1][1][2] == frozenset()
    cliente.como("Colegio").get("/academico/cursos?anio=2027")
    assert cliente.llamadas[-1][1][2] is None


def test_rol_sin_pestana_recibe_403(cliente):
    assert cliente.como("rol_inexistente").get("/academico/calendario?anio=2027").status_code == 403


def test_alcance_de_un_curso_considera_todos_sus_textos():
    textos = ["1° Medio A", "1º medio a"]
    assert estructura_service.curso_en_alcance(ALCANCE, 2027, textos, "1 medio a", "1° Medio A")
    assert not estructura_service.curso_en_alcance(ALCANCE, 2026, textos, "1 medio a", "1° Medio A")  # otro año
    assert not estructura_service.curso_en_alcance(ALCANCE, 2027, ["2° Medio B"], "2 medio b")
    assert not estructura_service.curso_en_alcance(frozenset(), 2027, textos, "1 medio a")  # fail-closed
    assert estructura_service.curso_en_alcance(None, 2027, ["cualquiera"], "x")
