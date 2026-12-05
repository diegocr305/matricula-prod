"""Reglas puras de las solicitudes de acceso: mapeo funcion -> perfil, validaciones 422 y roles."""
import pytest
from fastapi import HTTPException
import roles
from reglas_solicitud_acceso import (FUNCIONES, MAX_PERSONAS, ROLES_SOLICITABLES, rol_por_defecto, validar_motivo,
                                     validar_persona, validar_personas, validar_rol_aprobacion)

BASE = {"nombre": "Ana Soto", "correo": "ana.soto@slepvalparaiso.cl"}
CURSO = [{"anio": 2027, "curso": "1° Medio A"}]


def _codigo(fn, *a):
    with pytest.raises(HTTPException) as e:
        fn(*a)
    return e.value.status_code


@pytest.mark.parametrize("funcion,rol", [
    ("encargado_sae", "Matriculador"), ("encargado_matricula", "Matriculador"), ("profesor_jefe", "Docente_Jefe"),
    ("inspectoria", "Visualizador_Colegio"), ("solo_consulta", "Visualizador_Colegio"), ("otra", "Visualizador_Colegio"),
])
def test_mapeo_funcion_a_perfil_por_defecto(funcion, rol):
    assert rol_por_defecto(funcion) == rol
    cursos = CURSO if funcion == "profesor_jefe" else []
    assert validar_persona(dict(BASE, funcion=funcion, cursos=cursos))["rol"] == rol


def test_las_seis_funciones_y_los_tres_perfiles():
    assert set(FUNCIONES) == {"encargado_sae", "encargado_matricula", "profesor_jefe", "inspectoria", "solo_consulta", "otra"}
    assert ROLES_SOLICITABLES == [roles.MATRICULADOR, roles.DOCENTE_JEFE, roles.VISUALIZADOR_COLEGIO]


def test_correo_se_normaliza_y_el_director_puede_cambiar_el_perfil():
    p = validar_persona({"nombre": "  Ana   Soto ", "correo": "ANA.Soto@slepvalparaiso.cl", "funcion": "inspectoria", "rol": "Matriculador"})
    assert p["correo"] == "ana.soto@slepvalparaiso.cl" and p["nombre"] == "Ana Soto" and p["rol"] == "Matriculador"


def test_docente_jefe_sin_cursos_422():
    assert _codigo(validar_persona, dict(BASE, funcion="profesor_jefe")) == 422


def test_cursos_solo_para_matriculador_y_docente_jefe():
    assert validar_persona(dict(BASE, funcion="encargado_matricula", cursos=CURSO))["cursos"] == CURSO
    assert _codigo(validar_persona, dict(BASE, funcion="inspectoria", cursos=CURSO)) == 422


def test_colegio_como_perfil_422():
    assert _codigo(validar_persona, dict(BASE, funcion="otra", rol="Colegio")) == 422
    assert _codigo(validar_persona, dict(BASE, funcion="otra", rol="UATP")) == 422


def test_correo_fuera_de_dominio_422():
    assert _codigo(validar_persona, {"nombre": "Ana Soto", "correo": "ana@gmail.com", "funcion": "otra"}) == 422


def test_nombre_funcion_y_observacion_422():
    assert _codigo(validar_persona, dict(BASE, nombre="Al", funcion="otra")) == 422
    assert _codigo(validar_persona, dict(BASE, funcion="inventada")) == 422
    assert _codigo(validar_persona, dict(BASE, funcion="otra", observacion="x" * 501)) == 422


def test_duplicados_y_limite_de_personas():
    p = dict(BASE, funcion="otra")
    assert _codigo(validar_personas, [p, dict(p, correo="ANA.SOTO@slepvalparaiso.cl")]) == 422
    assert _codigo(validar_personas, []) == 422
    muchas = [{"nombre": f"Persona {i}", "correo": f"p{i}@slepvalparaiso.cl", "funcion": "otra"} for i in range(MAX_PERSONAS + 1)]
    assert _codigo(validar_personas, muchas) == 422
    assert len(validar_personas(muchas[:MAX_PERSONAS])) == MAX_PERSONAS


def test_motivo_de_10_a_500():
    assert _codigo(validar_motivo, "corto") == 422
    assert _codigo(validar_motivo, "x" * 501) == 422
    assert validar_motivo("  Motivo   valido  ") == "Motivo valido"


def test_rol_de_aprobacion_opcional_y_acotado():
    assert validar_rol_aprobacion(None) is None
    assert validar_rol_aprobacion("matriculador") == "Matriculador"
    assert _codigo(validar_rol_aprobacion, "Colegio") == 422


def test_quien_solicita_y_quien_resuelve():
    todos = ("admin_slep", "UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Colegio", "Matriculador", "Visualizador_Colegio", "Docente_Jefe")
    assert {r for r in todos if roles.puede_solicitar_acceso_equipo(r)} == {"Colegio"}
    assert roles.puede_solicitar_acceso_equipo("director") and not roles.puede_solicitar_acceso_equipo(None)
    assert {r for r in todos if roles.puede_gestionar_accesos_colegio(r)} == {"admin_slep", "UATP"}
