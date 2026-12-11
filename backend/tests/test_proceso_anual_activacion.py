"""Activar y confirmar la estructura: exige los tres pasos, registra quien y cuando; tras activar el cambio exige motivo."""
import pytest
from fastapi import HTTPException
import reglas_proceso_anual as rpa
from services import proceso_anual_service as pas
from services import proyeccion_service
from tests._proceso_fake import BD, fila_proceso, instalar
DIRECTOR = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 17}
TI = {"rol": "admin_slep", "id_usuario": 1, "id_establecimiento": None}
CURSO = {"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1° Medio A", "capacidad_autorizada": 40,
         "cupos_ofrecidos": 35, "reconocimiento_oficial": True, "rex_reconocimiento_numero": "1", "rex_reconocimiento_fecha": None,
         "observaciones": None}
FILA_NUEVA = {"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "B", "curso_etiqueta": "1° Medio B", "capacidad_autorizada": 40,
              "cupos_ofrecidos": 30}
def calc(estructura=None, fila=None, lista=True, no_aplica=False, regimen=True):
    estructura = [CURSO] if estructura is None else estructura
    return {"fila": fila, "estructura": estructura, "lista_sae": lista, "no_aplica": no_aplica, "sae_aplicable": True,
            "checklist": rpa.calcular_checklist(fila, estructura, lista, no_aplica, {"configurado": regimen}), "disponible": True}
@pytest.fixture
def entorno(monkeypatch):
    bd = BD()
    instalar(monkeypatch, bd)
    monkeypatch.setattr(pas, "avisar_uatp", lambda *a, **k: 0)
    monkeypatch.setattr(proyeccion_service, "alertas_cur", lambda *a, **k: [])
    bd.cuando("SELECT nombre FROM matriculas.establecimiento", [("Liceo Bicentenario",)])
    return bd
def activar(bd, estado="en_configuracion", **kw):
    fila = dict(zip(pas._COLS_FILA, fila_proceso(estado)))
    bd.cuando("FROM matriculas.proceso_anual", [fila_proceso(estado)])
    return calc(fila=fila, **kw)
def test_activar_con_todo_registra_quien_y_cuando(entorno, monkeypatch):
    c = activar(entorno)
    monkeypatch.setattr(pas, "calcular_estado", lambda *a, **k: c)
    r = pas.activar(DIRECTOR, 2027, 17)
    assert r == {"ok": True, "estado": "activo"}
    sql, params = entorno.ejecutado("SET estado = 'activo'")[0]
    assert "activado_en = now()" in sql and "activado_por" in sql and params[0] == 9
    assert entorno.ejecutado("INSERT INTO matriculas.proceso_anual_evento")[0][1][2:4] == ("activado", 9)
    assert entorno.commits == 1
def test_activar_sin_estructura_sae_ni_regimen_da_409_con_los_tres(entorno, monkeypatch):
    monkeypatch.setattr(pas, "calcular_estado", lambda *a, **k: calc(estructura=[], fila=None, lista=False, regimen=False))
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("en_configuracion", confirmada=False)])
    with pytest.raises(HTTPException) as e:
        pas.activar(DIRECTOR, 2027, 17)
    assert e.value.status_code == 409
    assert "estructura" in e.value.detail and "SAE" in e.value.detail and "regimen" in e.value.detail
    assert not entorno.ejecutado("SET estado = 'activo'") and entorno.rollbacks == 1
def test_activar_sin_confirmar_la_estructura_da_409(entorno, monkeypatch):
    fila = dict(zip(pas._COLS_FILA, fila_proceso("en_configuracion", confirmada=False)))
    monkeypatch.setattr(pas, "calcular_estado", lambda *a, **k: calc(fila=fila))
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("en_configuracion", confirmada=False)])
    with pytest.raises(HTTPException) as e:
        pas.activar(DIRECTOR, 2027, 17)
    assert e.value.status_code == 409 and "estructura" in e.value.detail
