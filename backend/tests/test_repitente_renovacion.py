"""Alumno/a repitente en «Confirmar renovacion» (steering 28): la pre-matricula se mueve al mismo grado de origen en la misma
transaccion, con las mismas reglas de sobrecupo, alcance y estructura."""
import pytest
from fastapi import HTTPException

from services import matricula_service as ms
from services import oferta_service, proceso_anual_service as pas, sae_service, correo_estado_service
from tests._proceso_fake import BD, Conn, instalar

RUN = "25435617-4"
COLEGIO = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 17}
MATRICULADOR = {"rol": "Matriculador", "id_usuario": 5, "id_establecimiento": 17}
DOCENTE_5A = {"rol": "Docente_Jefe", "id_usuario": 6, "id_establecimiento": 17, "alcance_cursos": ["5 basico a"]}


def oferta(grado, letra, tipo=110, cap=None):
    return (17, tipo, grado, letra, f"{grado}° Básico {letra}", None, None, None, cap, None, None)


@pytest.fixture
def renov(monkeypatch):
    bd = BD()
    instalar(monkeypatch, bd)
    monkeypatch.setattr(ms, "get_db_connection", lambda: Conn(bd))
    monkeypatch.setattr(ms, "usa_correlativo_ede", lambda a: False)
    monkeypatch.setattr(sae_service, "exigir_permiso_matricula", lambda *a, **k: None)
    monkeypatch.setattr(sae_service, "cerrar_tras_matricula", lambda *a, **k: None)
    monkeypatch.setattr(correo_estado_service, "preparar_invitacion", lambda cur, i: None)
    # pre-matricula 2027 promovida a 5° Básico A (tipo 110, grado 5); el alumno cursaba 4° Básico A en 2026
    bd.cuando("SELECT m.id_establecimiento, m.estado_renovacion", [(17, "Por renovar", 2027, RUN, 1, None, "5° Básico A", 110, 50)])
    bd.cuando("SELECT cod_grado, COALESCE(letra_curso", [(5, "A")])
    bd.cuando("ORDER BY m.id_matricula DESC LIMIT 1", [(10, 110, 4, "A", "4° Básico A", "Básica")])
    bd.cuando("SELECT id_establecimiento, anio_escolar, curso FROM matricula", [(17, 2027, "5° Básico A")])
    bd.cuando("FROM matriculas.oferta_educativa", [oferta(4, "A"), oferta(4, "B"), oferta(5, "A"), oferta(5, "B")])
    return bd


def actualizacion(bd):
    return bd.ejecutado("UPDATE matriculas.matricula SET cod_tipo_ensenanza")


def test_repitente_mueve_al_mismo_grado_con_la_letra_de_origen(renov):
    r = ms.confirmar_renovacion_db(300, COLEGIO, repitente={})
    assert r["estado_renovacion"] == "Pendiente firma" and renov.commits == 1
    sql, params = actualizacion(renov)[0]
    assert params == (110, 4, "A", "4° Básico A", "Básica", 300)
    obs = renov.ejecutado("SET observaciones")
    assert obs and obs[0][1][0] == "[Repitente] Repite 4° Básico A"
    assert renov.ejecutado("SET estado_renovacion = 'Pendiente firma'")


def test_repitente_puede_elegir_otra_letra_del_mismo_grado(renov):
    ms.confirmar_renovacion_db(300, COLEGIO, repitente={"letra": "b"})
    assert actualizacion(renov)[0][1][:4] == (110, 4, "B", "4° Básico B")
    assert renov.ejecutado("SET observaciones")[0][1][0] == "[Repitente] Repite 4° Básico B"


def test_destino_de_otro_grado_es_422(renov):
    # solo hay cursos de 4° con letra A y B: la letra Z no existe en el grado de origen
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, COLEGIO, repitente={"letra": "Z"})
    assert e.value.status_code == 422 and renov.rollbacks == 1 and renov.commits == 0
    assert not actualizacion(renov)


