"""Sin la migracion: las lecturas degradan a 'no_iniciado' y las escrituras responden 503 nombrando el script."""
import logging
import pytest
from fastapi import HTTPException
from services import proceso_anual_service as pas
from services import proyeccion_service
from tests._proceso_fake import BD, Cur, instalar
DIRECTOR = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 17, "alcance_cursos": None}
TI = {"rol": "admin_slep", "id_usuario": 1, "id_establecimiento": None}
FILA = {"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1° Medio A", "capacidad_autorizada": 40, "cupos_ofrecidos": 35}
@pytest.fixture
def sin_tablas(monkeypatch):
    bd = BD(tablas=())
    instalar(monkeypatch, bd)
    return bd
def test_el_estado_degrada_sin_migracion(sin_tablas):
    r = pas.leer_estado(DIRECTOR, 2027, 17)
    assert r["estado"] == "no_iniciado" and r["no_disponible"] is True
    assert len(r["faltantes"]) == 3 and r["puede_activar"] is False
def test_la_propuesta_funciona_sin_migracion(sin_tablas):
    sin_tablas.cuando("GROUP BY m.cod_tipo_ensenanza", [(110, 7, "A", 40), (110, 8, "A", 30), (310, 4, "A", 38)])
    sin_tablas.cuando("SELECT DISTINCT cod_tipo_ensenanza", [(110,)])
    r = pas.propuesta_estructura(DIRECTOR, 2027, 17)
    assert r["estado"] == "no_iniciado"
    assert [f["curso_etiqueta"] for f in r["filas"]] == ["8° Básico A"]
    acciones = {(n["cod_tipo_ensenanza"], n["cod_grado"]): n["accion"] for n in r["no_siguen"]}
    assert acciones[(310, 4)] == "egresa" and acciones[(110, 8)] == "egresa_establecimiento"
@pytest.mark.parametrize("llamada", [
    lambda: pas.guardar_estructura(DIRECTOR, 2027, 17, [FILA], confirmar=True),
    lambda: pas.declarar_sae_no_aplica(DIRECTOR, 2027, 17, "Colegio sin niveles con SAE"),
    lambda: pas.iniciar(DIRECTOR, 2027, 17),
    lambda: pas.activar(DIRECTOR, 2027, 17),
    lambda: pas.cerrar(TI, 2027, 17),
    lambda: pas.reasignar(DIRECTOR, 2027, 17, 310, 1, "A", "B", True),
    lambda: pas.marcar_repitente(DIRECTOR, 5),
])
def test_las_escrituras_dan_503_nombrando_el_script(sin_tablas, llamada):
    with pytest.raises(HTTPException) as e:
        llamada()
    assert e.value.status_code == 503 and "apply_proceso_anual_migration.py" in e.value.detail
    assert not sin_tablas.ejecutado("INSERT") and not sin_tablas.ejecutado("UPDATE") and sin_tablas.commits == 0
def test_el_gate_permite_si_falta_la_tabla(monkeypatch, caplog):
    bd = BD(tablas=())
    instalar(monkeypatch, bd)
    monkeypatch.setattr(pas.config, "PROCESO_ANUAL_EXIGE_ACTIVACION", True)
    with caplog.at_level(logging.WARNING):
        pas.exigir_proceso_activo(Cur(bd), DIRECTOR, 2027, 17, 310, 1, "A", "1° Medio A")
    assert "no se bloquea" in caplog.text
def test_la_proyeccion_pide_la_oferta_educativa(sin_tablas):
    with pytest.raises(HTTPException) as e:
        proyeccion_service.proyeccion_colegio(DIRECTOR, 2027, 17)
    assert e.value.status_code == 503 and "apply_oferta_educativa_migration.py" in e.value.detail
def test_el_barrido_de_avisos_informa_que_no_esta_disponible(sin_tablas):
    assert proyeccion_service.barrer_avisos(Cur(sin_tablas), 2027)["no_disponible"] is True
