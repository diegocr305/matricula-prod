"""security._aplicar_vigencia_y_alcance: vigencia y alcance leídos de BD (cargador simulado, sin BD)."""
import pytest
from fastapi import HTTPException

import security


def _payload(rol, id_est=17, sub="a@slepvalparaiso.cl"):
    return {"sub": sub, "rol": rol, "id_establecimiento": id_est, "mfa": True}


def _simular(monkeypatch, estado, llamadas=None):
    def falso(correo, id_est, rol_token=None, **_):
        if llamadas is not None:
            llamadas.append((correo, id_est))
        return estado
    monkeypatch.setattr(security, "cargar_alcance", falso)


@pytest.mark.parametrize("rol", ["admin_slep", "UATP", "Visualizador_SLEP"])
def test_slep_no_consulta_la_bd(monkeypatch, rol):
    llamadas = []
    _simular(monkeypatch, None, llamadas)
    p = security._aplicar_vigencia_y_alcance(_payload(rol, None))
    assert p["alcance_cursos"] is None and llamadas == []


def test_acceso_inactivo_da_403(monkeypatch):
    _simular(monkeypatch, {"existe": True, "activo": False, "rol": "Colegio", "alcance": None})
    with pytest.raises(HTTPException) as e:
        security._aplicar_vigencia_y_alcance(_payload("Colegio"))
    assert e.value.status_code == 403


def test_sin_fila_de_acceso_es_sin_restriccion(monkeypatch):
    _simular(monkeypatch, {"existe": False, "activo": True, "rol": None, "alcance": None})
    assert security._aplicar_vigencia_y_alcance(_payload("Matriculador"))["alcance_cursos"] is None


def test_docente_jefe_sin_cursos_queda_con_alcance_vacio(monkeypatch):
    _simular(monkeypatch, {"existe": True, "activo": True, "rol": "Docente_Jefe", "alcance": frozenset()})
    assert security._aplicar_vigencia_y_alcance(_payload("Docente_Jefe"))["alcance_cursos"] == frozenset()


def test_alcance_con_cursos(monkeypatch):
    alcance = frozenset({(2027, "1 medio a")})
    llamadas = []
    _simular(monkeypatch, {"existe": True, "activo": True, "rol": "Matriculador", "alcance": alcance}, llamadas)
    p = security._aplicar_vigencia_y_alcance(_payload("Matriculador"))
    assert p["alcance_cursos"] == alcance and llamadas == [("a@slepvalparaiso.cl", 17)]


def test_un_alcance_enviado_en_el_token_se_descarta(monkeypatch):
    _simular(monkeypatch, {"existe": True, "activo": True, "rol": "Colegio", "alcance": None})
    p = _payload("Colegio")
    p["alcance_cursos"] = ["lo que diga el cliente"]
    assert security._aplicar_vigencia_y_alcance(p)["alcance_cursos"] is None


def test_guards_de_gestion():
    assert security.requiere_gestion_accesos({"rol": "UATP"})["rol"] == "UATP"
    assert security.requiere_gestion_accesos({"rol": "admin_slep"})
    with pytest.raises(HTTPException) as e:
        security.requiere_gestion_accesos({"rol": "Visualizador_SLEP"})
    assert e.value.status_code == 403
    assert security.requiere_ti({"rol": "admin_slep"})
    with pytest.raises(HTTPException):
        security.requiere_ti({"rol": "UATP"})
