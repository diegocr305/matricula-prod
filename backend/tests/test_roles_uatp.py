"""Rol UATP y helpers de administración de accesos (lógica pura, sin BD)."""
import pytest

import roles


def test_uatp_ve_todo_el_slep_pero_no_escribe():
    assert roles.es_slep("UATP") and roles.es_slep("uatp")
    assert roles.puede_escribir("UATP") is False
    assert roles.canonico("uatp") == "UATP"


def test_uatp_gestiona_accesos_de_colegio_pero_no_usuarios_slep():
    assert roles.puede_gestionar_accesos_colegio("UATP") is True
    assert roles.puede_gestionar_usuarios_slep("UATP") is False


@pytest.mark.parametrize("rol,accesos,usuarios_slep", [
    ("admin_slep", True, True),
    ("slep", True, True),
    ("UATP", True, False),
    ("Visualizador_SLEP", False, False),
    ("Planificacion_SLEP", False, False),
    ("Colegio", False, False),
    ("Matriculador", False, False),
    ("Docente_Jefe", False, False),
    ("Visualizador_Colegio", False, False),
    (None, False, False),
    ("rol_inexistente", False, False),
])
def test_matriz_de_gestion(rol, accesos, usuarios_slep):
    assert roles.puede_gestionar_accesos_colegio(rol) is accesos
    assert roles.puede_gestionar_usuarios_slep(rol) is usuarios_slep


@pytest.mark.parametrize("rol,pestanas", [
    ("admin_slep", {"inicio", "matriculas", "estudiantes", "panel", "asistencia", "auditoria", "usuarios", "academico", "oferta", "seguimiento", "documentos"}),
    ("UATP", {"inicio", "matriculas", "estudiantes", "panel", "asistencia", "auditoria", "usuarios", "academico", "oferta", "seguimiento", "documentos"}),
    ("Visualizador_SLEP", {"inicio", "matriculas", "estudiantes", "panel", "asistencia", "auditoria", "academico", "oferta", "seguimiento", "documentos"}),
    ("Planificacion_SLEP", {"inicio", "matriculas", "estudiantes", "panel", "asistencia", "auditoria", "academico", "oferta", "seguimiento", "documentos"}),
    ("Colegio", {"inicio", "matriculas", "estudiantes", "panel", "asistencia", "academico", "oferta", "documentos"}),
    ("Matriculador", {"inicio", "matriculas", "estudiantes", "panel_reducido", "academico", "documentos"}),
    ("Docente_Jefe", {"inicio", "matriculas", "estudiantes", "panel_reducido", "academico", "documentos"}),
    ("Visualizador_Colegio", {"inicio", "matriculas", "estudiantes", "panel", "asistencia", "academico", "oferta", "documentos"}),
])
def test_pestanas_por_rol(rol, pestanas):
    assert set(roles.pestanas_de(rol)) == pestanas


def test_solo_ti_y_uatp_ven_la_pestana_usuarios():
    con_usuarios = [r for r in ("admin_slep", "UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Colegio", "Matriculador",
                                "Docente_Jefe", "Visualizador_Colegio")
                    if roles.puede_ver_pestana(r, roles.TAB_USUARIOS)]
    assert con_usuarios == ["admin_slep", "UATP"]


def test_uatp_auditoria_depende_del_interruptor():
    assert roles.UATP_VE_AUDITORIA is True
    assert roles.puede_ver_pestana("UATP", roles.TAB_AUDITORIA) is True


def test_roles_asignables():
    colegio = {"Colegio", "Matriculador", "Visualizador_Colegio", "Docente_Jefe"}
    assert set(roles.roles_asignables_por("UATP")) == colegio
    assert set(roles.roles_asignables_por("admin_slep")) == colegio | {"admin_slep", "UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Admision_SLEP"}
    for rol in ("Visualizador_SLEP", "Planificacion_SLEP", "Colegio", "Matriculador", "Docente_Jefe", None):
        assert roles.roles_asignables_por(rol) == []
    # UATP nunca puede asignar roles de nivel central
    assert not {"admin_slep", "UATP", "Visualizador_SLEP", "Planificacion_SLEP"} & set(roles.roles_asignables_por("UATP"))


def test_alcance_por_curso_solo_matriculador_y_docente_jefe():
    assert set(roles.ROLES_CON_ALCANCE_CURSO) == {"Matriculador", "Docente_Jefe"}
    assert roles.acepta_alcance_curso("profesor_jefe") is True
    assert roles.acepta_alcance_curso("Colegio") is False
    assert roles.acepta_alcance_curso("Visualizador_Colegio") is False


def test_todo_rol_asignable_tiene_descripcion_en_espanol():
    for rol in roles.ROLES_COLEGIO_ASIGNABLES + roles.ROLES_SLEP_ASIGNABLES:
        assert roles.descripcion_rol(rol)
    assert roles.descripcion_rol("inexistente") == ""
