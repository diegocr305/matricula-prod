import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import reglas_declaracion_admision as rda
from services import matricula_service as ms
from services import sae_service

V = rda.VERSION


# --- regla pura ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("lista,del_col,tipo,esperado", [
    (False, False, 110, True),    # colegio sin SAE, alumno nuevo, basica
    (False, False, 310, True),
    (False, False, 10, True),
    (False, False, None, True),   # tipo desconocido no se excluye
    (True, False, 110, False),    # con lista SAE rigen las reglas SAE
    (False, True, 110, False),    # alumno del colegio
    (False, False, 212, False),   # especial
    (False, False, 165, False),   # adultos
])
def test_requiere_declaracion(lista, del_col, tipo, esperado):
    assert rda.requiere_declaracion(lista, del_col, tipo) is esperado


def test_validar_declaracion():
    assert rda.validar_declaracion({"opcion": "anotate_lista", "version": V}) == ("anotate_lista", None)
    assert rda.validar_declaracion({"opcion": "fuera_proceso", "motivo": "  Traslado   en marzo ", "version": V}) == \
        ("fuera_proceso", "Traslado en marzo")
    for malo in (None, {}, {"opcion": "otra", "version": V}, {"opcion": "fuera_proceso", "motivo": "corto", "version": V},
                 {"opcion": "fuera_proceso", "motivo": "x" * 501, "version": V}, {"opcion": "anotate_lista", "version": "v0"}):
        with pytest.raises(ValueError):
            rda.validar_declaracion(malo)


def test_linea_observacion():
    ahora = datetime.datetime(2026, 12, 21, 9, 5)
    a = rda.linea_observacion("anotate_lista", None, "dir@slepvalparaiso.cl", "Colegio", ahora)
    assert a == "[Declaración admisión «Anótate en la lista» v1] aceptada por dir@slepvalparaiso.cl (Colegio) el 2026-12-21 09:05"
    f = rda.linea_observacion("fuera_proceso", "Traslado en marzo", "dir@slepvalparaiso.cl", "Colegio", ahora)
    assert f.startswith("[Declaración admisión: ingreso fuera del proceso v1] Traslado en marzo — aceptada por")


def test_info_trae_texto_y_version():
    info = rda.info_declaracion()
    assert info["version"] == V and "{nombre}" in info["texto_anotate"] and "{run}" in info["texto_anotate"]


# --- integracion con crear_nueva_matricula_db (helper) -------------------------------------------------------
def _mat(decl=None, tipo=110, est=7, anio=2027):
    return SimpleNamespace(anio_escolar=anio, id_establecimiento=est, cod_tipo_ensenanza=tipo, declaracion_admision=decl)


# fila previa: (id, curso, nivel, grado, anio, estado, id_est, nombre, rbd, fecha_retiro, obs, estado_renov)
def _previa(est, anio, estado="Activa"):
    return (1, "7° básico A", "Básica", 7, anio, estado, est, "X", "1", None, None, None)


USR = {"sub": "dir@slepvalparaiso.cl", "rol": "Colegio", "id_establecimiento": 7}


def test_422_si_falta_en_colegio_sin_lista_y_alumno_nuevo():
    with pytest.raises(HTTPException) as e:
        ms._linea_declaracion_admision({"lista_cargada": False}, [], _mat(), USR)
    assert e.value.status_code == 422 and "declarar" in e.value.detail.lower()


def test_linea_con_identidad_del_jwt_no_del_cliente():
    decl = SimpleNamespace(opcion="anotate_lista", motivo=None, version=V, correo="falso@x.cl")
    linea = ms._linea_declaracion_admision({"lista_cargada": False}, [_previa(99, 2026)], _mat(decl), USR)
    assert "dir@slepvalparaiso.cl (Colegio)" in linea and "falso" not in linea and linea.startswith(rda.MARCA_ANOTATE)


def test_no_requerida_con_lista_sae():
    assert ms._linea_declaracion_admision({"lista_cargada": True}, [], _mat(), USR) is None


def test_no_requerida_si_es_del_colegio():
    assert ms._linea_declaracion_admision({"lista_cargada": False}, [_previa(7, 2026)], _mat(), USR) is None
    assert ms._linea_declaracion_admision({"lista_cargada": False}, [_previa(7, 2027, "Activa")], _mat(), USR) is None


def test_no_requerida_en_especial_y_adultos():
    for tipo in (212, 165):
        assert ms._linea_declaracion_admision({"lista_cargada": False}, [], _mat(tipo=tipo), USR) is None


def test_declaracion_invalida_da_422():
    decl = SimpleNamespace(opcion="fuera_proceso", motivo="corto", version=V)
    with pytest.raises(HTTPException) as e:
        ms._linea_declaracion_admision({"lista_cargada": False}, [], _mat(decl), USR)
    assert e.value.status_code == 422


def test_renovacion_y_cambio_de_curso_no_la_usan():
    import inspect
    for fn in (ms.confirmar_renovacion_db, ms.cambiar_curso_db) if hasattr(ms, "cambiar_curso_db") else (ms.confirmar_renovacion_db,):
        assert "_linea_declaracion_admision" not in inspect.getsource(fn)


# --- evaluacion para el wizard y monitoreo -------------------------------------------------------------------
class Cur:
    def __init__(self, filas):
        self.filas, self.sql = list(filas), []

    def execute(self, sql, params=None):
        self.sql.append(sql)

    def fetchone(self):
        return self.filas.pop(0) if self.filas else None

    def fetchall(self):
        return []


def test_info_para_el_wizard_alumno_nuevo_sin_lista():
    r = sae_service._declaracion_admision_info(Cur([None]), {"lista_cargada": False}, 2027, 7, "12345678-5", 110)
    assert r["requiere_declaracion_admision"] is True and r["declaracion_admision"]["version"] == V


def test_info_para_el_wizard_con_lista_no_requiere():
    r = sae_service._declaracion_admision_info(Cur([]), {"lista_cargada": True}, 2027, 7, "12345678-5", 110)
    assert r == {"requiere_declaracion_admision": False, "declaracion_admision": None}


def test_monitoreo_solo_nivel_central():
    with pytest.raises(HTTPException) as e:
        sae_service.resumen_declaraciones_admision({"rol": "Colegio"}, 2027)
    assert e.value.status_code == 403
