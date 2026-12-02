"""Hardening del review: rol fresco, guard de alcance explícito y correo de confirmación apagado por defecto."""
import pytest
from fastapi import HTTPException
import security
import config


def _payload(rol, sub="a@slepvalparaiso.cl"):
    return {"sub": sub, "rol": rol, "id_establecimiento": 17, "mfa": True}


def _simular(monkeypatch, estado):
    monkeypatch.setattr(security, "cargar_alcance", lambda *a, **k: estado)


def test_baja_de_rol_rige_de_inmediato(monkeypatch):
    _simular(monkeypatch, {"existe": True, "activo": True, "rol": "Visualizador_Colegio", "alcance": None})
    p = security._aplicar_vigencia_y_alcance(_payload("Colegio"))
    assert p["rol"] == "Visualizador_Colegio"


def test_sin_fila_conserva_rol_del_token(monkeypatch):
    _simular(monkeypatch, {"existe": False, "activo": True, "rol": None, "alcance": None})
    assert security._aplicar_vigencia_y_alcance(_payload("Colegio"))["rol"] == "Colegio"


@pytest.mark.parametrize("pestana", ["panel", "asistencia", "auditoria", "usuarios"])
def test_acotado_recibe_403_en_pestanas_globales(pestana):
    dep = security.requiere_pestana(pestana)
    with pytest.raises(HTTPException) as e:
        dep(usuario_actual={"rol": "Colegio", "alcance_cursos": frozenset({(2027, "1 medio a")})})
    assert e.value.status_code == 403


def test_acotado_vacio_tambien_recibe_403():
    with pytest.raises(HTTPException):
        security.requiere_pestana("panel")(usuario_actual={"rol": "Colegio", "alcance_cursos": frozenset()})


def test_sin_alcance_pasa_el_guard():
    u = {"rol": "Colegio", "alcance_cursos": None}
    assert security.requiere_pestana("panel")(usuario_actual=u) is u


def test_gestion_y_ti_rechazan_acotados():
    u = {"rol": "UATP", "alcance_cursos": frozenset()}
    with pytest.raises(HTTPException):
        security.requiere_gestion_accesos(usuario_actual=u)
    with pytest.raises(HTTPException):
        security.requiere_ti(usuario_actual={"rol": "admin_slep", "alcance_cursos": frozenset()})


def test_carga_sige_rechaza_acotados():
    from routers import carga_sige
    with pytest.raises(HTTPException) as e:
        carga_sige.solo_ti(usuario_actual={"rol": "Matriculador", "alcance_cursos": frozenset({(2027, "x")})})
    assert e.value.status_code == 403


def test_correo_confirmacion_desactivado_por_defecto(monkeypatch):
    import importlib
    monkeypatch.delenv("CORREO_CONFIRMACION_MATRICULA", raising=False)
    try:
        recargado = importlib.reload(config)
        assert recargado.CORREO_CONFIRMACION_MATRICULA is False
    finally:
        monkeypatch.undo()
        importlib.reload(config)