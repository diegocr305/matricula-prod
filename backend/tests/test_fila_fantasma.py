"""Fila fantasma: un curso propuesto desde el anio anterior (sin fila en oferta_educativa) se puede quitar, no vuelve a proponerse
tras guardar/confirmar y no cuenta como curso sin capacidad."""
import pytest
from fastapi import HTTPException
from services import proceso_anual_service as pas
from services import proyeccion_service as ps
from tests._proceso_fake import BD, fila_proceso, instalar
from tests.test_proceso_anual_quitar_curso import _curso, _fila_nueva
from tests.test_reportes_proceso import _calc_sin_proceso, _proyeccion_vacia

DIRECTOR = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 8, "alcance_cursos": None}


def _entorno_guardar(monkeypatch, estado="en_configuracion", vigentes_b=0):
    bd = BD()
    instalar(monkeypatch, bd)
    monkeypatch.setattr(pas, "avisar_uatp", lambda *a, **k: 0)
    monkeypatch.setattr(ps, "alertas_cur", lambda *a, **k: [])
    bd.cuando("SELECT nombre FROM matriculas.establecimiento", [("Luz de Esperanza",)])
    bd.cuando("FROM matriculas.proceso_anual", [fila_proceso(estado)])
    monkeypatch.setattr(pas, "_estructura", lambda *a: [_curso("A")])  # oferta_educativa solo tiene la A
    monkeypatch.setattr(pas, "_cursos_con_vigentes", lambda *a: {(110, 6, "B"): "6° Básico B"} if vigentes_b else {})
    bd.cuando("COUNT(*) FILTER", [(vigentes_b, vigentes_b)])
    bd.cuando("SELECT m.id_matricula, m.estado", [])
    return bd


def test_quitar_curso_propuesto_sin_matriculas_se_guarda_sin_409(monkeypatch):
    bd = _entorno_guardar(monkeypatch, estado="activo")
    r = pas.guardar_estructura(DIRECTOR, 2027, 8, [_fila_nueva("A")], motivo="El colegio no tiene ese curso en 2027")
    assert r["guardadas"] == 1 and r["reasignadas"] == 0 and r["quitados"] == []
    assert bd.commits == 1 and bd.rollbacks == 0
    assert not bd.ejecutado("UPDATE matriculas.matricula SET curso")


def test_quitar_curso_con_prematriculas_da_409_con_cantidad_y_pide_reasignar(monkeypatch):
    bd = _entorno_guardar(monkeypatch, vigentes_b=4)
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 8, [_fila_nueva("A")])
    assert e.value.status_code == 409 and "tiene 4 alumnos" in e.value.detail
    assert "pre-matriculas" in e.value.detail and "reasigne" in e.value.detail.lower()
    assert bd.rollbacks == 1 and bd.commits == 0


def _entorno_propuesta(monkeypatch, fila=None, evento=False):
    bd = BD()
    instalar(monkeypatch, bd)
    bd.cuando("GROUP BY m.cod_tipo_ensenanza", [(212, 7, "A", 4), (212, 7, "B", 4)])
    bd.cuando("SELECT DISTINCT m.cod_tipo_ensenanza", [(212, 7)])
    bd.cuando("SELECT DISTINCT cod_tipo_ensenanza", [(212,)])
    bd.cuando("FROM matriculas.proceso_anual_evento", [(1,)] if evento else [])
    if fila is not None:
        bd.cuando("FROM matriculas.proceso_anual", [fila])
    guardada = {"cod_tipo_ensenanza": 212, "cod_grado": 7, "letra": "A", "curso_etiqueta": "7° Básico A",
                "capacidad_autorizada": 4, "cupos_ofrecidos": 4, "reconocimiento_oficial": None,
                "rex_reconocimiento_numero": None, "rex_reconocimiento_fecha": None, "observaciones": None}
    monkeypatch.setattr(pas, "_estructura", lambda *a: [guardada])
    return bd


def _letras(r):
    return sorted(f["letra"] for f in r["filas"])


def test_antes_de_confirmar_la_propuesta_sigue_ofreciendo_los_cursos_del_anio_anterior(monkeypatch):
    _entorno_propuesta(monkeypatch)
    r = pas.propuesta_estructura(DIRECTOR, 2027, 8)
    assert _letras(r) == ["A", "B"] and r["solo_guardada"] is False


def test_con_estructura_confirmada_la_propuesta_no_vuelve_a_agregar_el_curso(monkeypatch):
    _entorno_propuesta(monkeypatch, fila=fila_proceso("en_configuracion", confirmada=True))
    r = pas.propuesta_estructura(DIRECTOR, 2027, 8)
    assert _letras(r) == ["A"] and r["solo_guardada"] is True


def test_con_proceso_activo_la_propuesta_solo_muestra_lo_guardado(monkeypatch):
    _entorno_propuesta(monkeypatch, fila=fila_proceso("activo", confirmada=True))
    assert _letras(pas.propuesta_estructura(DIRECTOR, 2027, 8)) == ["A"]


def test_borrador_guardado_tampoco_repone_el_curso_descartado(monkeypatch):
    _entorno_propuesta(monkeypatch, fila=fila_proceso("en_configuracion", confirmada=False), evento=True)
    assert _letras(pas.propuesta_estructura(DIRECTOR, 2027, 8)) == ["A"]


def test_cursos_sin_capacidad_cuenta_solo_filas_guardadas_en_oferta(monkeypatch):
    # Las filas propuestas (7° B) nunca estan en calc["estructura"]: solo lo guardado en oferta_educativa.
    monkeypatch.setattr(ps, "_conteos_panel_por_grado", lambda cur, i, a: {})
    monkeypatch.setattr(ps.pas, "_tipos_impartidos", lambda cur, i, a: {212})
    monkeypatch.setattr(ps, "_pesos_tipos", lambda cur, i, a: {212: 1})
    monkeypatch.setattr(ps, "proyeccion_cur", lambda cur, i, a, calc=None: {**_proyeccion_vacia(), "estado": "activo"})
    calc = _calc_sin_proceso()
    calc["fila"] = {"estado": "activo", "estructura_confirmada_en": "2026-12-15", "activado_en": None}
    calc["estructura"] = [{"cod_tipo_ensenanza": 212, "cod_grado": 7, "letra": "A", "capacidad_autorizada": 4}]
    monkeypatch.setattr(ps.pas, "calcular_estado", lambda cur, i, a: calc)
    f = ps.fila_monitoreo(None, 8, "1509", "Luz de Esperanza", 2027, {"alumnos": 20})
    assert f["cursos_estructura"] == 1 and f["cursos_sin_capacidad"] == 0
