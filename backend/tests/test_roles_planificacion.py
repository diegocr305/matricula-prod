"""Rol Planificacion_SLEP y pestañas oferta / seguimiento (lógica pura, sin BD)."""
import pytest
from fastapi import HTTPException

import apply_rol_planificacion_migration as mig_rol
import roles
import security
from services import admin_usuarios_service as svc


def test_planificacion_es_slep_solo_lectura():
    assert roles.es_slep("Planificacion_SLEP") is True
    assert roles.puede_escribir("Planificacion_SLEP") is False
    assert roles.canonico("Planificacion_SLEP") == "Planificacion_SLEP"


@pytest.mark.parametrize("alias", ["planificacion_slep", "Planificacion SLEP", "  PLANIFICACIÓN SLEP "])
def test_alias_normalizados(alias):
    assert roles.canonico(alias) == "Planificacion_SLEP"


def test_no_gestiona_accesos_ni_usuarios():
    assert roles.puede_gestionar_accesos_colegio("Planificacion_SLEP") is False
    assert roles.puede_gestionar_usuarios_slep("Planificacion_SLEP") is False


def test_pestanas_oferta_y_seguimiento_sin_usuarios():
    assert roles.puede_ver_pestana("Planificacion_SLEP", roles.TAB_OFERTA)
    assert roles.puede_ver_pestana("Planificacion_SLEP", roles.TAB_SEGUIMIENTO)
    assert not roles.puede_ver_pestana("Planificacion_SLEP", roles.TAB_USUARIOS)


def test_oferta_por_rol():
    ven = [r for r in ("admin_slep", "UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Colegio",
                       "Visualizador_Colegio", "Matriculador", "Docente_Jefe")
           if roles.puede_ver_pestana(r, roles.TAB_OFERTA)]
    assert ven == ["admin_slep", "UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Colegio", "Visualizador_Colegio"]


def test_seguimiento_solo_nivel_central():
    for r in ("Colegio", "Visualizador_Colegio", "Matriculador", "Docente_Jefe"):
        assert not roles.puede_ver_pestana(r, roles.TAB_SEGUIMIENTO)
    for r in ("admin_slep", "UATP", "Visualizador_SLEP", "Planificacion_SLEP"):
        assert roles.puede_ver_pestana(r, roles.TAB_SEGUIMIENTO)


def test_helpers_de_oferta():
    assert {r for r in ("admin_slep", "UATP", "Planificacion_SLEP", "Colegio", "Visualizador_Colegio", "Matriculador")
            if roles.puede_registrar_oferta(r)} == {"admin_slep", "Colegio"}
    assert roles.puede_ver_oferta_global("Planificacion_SLEP") is True
    assert roles.puede_ver_oferta_global("UATP") is True
    assert roles.puede_ver_oferta_global("Colegio") is False
    assert roles.puede_ver_oferta_global(None) is False


def test_asignacion_solo_por_ti():
    assert "Planificacion_SLEP" not in roles.ROLES_COLEGIO_ASIGNABLES
    assert "Planificacion_SLEP" in roles.ROLES_SLEP_ASIGNABLES
    assert "Planificacion_SLEP" in roles.roles_asignables_por("admin_slep")
    assert "Planificacion_SLEP" not in roles.roles_asignables_por("UATP")
    assert roles.roles_asignables_por("Planificacion_SLEP") == []


def test_etiqueta_y_descripcion():
    assert roles.etiqueta_rol("Planificacion_SLEP") == "Planificación SLEP"
    assert roles.descripcion_rol("Planificacion_SLEP")


def _codigo(fn, *args):
    with pytest.raises(HTTPException) as e:
        fn(*args)
    return e.value.status_code


def test_no_es_acceso_de_colegio_ni_por_carga_masiva():
    # La carga masiva usa validar_rol_colegio por fila.
    assert _codigo(svc.validar_rol_colegio, roles.ADMIN_SLEP, "Planificacion_SLEP") == 422
    assert _codigo(svc.validar_rol_colegio, roles.UATP, "Planificacion_SLEP") == 403


def test_ti_asigna_rol_slep_planificacion():
    assert svc.validar_rol_slep(roles.ADMIN_SLEP, "planificacion slep") == "Planificacion_SLEP"
    assert _codigo(svc.validar_rol_slep, roles.UATP, "Planificacion_SLEP") == 403


def test_pestanas_nuevas_son_sin_alcance():
    assert roles.TAB_OFERTA in security.PESTANAS_SIN_ALCANCE
    assert roles.TAB_SEGUIMIENTO in security.PESTANAS_SIN_ALCANCE


def test_migracion_rol_admite_planificacion():
    import apply_acceso_curso_migration as base
    assert "planificacion_slep" in base.valores_rol_permitidos()
    assert "planificación slep" in base.valores_rol_permitidos()
    assert mig_rol.definicion_admite_planificacion("CHECK (lower(rol) IN ('uatp','planificacion_slep'))")
    assert not mig_rol.definicion_admite_planificacion("CHECK (lower(rol) IN ('uatp'))")
    assert "ck_usuario_rol" in base.sql_check_rol("usuario")
    assert "planificacion_slep" in base.sql_check_rol("acceso_establecimiento")


def test_migracion_rol_dry_run_por_defecto_y_sin_datos():
    import inspect
    fuente = inspect.getsource(mig_rol.main)
    assert '"--apply" in sys.argv' in fuente
    for prohibido in ("INSERT INTO", "UPDATE ", "DELETE FROM"):
        assert prohibido not in fuente.upper().replace("DROP CONSTRAINT", "")