def test_activar_con_sae_no_aplica_y_motivo_sirve(entorno, monkeypatch):
    c = activar(entorno, lista=False, no_aplica=True)
    monkeypatch.setattr(pas, "calcular_estado", lambda *a, **k: c)
    assert pas.activar(TI, 2027, 17)["estado"] == "activo"
    assert entorno.ejecutado("SET estado = 'activo'")[0][1][1] == "no_aplica"
def test_activar_dos_veces_o_cerrado_da_409(entorno):
    activar(entorno, estado="activo")
    with pytest.raises(HTTPException) as e:
        pas.activar(DIRECTOR, 2027, 17)
    assert e.value.status_code == 409
    entorno.reglas.clear()
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("cerrado")])
    with pytest.raises(HTTPException) as e:
        pas.activar(DIRECTOR, 2027, 17)
    assert e.value.status_code == 409
@pytest.mark.parametrize("rol", ["UATP", "Matriculador", "Docente_Jefe", "Visualizador_Colegio", "Visualizador_SLEP"])
def test_el_servicio_tambien_rechaza_a_quien_no_puede_activar(entorno, rol):
    with pytest.raises(HTTPException) as e:
        pas.activar({"rol": rol, "id_usuario": 5}, 2027, 17)
    assert e.value.status_code == 403
    assert entorno.sqls == []
def test_confirmar_la_estructura_guarda_quien_y_cuando(entorno):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("en_configuracion", confirmada=False)])
    pas_estructura = []
    entorno.cuando("FROM matriculas.oferta_educativa", pas_estructura)
    r = pas.guardar_estructura(DIRECTOR, 2027, 17, [FILA_NUEVA], confirmar=True)
    assert r["guardadas"] == 1 and r["confirmada"] is True and r["estado"] == "en_configuracion"
    sql, params = entorno.ejecutado("estructura_confirmada_en = now()")[0]
    assert "estructura_confirmada_por" in sql and params == (9, 17, 2027)
    assert entorno.ejecutado("INSERT INTO matriculas.proceso_anual_evento")[0][1][2] == "estructura_confirmada"
def test_guardar_borrador_borra_la_confirmacion_anterior(entorno):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("en_configuracion", confirmada=True)])
    pas.guardar_estructura(DIRECTOR, 2027, 17, [dict(FILA_NUEVA, capacidad_autorizada=None, cupos_ofrecidos=None)], confirmar=False)
    assert entorno.ejecutado("estructura_confirmada_en = NULL")
def test_confirmar_sin_capacidad_da_422_y_no_escribe(entorno):
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 17, [dict(FILA_NUEVA, capacidad_autorizada=None, cupos_ofrecidos=None)], confirmar=True)
    assert e.value.status_code == 422 and entorno.sqls == []
def test_confirmar_solo_con_capacidad_escribe_cupos_igual_a_la_capacidad(entorno):
    pas.guardar_estructura(DIRECTOR, 2027, 17, [dict(FILA_NUEVA, capacidad_autorizada=45, cupos_ofrecidos=None)], confirmar=True)
    inserts = [p for s, p in entorno.ejecutado("INSERT INTO matriculas.oferta_educativa")]
    assert inserts and 45 in inserts[0]
    assert inserts[0].count(45) == 2  # capacidad_autorizada y cupos_ofrecidos
def test_tras_activar_el_cambio_exige_motivo(entorno):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 17, [FILA_NUEVA], confirmar=True, motivo="corto")
    assert e.value.status_code == 422
    assert not entorno.ejecutado("INSERT INTO matriculas.oferta_educativa")
def test_tras_activar_agregar_curso_deja_evento_con_motivo(entorno, monkeypatch):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    monkeypatch.setattr(pas, "_estructura", lambda *a: [CURSO])
    entorno.cuando("COUNT(*) FILTER", [(0, 0)])
    nuevas = [dict(CURSO, reconocimiento_oficial=True, rex_reconocimiento_numero="1"), FILA_NUEVA]
    r = pas.guardar_estructura(DIRECTOR, 2027, 17, nuevas, motivo="Se agrega 1 Medio B por mayor demanda")
    assert r["estado"] == "activo" and r["agregados"] == ["1° Medio B"]
    ev = entorno.ejecutado("INSERT INTO matriculas.proceso_anual_evento")[0][1]
    assert ev[2] == "estructura_modificada" and "mayor demanda" in ev[4]
    assert not entorno.ejecutado("estructura_confirmada_en = now()")
