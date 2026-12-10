"""«Cambiar letra» en Confirmar renovacion (steering 28): la pre-matricula pasa a otra letra del MISMO tipo y grado en la misma
transaccion, con las reglas de estructura, sobrecupo y alcance por curso."""
import pytest
from fastapi import HTTPException
from services import matricula_service as ms
from services import oferta_service, proceso_anual_service as pas, sae_service, correo_estado_service
from tests._proceso_fake import BD, Conn, instalar

RUN = "23247691-5"
COLEGIO = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 17}
MATRICULADOR = {"rol": "Matriculador", "id_usuario": 5, "id_establecimiento": 17}
DOCENTE_P = {"rol": "Docente_Jefe", "id_usuario": 6, "id_establecimiento": 17, "alcance_cursos": ["4 medio p"]}


def oferta(grado, letra, tipo=610, cap=None):
    return (17, tipo, grado, letra, f"{grado}° Medio {letra}", None, None, None, cap, None, None)


@pytest.fixture
def renov(monkeypatch):
    bd = BD()
    instalar(monkeypatch, bd)
    monkeypatch.setattr(ms, "get_db_connection", lambda: Conn(bd))
    monkeypatch.setattr(ms, "usa_correlativo_ede", lambda a: False)
    monkeypatch.setattr(sae_service, "exigir_permiso_matricula", lambda *a, **k: None)
    monkeypatch.setattr(sae_service, "cerrar_tras_matricula", lambda *a, **k: None)
    monkeypatch.setattr(correo_estado_service, "preparar_invitacion", lambda cur, i: None)
    # pre-matricula 2027 en 4° Medio P (tipo 610, grado 4)
    bd.cuando("SELECT m.id_establecimiento, m.estado_renovacion", [(17, "Por renovar", 2027, RUN, 1, None, "4° Medio P", 610, 50)])
    bd.cuando("SELECT nivel_ensenanza, cod_grado, COALESCE(letra_curso", [("Media", 4, "P")])
    bd.cuando("SELECT id_establecimiento, anio_escolar, curso FROM matricula", [(17, 2027, "4° Medio P")])
    bd.cuando("FROM matriculas.oferta_educativa",
              [oferta(4, "P"), oferta(4, "A"), oferta(4, "B"), oferta(3, "A", cap=None), oferta(4, "C", tipo=310), oferta(4, "A", tipo=310), oferta(4, "A", tipo=110)])
    return bd


def actualizacion(bd):
    return bd.ejecutado("UPDATE matriculas.matricula SET cod_tipo_ensenanza")


def test_cambio_de_letra_del_mismo_grado_deja_nota_en_observaciones(renov):
    r = ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "a"})
    assert r["estado_renovacion"] == "Pendiente firma" and renov.commits == 1
    assert actualizacion(renov)[0][1] == (610, 4, "A", "4° Medio A", "Media", 300)
    obs = renov.ejecutado("SET observaciones")
    assert obs and obs[0][1][0] == "[Cambio de curso] 4° Medio P (610) -> 4° Medio A (610)"
    assert renov.ejecutado("SET estado_renovacion = 'Pendiente firma'")


def test_misma_letra_no_cambia_nada(renov):
    r = ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "P"})
    assert r["estado_renovacion"] == "Pendiente firma"
    assert not actualizacion(renov) and not renov.ejecutado("SET observaciones")


def test_otro_grado_es_422(renov):
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "A", "cod_grado": 3})
    assert e.value.status_code == 422 and renov.rollbacks == 1 and renov.commits == 0 and not actualizacion(renov)


def test_de_media_a_basica_es_422(renov):
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "A", "cod_tipo_ensenanza": 110})
    assert e.value.status_code == 422 and not actualizacion(renov)


def test_letra_inexistente_es_422(renov):
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "Z"})
    assert e.value.status_code == 422 and renov.commits == 0 and not actualizacion(renov)


def test_letra_de_otro_tipo_no_cuenta_como_existente(renov):
    # «4° Medio C» solo existe como tipo 310; sin indicar tipo se busca en el tipo de la pre-matricula (610)
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "C"})
    assert e.value.status_code == 422


def test_sobrecupo_bloquea_a_matriculador_pero_no_al_director(renov, monkeypatch):
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur",
                        lambda *a, **k: {"capacidad": 30, "matriculados": 30, "en_proceso": 0})
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, MATRICULADOR, cambio_letra={"letra": "A"})
    assert e.value.status_code == 409 and not actualizacion(renov) and renov.commits == 0
    r = ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "A"})
    assert r["estado_renovacion"] == "Pendiente firma" and actualizacion(renov)


