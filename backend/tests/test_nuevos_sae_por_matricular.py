"""Nuevos SAE por matricular en Admision Escolar: conteo por grado, equivalencia 310/TP, permisos y sin contactos."""
import pytest
from fastapi import HTTPException

from services import proceso_anual_service as pas
from services import proyeccion_service as ps
from services import sae_service


def _f(run, tipo, grado, texto="x"):
    return {"run": run, "nombre": "N " + run, "cod_tipo_ensenanza": tipo, "cod_grado": grado, "grado_texto": texto}


def _preparar(monkeypatch, filas, estructura, lista=True):
    monkeypatch.setattr(sae_service, "obtener_lista_vigente", lambda *a: {"id_carga": 1} if lista else None)
    monkeypatch.setattr(pas, "_estructura", lambda *a: estructura)
    monkeypatch.setattr(ps, "_nuevos_sae_filas", lambda *a: [dict(f) for f in filas])


def _oferta(tipo, grado, letra="A"):
    return {"cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra}


def test_sin_lista_vigente_no_cuenta(monkeypatch):
    _preparar(monkeypatch, [], [], lista=False)
    r = ps.nuevos_sae_por_matricular_cur(None, 19, 2027)
    assert r["lista_no_cargada"] is True and r["total"] == 0 and r["items"] == []


def test_prekinder_filtra_por_grado_y_cuenta_el_total(monkeypatch):
    filas = [_f("1", 10, 4), _f("2", 10, 4), _f("3", 10, 5), _f("4", 110, 8)]
    _preparar(monkeypatch, filas, [_oferta(10, 4), _oferta(10, 5), _oferta(110, 8)])
    r = ps.nuevos_sae_por_matricular_cur(None, 19, 2027, 10, 4)
    assert r["total"] == 4 and r["total_grado"] == 2
    assert {i["run"] for i in r["items"]} == {"1", "2"}
    assert {(g["cod_tipo_ensenanza"], g["cod_grado"]): g["cantidad"] for g in r["por_grado"]} == {(10, 4): 2, (10, 5): 1, (110, 8): 1}


def test_media_310_se_cuenta_en_el_grupo_tp_si_el_grado_solo_tiene_cursos_tp(monkeypatch):
    _preparar(monkeypatch, [_f("1", 310, 1), _f("2", 410, 1)], [_oferta(410, 1)])
    r = ps.nuevos_sae_por_matricular_cur(None, 19, 2027, 410, 1)
    assert r["total_grado"] == 2
    # el mismo grado visto desde el tipo 310 cae en el mismo grupo
    assert ps.nuevos_sae_por_matricular_cur(None, 19, 2027, 310, 1)["total_grado"] == 2


def test_sin_lista_nominal_no_hay_items_pero_si_conteo(monkeypatch):
    _preparar(monkeypatch, [_f("1", 10, 4)], [_oferta(10, 4)])
    r = ps.nuevos_sae_por_matricular_cur(None, 19, 2027, 10, 4, con_lista=False)
    assert r["total_grado"] == 1 and r["items"] == []


def test_la_lista_nunca_trae_contactos(monkeypatch):
    _preparar(monkeypatch, [_f("1", 10, 4)], [_oferta(10, 4)])
    item = ps.nuevos_sae_por_matricular_cur(None, 19, 2027)["items"][0]
    assert not {"celular", "email", "apoderado", "apoderado_celular", "apoderado_email"} & set(item)


def test_educacion_especial_queda_fuera(monkeypatch):
    _preparar(monkeypatch, [_f("1", 212, 1), _f("2", 10, 4)], [_oferta(10, 4)])
    assert ps.nuevos_sae_por_matricular_cur(None, 19, 2027)["total"] == 1


def test_sql_excluye_matriculados_no_anulados_y_solo_nuevos():
    capturado = []

    class C:
        def execute(self, sql, params=()): capturado.append(sql)
        def fetchall(self): return []
    ps._nuevos_sae_filas(C(), 19, 2027)
    sql = capturado[0]
    assert "estado_sae = 'nuevo'" in sql and "NOT EXISTS" in sql and "<> 'Anulada'" in sql
    assert "apoderado" not in sql and "celular" not in sql and "email" not in sql


@pytest.mark.parametrize("rol", ["Docente_Jefe"])
def test_rol_sin_resumen_sae_recibe_403(rol):
    with pytest.raises(HTTPException) as e:
        ps.nuevos_sae_por_matricular({"rol": rol}, 2027, 19)
    assert e.value.status_code == 403


def test_perfil_acotado_por_curso_recibe_403():
    with pytest.raises(HTTPException) as e:
        ps.nuevos_sae_por_matricular({"rol": "Matriculador", "alcance_cursos": ["1 medio a"]}, 2027, 19)
    assert e.value.status_code == 403
