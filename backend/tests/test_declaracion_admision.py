import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import reglas_declaracion_admision as rda
from services import matricula_service as ms
from services import sae_service

V = rda.VERSION


# --- regla pura ---------------------------------------------------------------------------------------------
# (lista SAE vigente, es del colegio, tipo, estado en el SAE, etapa Anotate activa, esperado)
@pytest.mark.parametrize("lista,del_col,tipo,estado,activo,esperado", [
    (True, False, 110, None, True, True),        # SAE colegio, alumno nuevo que no figura, etapa activa: requiere
    (True, False, 310, None, True, True),
    (True, False, 10, None, True, True),
    (True, False, None, None, True, True),       # tipo desconocido no se excluye
    (True, False, 110, "nuevo", True, False),    # figura como nuevo: no requiere
    (True, False, 110, "continua", True, False),  # figura como continua: no requiere
    (True, False, 110, None, False, False),      # etapa apagada: rige el bloqueo SAE, sin camino de declaracion
    (True, True, 110, None, True, False),        # alumno del colegio
    (True, False, 212, None, True, False),       # especial
    (True, False, 165, None, True, False),       # adultos
    (True, False, 110, "se_va", True, False),    # sigue bloqueado: la declaracion no lo desbloquea
    (True, False, 110, "desconocido", True, False),
    (False, False, 110, None, True, False),      # colegio SIN lista SAE: ninguna exigencia nueva
    (False, False, 310, None, False, False),
    (False, False, None, None, True, False),
])
def test_requiere_declaracion(lista, del_col, tipo, estado, activo, esperado):
    assert rda.requiere_declaracion(lista, del_col, tipo, estado, activo) is esperado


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
    assert a == ("[Declaración admisión «Anótate en la lista» v2 · no figura en SAE] aceptada por "
                 "dir@slepvalparaiso.cl (Colegio) el 2026-12-21 09:05")
    f = rda.linea_observacion("fuera_proceso", "Traslado en marzo", "dir@slepvalparaiso.cl", "Colegio", ahora)
    assert f.startswith("[Declaración admisión: ingreso fuera del proceso v2 · no figura en SAE] Traslado en marzo — aceptada por")


def test_info_trae_texto_y_version():
    info = rda.info_declaracion()
    assert info["version"] == V == "DADM-2026-12-v2" and "{nombre}" in info["texto_anotate"] and "{run}" in info["texto_anotate"]
    assert info["texto_anotate"].startswith("El/la estudiante {nombre} ({run}) no figura en la lista del SAE de este colegio. ")
    assert ("participó del proceso «Anótate en la lista» de este establecimiento y figura como confirmado/a en la lista final"
            in info["texto_anotate"])
    assert "no administra ni accede a esa lista" in info["texto_anotate"]


# --- integracion con crear_nueva_matricula_db (helper) -------------------------------------------------------
def _mat(decl=None, tipo=110, est=7, anio=2027):
    return SimpleNamespace(anio_escolar=anio, id_establecimiento=est, cod_tipo_ensenanza=tipo, declaracion_admision=decl)


# fila previa: (id, curso, nivel, grado, anio, estado, id_est, nombre, rbd, fecha_retiro, obs, estado_renov)
def _previa(est, anio, estado="Activa"):
    return (1, "7° básico A", "Básica", 7, anio, estado, est, "X", "1", None, None, None)


USR = {"sub": "dir@slepvalparaiso.cl", "rol": "Colegio", "id_establecimiento": 7}


NO_FIGURA = {"lista_cargada": True, "estado_sae": None, "accion": "declarar"}


def test_422_si_falta_en_colegio_con_lista_y_alumno_que_no_figura():
    with pytest.raises(HTTPException) as e:
        ms._linea_declaracion_admision(NO_FIGURA, [], _mat(), USR)
    assert e.value.status_code == 422 and "declarar" in e.value.detail.lower()


def test_linea_con_identidad_del_jwt_no_del_cliente():
    decl = SimpleNamespace(opcion="anotate_lista", motivo=None, version=V, correo="falso@x.cl")
    linea = ms._linea_declaracion_admision(NO_FIGURA, [_previa(99, 2026)], _mat(decl), USR)
    assert "dir@slepvalparaiso.cl (Colegio)" in linea and "falso" not in linea and linea.startswith(rda.MARCA_ANOTATE)
    assert "v2 · no figura en SAE]" in linea


def test_colegio_sin_lista_sae_no_pide_nada():
    assert ms._linea_declaracion_admision({"lista_cargada": False}, [], _mat(), USR) is None
    assert ms._linea_declaracion_admision({"lista_cargada": False}, [], _mat(tipo=None), USR) is None


def test_no_requerida_si_el_alumno_figura_en_la_lista():
    for estado in ("nuevo", "continua"):
        assert ms._linea_declaracion_admision({"lista_cargada": True, "estado_sae": estado}, [], _mat(), USR) is None