def test_perfil_acotado_no_puede_elegir_letra_fuera_de_su_alcance(renov):
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, DOCENTE_P, cambio_letra={"letra": "A"})
    assert e.value.status_code == 403 and not actualizacion(renov) and renov.commits == 0


def test_proceso_anual_se_evalua_con_el_curso_destino(renov, monkeypatch):
    llamadas = []
    monkeypatch.setattr(pas, "exigir_proceso_activo", lambda cur, u, anio, id_est, **k: llamadas.append(k))
    ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "B"})
    assert llamadas[0]["curso_texto"] == "4° Medio B" and llamadas[0]["cod_grado"] == 4 and llamadas[0]["letra"] == "B"


def test_repitente_y_cambio_de_letra_son_excluyentes(renov):
    with pytest.raises(HTTPException) as e:
        ms.confirmar_renovacion_db(300, COLEGIO, repitente={}, cambio_letra={"letra": "A"})
    assert e.value.status_code == 422 and not actualizacion(renov)


def test_sin_cambio_se_mantiene_el_curso_asignado(renov):
    r = ms.confirmar_renovacion_db(300, COLEGIO)
    assert r["estado_renovacion"] == "Pendiente firma"
    assert not actualizacion(renov) and not renov.ejecutado("SET observaciones")


def test_opciones_lista_los_otros_cursos_del_mismo_grado_en_media(renov):
    renov.cuando("SELECT id_establecimiento, anio_escolar, estado_renovacion, cod_tipo_ensenanza",
                 [(17, 2027, "Por renovar", 610, 4, "P", "4° Medio P")])
    op = ms.opciones_cambio_letra_db(300, COLEGIO)
    assert op["disponible"] and [(c["cod_tipo_ensenanza"], c["letra"]) for c in op["cursos"]] == [(310, "A"), (610, "A"), (610, "B"), (310, "C")]


def test_opciones_sin_otras_letras_explica_donde_agregarlas(renov):
    renov.cuando("SELECT id_establecimiento, anio_escolar, estado_renovacion, cod_tipo_ensenanza",
                 [(17, 2027, "Por renovar", 610, 4, "P", "4° Medio P")])
    renov.reglas = [r for r in renov.reglas if r[0] != "FROM matriculas.oferta_educativa"]
    renov.cuando("FROM matriculas.oferta_educativa", [oferta(4, "P")])
    renov.cuando("FROM matriculas.curso", [])
    op = ms.opciones_cambio_letra_db(300, COLEGIO)
    assert not op["disponible"] and "Cursos y cupos" in op["mensaje"]


def test_de_tecnico_profesional_a_humanista_cientifico_mismo_grado(renov):
    # caso RBD 1521: 4° Medio P (610) -> 4° Medio A (310); se mueve tambien cod_tipo_ensenanza
    r = ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "A", "cod_tipo_ensenanza": 310})
    assert r["estado_renovacion"] == "Pendiente firma" and renov.commits == 1
    assert actualizacion(renov)[0][1] == (310, 4, "A", "4° Medio A", "Media", 300)
    assert renov.ejecutado("SET observaciones")[0][1][0] == "[Cambio de curso] 4° Medio P (610) -> 4° Medio A (310)"


def test_proceso_anual_recibe_el_tipo_destino(renov, monkeypatch):
    llamadas = []
    monkeypatch.setattr(pas, "exigir_proceso_activo", lambda cur, u, anio, id_est, **k: llamadas.append(k))
    ms.confirmar_renovacion_db(300, COLEGIO, cambio_letra={"letra": "A", "cod_tipo_ensenanza": 310})
    assert llamadas[0]["cod_tipo"] == 310 and llamadas[0]["letra"] == "A"


def test_opciones_en_media_incluyen_otros_tipos_y_marcan_el_cambio_de_plan(renov):
    renov.cuando("SELECT id_establecimiento, anio_escolar, estado_renovacion, cod_tipo_ensenanza",
                 [(17, 2027, "Por renovar", 610, 4, "P", "4° Medio P")])
    op = ms.opciones_cambio_letra_db(300, COLEGIO)
    pares = [(c["cod_tipo_ensenanza"], c["letra"], c["cambia_tipo"]) for c in op["cursos"]]
    assert (310, "A", True) in pares and (610, "A", False) in pares and all(t != 110 for t, _, _ in pares)