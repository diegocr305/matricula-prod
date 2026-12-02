"""resolver_origen_acceso: acceso_establecimiento es la fuente de verdad de los usuarios de colegio."""
import pytest
from fastapi import HTTPException

from services.auth_service import resolver_origen_acceso

# (id_usuario, email, nombre, rol, id_establecimiento, activo)
def _usuario(rol="Colegio", id_est=17):
    return (1, "x@slepvalparaiso.cl", "X", rol, id_est, True)


def test_acceso_inactivo_da_403_aunque_la_fila_usuario_este_activa():
    with pytest.raises(HTTPException) as e:
        resolver_origen_acceso(_usuario(), [(5, "Colegio", 17, False)])
    assert e.value.status_code == 403


def test_todos_los_accesos_inactivos_da_403():
    with pytest.raises(HTTPException):
        resolver_origen_acceso(_usuario(), [(5, "Colegio", 17, False), (6, "Matriculador", 20, False)])


def test_sin_filas_de_acceso_conserva_el_comportamiento_anterior():
    r = resolver_origen_acceso(_usuario("Director", 9), [])
    assert r == {"rol": "Director", "id_establecimiento": 9, "sincronizar": False}


def test_cambio_de_rol_o_colegio_en_acceso_se_refleja_y_pide_sincronizar():
    r = resolver_origen_acceso(_usuario("Colegio", 17), [(5, "Docente_Jefe", 17, True)])
    assert r == {"rol": "Docente_Jefe", "id_establecimiento": 17, "sincronizar": True}
    r = resolver_origen_acceso(_usuario("Colegio", 17), [(5, "Colegio", 20, True)])
    assert r["id_establecimiento"] == 20 and r["sincronizar"] is True


def test_sin_cambios_no_sincroniza():
    r = resolver_origen_acceso(_usuario("Colegio", 17), [(5, "Colegio", 17, True)])
    assert r["sincronizar"] is False


def test_usa_el_primer_acceso_activo_en_el_orden_recibido():
    accesos = [(5, "Colegio", 17, False), (6, "Matriculador", 20, True), (7, "Colegio", 30, True)]
    r = resolver_origen_acceso(_usuario(), accesos)
    assert (r["rol"], r["id_establecimiento"]) == ("Matriculador", 20)


@pytest.mark.parametrize("rol", ["admin_slep", "UATP", "Visualizador_SLEP"])
def test_roles_slep_no_miran_acceso_establecimiento(rol):
    r = resolver_origen_acceso(_usuario(rol, None), [(5, "Colegio", 17, False)])
    assert r == {"rol": rol, "id_establecimiento": None, "sincronizar": False}
