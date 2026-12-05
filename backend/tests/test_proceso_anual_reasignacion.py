"""Reasignacion masiva de letra y repitentes: solo 'Por renovar', vista previa antes de confirmar, estados avanzados intocables."""
import pytest
from fastapi import HTTPException
from services import proceso_anual_service as pas
from tests._proceso_fake import BD, instalar
DIRECTOR = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 17, "alcance_cursos": None}
DESTINO = {"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "B", "curso_etiqueta": "1° Medio B"}
@pytest.fixture
def entorno(monkeypatch):
    bd = BD()
    instalar(monkeypatch, bd)
    monkeypatch.setattr(pas, "_curso_en_estructura", lambda cur, id_est, anio, tipo, grado, letra: DESTINO if letra == "B" else None)
    bd.cuando("FOR UPDATE", [(101,), (102,), (103,)])
    return bd
def reasignar(confirmar, letra_destino="B", usuario=DIRECTOR):
    return pas.reasignar(usuario, 2027, 17, 310, 1, "A", letra_destino, confirmar)
def test_vista_previa_cuenta_y_no_escribe(entorno):
    r = reasignar(False)
    assert r == {"aplicado": False, "cantidad": 3, "curso_destino": "1° Medio B"}
    assert not entorno.ejecutado("UPDATE matriculas.matricula") and not entorno.ejecutado("proceso_anual_evento")
    assert entorno.commits == 0
def test_confirmar_mueve_y_deja_evento(entorno):
    r = reasignar(True)
    assert r["aplicado"] is True and r["cantidad"] == 3
    sql, params = entorno.ejecutado("UPDATE matriculas.matricula")[0]
    assert params == ("1° Medio B", "B", [101, 102, 103])
    assert "= 'por renovar'" in sql
    assert entorno.ejecutado("INSERT INTO matriculas.proceso_anual_evento")[0][1][2] == "reasignacion"
    assert entorno.commits == 1
def test_solo_se_seleccionan_pre_matriculas_por_renovar_activas(entorno):
    reasignar(False)
    sql = entorno.ejecutado("FOR UPDATE")[0][0]
    assert "m.estado = 'Activa'" in sql and "= 'por renovar'" in sql
    for avanzado in ("pendiente firma", "firmada", "no renueva", "egresado"):
        assert avanzado not in sql
def test_destino_fuera_de_la_estructura_da_409(entorno):
    with pytest.raises(HTTPException) as e:
        reasignar(True, letra_destino="Z")
    assert e.value.status_code == 409 and not entorno.ejecutado("UPDATE matriculas.matricula")
def test_misma_letra_da_422(entorno):
    with pytest.raises(HTTPException) as e:
        pas.reasignar(DIRECTOR, 2027, 17, 310, 1, "a", "A", True)
    assert e.value.status_code == 422
def test_sin_pre_matriculas_confirma_con_cero(entorno):
    entorno.reglas.clear()
    entorno.cuando("FOR UPDATE", [])
    r = reasignar(True)
    assert r["cantidad"] == 0 and not entorno.ejecutado("UPDATE matriculas.matricula")
def test_perfil_acotado_y_roles_sin_permiso_dan_403(entorno):
    with pytest.raises(HTTPException) as e:
        reasignar(True, usuario=dict(DIRECTOR, rol="Docente_Jefe", alcance_cursos=frozenset({(2027, "1 medio a")})))
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        reasignar(True, usuario=dict(DIRECTOR, rol="Matriculador"))
    assert e.value.status_code == 403
    assert entorno.sqls == []
# ------------------------------------------------------------------ repitentes
# fila: id_est, anio, id_estudiante, estado, estado_renovacion, tipo, grado, letra, curso, nivel
def prematricula(renov="Por renovar", estado="Activa", id_est=17):
    return [(id_est, 2027, 55, estado, renov, 310, 2, "A", "2° Medio A", "Educación Media")]
ORIGEN = [(7, 310, 1, "A", "1° Medio A", "Educación Media")]
def test_repitente_mueve_la_prematricula_al_grado_de_origen(entorno, monkeypatch):
    monkeypatch.setattr(pas, "_curso_en_estructura", lambda *a: {"curso_etiqueta": "1° Medio A"})
    entorno.reglas.clear()
    entorno.cuando("WHERE m.id_matricula = %s FOR UPDATE", prematricula())
    entorno.cuando("ORDER BY m.id_matricula DESC LIMIT 1", ORIGEN)
    r = pas.marcar_repitente(DIRECTOR, 201)
    assert r == {"ok": True, "accion": "mueve_prematricula"}
    sql, params = entorno.ejecutado("UPDATE matriculas.matricula SET cod_tipo_ensenanza")[0]
    assert params[:3] == (310, 1, "A") and params[-1] == 201 and "= 'por renovar'" in sql
    assert entorno.ejecutado("INSERT INTO matriculas.proceso_anual_evento")[0][1][2] == "repitente"
@pytest.mark.parametrize("renov", ["Pendiente firma", "Firmada", "No renueva", None, "sin_firma"])
def test_repitente_no_toca_estados_avanzados(entorno, renov):
    entorno.reglas.clear()
    entorno.cuando("WHERE m.id_matricula = %s FOR UPDATE", prematricula(renov=renov))
    with pytest.raises(HTTPException) as e:
        pas.marcar_repitente(DIRECTOR, 201)
    assert e.value.status_code == 409
    assert not entorno.ejecutado("UPDATE matriculas.matricula") and not entorno.ejecutado("INSERT INTO matriculas.matricula")
def test_repitente_de_un_egresado_recrea_la_prematricula_y_quita_egresado(entorno, monkeypatch):
    monkeypatch.setattr(pas, "_curso_en_estructura", lambda *a: {"curso_etiqueta": "4° Medio A"})
    entorno.reglas.clear()
    entorno.cuando("WHERE m.id_matricula = %s FOR UPDATE", [(17, 2026, 55, "Activa", "Egresado", 310, 4, "A", "4° Medio A", "Educación Media")])
    entorno.cuando("AND estado <> 'Anulada'", [])
    r = pas.marcar_repitente(DIRECTOR, 300)
    assert r["accion"] == "recrea_prematricula"
    sql, params = entorno.ejecutado("INSERT INTO matriculas.matricula")[0]
    assert "'Por renovar'" in sql and params[0] == 2027 and params[-1] == 9
    assert entorno.ejecutado("SET estado_renovacion = NULL")
def test_repitente_egresado_con_matricula_siguiente_da_409(entorno):
    entorno.reglas.clear()
    entorno.cuando("WHERE m.id_matricula = %s FOR UPDATE", [(17, 2026, 55, "Activa", "Egresado", 310, 4, "A", "4° Medio A", "x")])
    entorno.cuando("AND estado <> 'Anulada'", [(1,)])
    with pytest.raises(HTTPException) as e:
        pas.marcar_repitente(DIRECTOR, 300)
    assert e.value.status_code == 409 and not entorno.ejecutado("INSERT INTO matriculas.matricula")
def test_repitente_de_otro_colegio_da_403_y_matricula_inexistente_404(entorno):
    entorno.reglas.clear()
    entorno.cuando("WHERE m.id_matricula = %s FOR UPDATE", prematricula(id_est=99))
    with pytest.raises(HTTPException) as e:
        pas.marcar_repitente(DIRECTOR, 201)
    assert e.value.status_code == 403
    entorno.reglas.clear()
    with pytest.raises(HTTPException) as e:
        pas.marcar_repitente(DIRECTOR, 999)
    assert e.value.status_code == 404
