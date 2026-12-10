"""Quitar un curso de la estructura con matriculas o pre-matriculas: exige destino, mueve en la misma transaccion y deja evento."""
import pytest
from fastapi import HTTPException

import reglas_proceso_anual as rpa
from alcance_cursos import clave_curso
from services import proceso_anual_service as pas
from services import proyeccion_service
from tests._proceso_fake import BD, fila_proceso, instalar

DIRECTOR = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 17}


def _curso(letra, cap=40, cupos=35):
    return {"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra": letra, "curso_etiqueta": f"6° Básico {letra}",
            "capacidad_autorizada": cap, "cupos_ofrecidos": cupos, "reconocimiento_oficial": None,
            "rex_reconocimiento_numero": None, "rex_reconocimiento_fecha": None, "observaciones": None}


def _fila_nueva(letra, cap=40, cupos=35):
    return {k: v for k, v in _curso(letra, cap, cupos).items()}


def _entorno(monkeypatch, estado="en_configuracion", vigentes_b=12, vigentes_a=20, filas=None, estructura=None):
    bd = BD()
    instalar(monkeypatch, bd)
    monkeypatch.setattr(pas, "avisar_uatp", lambda *a, **k: 0)
    monkeypatch.setattr(proyeccion_service, "alertas_cur", lambda *a, **k: [])
    bd.cuando("SELECT nombre FROM matriculas.establecimiento", [("Escuela Alemania",)])
    bd.cuando("FROM matriculas.proceso_anual", [fila_proceso(estado)])
    monkeypatch.setattr(pas, "_estructura", lambda *a: estructura or [_curso("A"), _curso("B")])
    cuentas = {clave_curso("6° Básico B"): vigentes_b, clave_curso("6° Básico A"): vigentes_a}
    bd.cuando("COUNT(*) FILTER", lambda p: [(cuentas.get(p[2], 0), cuentas.get(p[2], 0))])
    bd.cuando("SELECT m.id_matricula, m.estado", filas if filas is not None else [])
    return bd


def test_quitar_curso_con_prematriculas_sin_destino_da_409_con_la_cantidad(monkeypatch):
    bd = _entorno(monkeypatch)
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 17, [_fila_nueva("A")])
    assert e.value.status_code == 409 and "tiene 12 alumnos" in e.value.detail and "Elija el curso destino" in e.value.detail
    assert bd.rollbacks == 1 and bd.commits == 0
    assert not bd.ejecutado("UPDATE matriculas.matricula SET curso")