def test_tras_activar_no_se_quita_un_curso_con_alumnos(entorno, monkeypatch):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    monkeypatch.setattr(pas, "_estructura", lambda *a: [CURSO])
    entorno.cuando("COUNT(*) FILTER", [(12, 10)])
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 17, [FILA_NUEVA], motivo="Se quita el curso A por baja demanda")
    assert e.value.status_code == 409 and "tiene 12 alumnos" in e.value.detail
    assert not entorno.ejecutado("INSERT INTO matriculas.oferta_educativa") and entorno.rollbacks == 1
def test_tras_activar_no_se_baja_la_capacidad_bajo_los_matriculados(entorno, monkeypatch):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    monkeypatch.setattr(pas, "_estructura", lambda *a: [CURSO])
    entorno.cuando("COUNT(*) FILTER", [(30, 28)])
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 17, [dict(CURSO, capacidad_autorizada=20)], motivo="Se baja la capacidad por falta de sala")
    assert e.value.status_code == 409 and "matriculados (28)" in e.value.detail
def test_estructura_en_proceso_cerrado_da_409(entorno):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("cerrado")])
    with pytest.raises(HTTPException) as e:
        pas.guardar_estructura(DIRECTOR, 2027, 17, [FILA_NUEVA], confirmar=True)
    assert e.value.status_code == 409
def test_sae_no_aplica_exige_motivo_y_no_si_hay_lista(entorno, monkeypatch):
    with pytest.raises(HTTPException) as e:
        pas.declarar_sae_no_aplica(DIRECTOR, 2027, 17, "corto")
    assert e.value.status_code == 422
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("en_configuracion")])
    monkeypatch.setattr(pas.sae_service, "obtener_lista_vigente", lambda *a: {"id_carga": 1})
    with pytest.raises(HTTPException) as e:
        pas.declarar_sae_no_aplica(DIRECTOR, 2027, 17, "Colegio de educacion parvularia")
    assert e.value.status_code == 409
    monkeypatch.setattr(pas.sae_service, "obtener_lista_vigente", lambda *a: None)
    assert pas.declarar_sae_no_aplica(DIRECTOR, 2027, 17, "Colegio de educacion parvularia")["sae_estado"] == "no_aplica"
    assert entorno.ejecutado("sae_estado = 'no_aplica'")[0][1][0] == "Colegio de educacion parvularia"
def test_iniciar_pasa_a_configuracion_y_avisa_al_director(entorno, monkeypatch):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("no_iniciado", confirmada=False)])
    monkeypatch.setattr(pas, "calcular_estado", lambda *a, **k: calc(estructura=[], lista=False, regimen=False))
    monkeypatch.setattr(pas, "_sincronizar_seguro", lambda cur, id_est, anio, calc=None: 3)
    r = pas.iniciar(DIRECTOR, 2027, 17)
    assert r["estado"] == "en_configuracion" and r["avisos"] == 3 and len(r["faltantes"]) == 3
    assert entorno.ejecutado("SET estado = 'en_configuracion'")
def test_cerrar_solo_ti_y_solo_si_esta_activo(entorno):
    with pytest.raises(HTTPException) as e:
        pas.cerrar(DIRECTOR, 2027, 17)
    assert e.value.status_code == 403
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("en_configuracion")])
    with pytest.raises(HTTPException) as e:
        pas.cerrar(TI, 2027, 17)
    assert e.value.status_code == 409
    entorno.reglas.clear()
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    assert pas.cerrar(TI, 2027, 17)["estado"] == "cerrado"
def test_punto_de_extension_de_otp_es_un_no_op():
    assert pas._verificar_acto_confirmacion(DIRECTOR, 2027, 17, "activar") is None