def test_sin_cursos_del_grado_de_origen_es_422(renov):
    renov.reglas = [r for r in renov.reglas if "oferta_educativa" not in r[0]]
    renov.cuando("FROM matriculas.oferta_educativa", [oferta(5, "A")])
    renov.cuando("FROM matriculas.curso", [])
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, COLEGIO, repitente={})
    assert e.value.status_code == 422 and not actualizacion(renov)


def test_sin_estructura_usa_la_tabla_curso_del_anio(renov):
    renov.reglas = [r for r in renov.reglas if "oferta_educativa" not in r[0]]
    renov.cuando("FROM matriculas.oferta_educativa", [])
    renov.cuando("FROM matriculas.curso", [(110, 4, "A", "4° Básico A"), (110, 4, "C", "4° Básico C")])
    ms.confirmar_renovacion_db(300, COLEGIO, repitente={"letra": "C"})
    assert actualizacion(renov)[0][1][2] == "C"


def test_sin_marcar_repitente_se_mantiene_la_promocion(renov):
    r = ms.confirmar_renovacion_db(300, COLEGIO)
    assert r["estado_renovacion"] == "Pendiente firma"
    assert not actualizacion(renov) and not renov.ejecutado("SET observaciones")
    assert not renov.ejecutado("ORDER BY m.id_matricula DESC LIMIT 1")


def test_sobrecupo_bloquea_a_matriculador_pero_no_al_director(renov, monkeypatch):
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur",
                        lambda *a, **k: {"capacidad": 30, "matriculados": 30, "en_proceso": 0})
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, MATRICULADOR, repitente={})
    assert e.value.status_code == 409 and not actualizacion(renov) and renov.commits == 0
    r = ms.confirmar_renovacion_db(300, COLEGIO, repitente={})
    assert r["estado_renovacion"] == "Pendiente firma" and actualizacion(renov)


def test_docente_jefe_no_puede_mover_a_un_curso_fuera_de_su_alcance(renov):
    # su alcance es solo «5° Basico A»: el destino «4° Básico A» queda fuera
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, DOCENTE_5A, repitente={})
    assert e.value.status_code == 403 and not actualizacion(renov)


def test_proceso_anual_exige_que_el_destino_este_en_la_estructura(renov, monkeypatch):
    llamadas = []
    monkeypatch.setattr(pas, "exigir_proceso_activo", lambda cur, u, anio, id_est, **k: llamadas.append(k))
    ms.confirmar_renovacion_db(300, COLEGIO, repitente={})
    assert llamadas[0]["curso_texto"] == "4° Básico A" and llamadas[0]["cod_grado"] == 4 and llamadas[0]["letra"] == "A"


def test_opciones_lista_las_letras_del_grado_de_origen(renov):
    renov.cuando("SELECT id_establecimiento, id_estudiante, anio_escolar, estado_renovacion", [(17, 7, 2027, "Por renovar")])
    op = ms.opciones_repitente_db(300, COLEGIO)
    assert op["disponible"] and op["letra_origen"] == "A" and [c["letra"] for c in op["cursos"]] == ["A", "B"]


def test_opciones_sin_cursos_del_grado_explica_el_motivo(renov):
    renov.cuando("SELECT id_establecimiento, id_estudiante, anio_escolar, estado_renovacion", [(17, 7, 2027, "Por renovar")])
    renov.reglas = [r for r in renov.reglas if r[0] != "FROM matriculas.oferta_educativa"]
    renov.cuando("FROM matriculas.oferta_educativa", [oferta(5, "A")])
    renov.cuando("FROM matriculas.curso", [])
    op = ms.opciones_repitente_db(300, COLEGIO)
    assert not op["disponible"] and "mismo grado" in op["mensaje"]


def test_el_endpoint_de_director_sigue_exigiendo_el_grado_de_origen_distinto(renov):
    with pytest.raises(HTTPException) as e:
        pas.resolver_destino_repitente(Cur_(renov), 17, 7, 2027, 110, 4)
    assert e.value.status_code == 409


def Cur_(bd):
    return Conn(bd).cursor()