def test_se_va_y_desconocido_no_piden_declaracion():
    for estado in ("se_va", "desconocido"):
        assert ms._linea_declaracion_admision({"lista_cargada": True, "estado_sae": estado, "accion": "permitir"}, [], _mat(), USR) is None


def test_etapa_apagada_no_exige_declaracion(monkeypatch):
    monkeypatch.setattr(ms._config, "ANOTATE_LISTA_ACTIVO", False)
    assert ms._linea_declaracion_admision({"lista_cargada": True, "estado_sae": None, "accion": "bloquear"}, [], _mat(), USR) is None


def test_no_requerida_si_es_del_colegio():
    assert ms._linea_declaracion_admision({"lista_cargada": True, "estado_sae": None}, [_previa(7, 2026)], _mat(), USR) is None
    assert ms._linea_declaracion_admision({"lista_cargada": True, "estado_sae": None}, [_previa(7, 2027, "Activa")], _mat(), USR) is None


def test_no_requerida_en_especial_y_adultos():
    for tipo in (212, 165):
        assert ms._linea_declaracion_admision({"lista_cargada": True, "estado_sae": None, "accion": "bloquear"}, [],
                                              _mat(tipo=tipo), USR) is None


def test_declaracion_invalida_da_422():
    decl = SimpleNamespace(opcion="fuera_proceso", motivo="corto", version=V)
    with pytest.raises(HTTPException) as e:
        ms._linea_declaracion_admision(NO_FIGURA, [], _mat(decl), USR)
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


def test_info_para_el_wizard_alumno_que_no_figura_en_la_lista():
    r = sae_service._declaracion_admision_info(Cur([None]), {"lista_cargada": True, "estado_sae": None}, 2027, 7, "12345678-5", 110)
    assert r["requiere_declaracion_admision"] is True and r["declaracion_admision"]["version"] == V
    assert r["anotate_lista_activo"] is True


def test_info_para_el_wizard_sin_lista_no_requiere():
    r = sae_service._declaracion_admision_info(Cur([None]), {"lista_cargada": False}, 2027, 7, "12345678-5", 110)
    assert r["requiere_declaracion_admision"] is False and r["declaracion_admision"] is None


def test_info_para_el_wizard_alumno_en_lista_no_requiere():
    r = sae_service._declaracion_admision_info(Cur([]), {"lista_cargada": True, "estado_sae": "nuevo"}, 2027, 7, "12345678-5", 110)
    assert r["requiere_declaracion_admision"] is False and r["declaracion_admision"] is None


def test_info_para_el_wizard_etapa_apagada(monkeypatch):
    monkeypatch.setattr(sae_service.config, "ANOTATE_LISTA_ACTIVO", False)
    r = sae_service._declaracion_admision_info(Cur([None]), {"lista_cargada": True, "estado_sae": None}, 2027, 7, "12345678-5", 110)
    assert r["requiere_declaracion_admision"] is False and r["anotate_lista_activo"] is False


# --- reglas SAE: accion 'declarar' ---------------------------------------------------------------------------
def test_evaluar_no_postulo_declara_con_etapa_activa():
    import reglas_sae as rs
    ev = rs.evaluar(None, False, True, anotate_activo=True, tipo_elegido=310)
    assert ev["accion"] == "declarar" and ev["codigo"] == "no_postulo" and ev["mensaje"] == rda.MSG_AVISO_NO_FIGURA
    assert ev["mensaje"].startswith("El estudiante no figura en la lista del SAE de este colegio.")
    assert rs.evaluar(None, False, True, anotate_activo=True)["accion"] == "declarar"  # paso 1, sin curso elegido
    # una excepcion autorizada no se consume: igual declara
    assert rs.evaluar(None, False, True, tiene_excepcion=True, anotate_activo=True)["accion"] == "declarar"


def test_evaluar_no_postulo_bloquea_con_etapa_apagada_o_tipo_no_regular():
    import reglas_sae as rs
    ev = rs.evaluar(None, False, True, anotate_activo=False)
    assert ev["accion"] == "bloquear" and ev["mensaje"] == rs.MSG_NO_POSTULO
    assert rs.evaluar(None, False, True, anotate_activo=True, tipo_elegido=212)["accion"] == "bloquear"
    assert rs.evaluar(None, False, True, anotate_activo=True, tipo_elegido=165)["accion"] == "bloquear"


def test_evaluar_se_va_y_desconocido_siguen_bloqueados_con_etapa_activa():
    import reglas_sae as rs
    assert rs.evaluar("se_va", False, True, anotate_activo=True)["accion"] == "bloquear"
    assert rs.evaluar("desconocido", False, True, anotate_activo=True)["accion"] == "bloquear"
    assert rs.evaluar("nuevo", False, True, anotate_activo=True)["accion"] in ("permitir", "advertir")
    assert rs.evaluar(None, False, False, anotate_activo=True)["codigo"] == "lista_no_cargada"  # sin lista: como antes


def test_monitoreo_solo_nivel_central():
    with pytest.raises(HTTPException) as e:
        sae_service.resumen_declaraciones_admision({"rol": "Colegio"}, 2027)
    assert e.value.status_code == 403