def test_quitar_con_destino_mueve_solo_por_renovar_y_pendiente_firma(monkeypatch):
    filas = [(1, "Activa", "Por renovar"), (2, "Pendiente Firma", "Pendiente firma"), (3, "Activa", "Por renovar")]
    bd = _entorno(monkeypatch, filas=filas)
    r = pas.guardar_estructura(DIRECTOR, 2027, 17, [_fila_nueva("A")],
                               reasignaciones=[{"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "B", "letra_destino": "A"}])
    assert r["reasignadas"] == 3 and r["quitados"] == ["6° Básico B"]
    sql, params = bd.ejecutado("UPDATE matriculas.matricula SET curso = %s, letra_curso")[0]
    assert params[1] == "A" and params[2] == [1, 2, 3] and params[0].endswith(" A")
    ev = [p for s, p in bd.ejecutado("INSERT INTO matriculas.proceso_anual_evento") if p[2] == "reasignacion_al_quitar_curso"]
    assert len(ev) == 1 and '"movidas": 3' in ev[0][4]
    assert bd.commits == 1 and bd.rollbacks == 0


def test_matriculas_firmadas_o_activas_piden_confirmacion_explicita(monkeypatch):
    filas = [(1, "Activa", "Por renovar"), (2, "Activa", "Firmada"), (3, "Activa", None)]
    bd = _entorno(monkeypatch, filas=filas)
    reasig = {"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "B", "letra_destino": "A"}
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 17, [_fila_nueva("A")], reasignaciones=[reasig])
    assert e.value.status_code == 409 and "2 de 3" in e.value.detail and bd.rollbacks == 1
    bd2 = _entorno(monkeypatch, filas=filas)
    r = pas.guardar_estructura(DIRECTOR, 2027, 17, [_fila_nueva("A")], reasignaciones=[dict(reasig, mover_confirmadas=True)])
    assert r["reasignadas"] == 3
    ev = [p for s, p in bd2.ejecutado("INSERT INTO matriculas.proceso_anual_evento") if p[2] == "reasignacion_al_quitar_curso"]
    assert '"confirmadas_movidas": 2' in ev[0][4]


def test_el_destino_no_puede_quedar_sobre_la_capacidad(monkeypatch):
    bd = _entorno(monkeypatch, vigentes_a=35, filas=[(i, "Activa", "Por renovar") for i in range(12)])
    reasig = {"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "B", "letra_destino": "A"}
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 17, [_fila_nueva("A", cap=40)], reasignaciones=[reasig])
    assert e.value.status_code == 409 and "no tiene vacantes" in e.value.detail
    assert bd.rollbacks == 1 and not bd.ejecutado("UPDATE matriculas.matricula SET curso")


def test_destino_invalido_da_422(monkeypatch):
    _entorno(monkeypatch)
    for reasig in ({"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "B", "letra_destino": "C"},
                   {"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "B", "letra_destino": ""},
                   {"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "B", "letra_destino": "", "sin_curso": True},
                   {"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "Z", "letra_destino": "A"}):
        with pytest.raises(HTTPException) as e:
            pas.guardar_estructura(DIRECTOR, 2027, 17, [_fila_nueva("A")], reasignaciones=[reasig])
        assert e.value.status_code == 422


def test_sin_curso_solo_si_no_queda_otro_del_grado(monkeypatch):
    bd = _entorno(monkeypatch, estructura=[_curso("B")], filas=[(1, "Activa", "Por renovar")], vigentes_b=1)
    otro_grado = dict(_fila_nueva("A"), cod_grado=7, curso_etiqueta="7° Básico A")
    r = pas.guardar_estructura(DIRECTOR, 2027, 17, [otro_grado],
                               reasignaciones=[{"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "B", "sin_curso": True}])
    assert r["reasignadas"] == 1
    _, params = bd.ejecutado("UPDATE matriculas.matricula SET curso = %s, letra_curso")[0]
    assert params[1] is None and not params[0].upper().endswith(" B")


def test_con_proceso_activo_el_evento_de_estructura_incluye_la_reasignacion(monkeypatch):
    bd = _entorno(monkeypatch, estado="activo", filas=[(1, "Activa", "Por renovar")])
    pas.guardar_estructura(DIRECTOR, 2027, 17, [_fila_nueva("A")], motivo="La directora quita el curso B por baja demanda",
                           reasignaciones=[{"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "B", "letra_destino": "A"}])
    tipos = [p[2] for s, p in bd.ejecutado("INSERT INTO matriculas.proceso_anual_evento")]
    assert "reasignacion_al_quitar_curso" in tipos and "estructura_modificada" in tipos


def test_reglas_puras_de_movilidad():
    assert rpa.es_movible_sin_confirmar("Activa", "Por renovar")
    assert rpa.es_movible_sin_confirmar("Pendiente Firma", None)
    assert not rpa.es_movible_sin_confirmar("Activa", "Firmada")
    assert not rpa.es_movible_sin_confirmar("Activa", None)


def test_curso_del_borrador_sin_fila_en_oferta_tambien_se_reasigna(monkeypatch):
    """7B/6B promovidos: tienen pre-matriculas pero aun no estan en oferta_educativa (solo en la propuesta)."""
    filas = [(1, "Activa", "Por renovar"), (2, "Activa", "Por renovar")]
    bd = _entorno(monkeypatch, filas=filas, estructura=[_curso("A")], vigentes_b=2)
    bd.cuando("max(m.curso)", [(110, 6, "B", "6° Básico B")])
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 17, [_fila_nueva("A")])
    assert e.value.status_code == 409 and "tiene 2 alumnos" in e.value.detail
    r = pas.guardar_estructura(DIRECTOR, 2027, 17, [_fila_nueva("A")],
                               reasignaciones=[{"cod_tipo_ensenanza": 110, "cod_grado": 6, "letra_origen": "B", "letra_destino": "A"}])
    assert r["reasignadas"] == 2 and r["quitados"] == ["6° Básico B"]
    assert bd.ejecutado("UPDATE matriculas.matricula SET curso = %s, letra_curso")
