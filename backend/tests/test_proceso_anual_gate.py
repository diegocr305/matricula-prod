"""Gate de activacion: con la bandera apagada no cambia nada; encendida, un colegio no activo recibe 409 que dice que falta."""
import logging
import re
from pathlib import Path
import pytest
from fastapi import HTTPException
import reglas_proceso_anual as rpa
from services import proceso_anual_service as pas
from tests._proceso_fake import BD, Cur, fila_proceso, instalar
COLEGIO = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 17}
TI = {"rol": "admin_slep", "id_usuario": 1, "id_establecimiento": None}
MATRICULADOR = {"rol": "Matriculador", "id_usuario": 5, "id_establecimiento": 17}
@pytest.fixture
def entorno(monkeypatch):
    bd = BD()
    instalar(monkeypatch, bd)
    monkeypatch.setattr(pas.config, "PROCESO_ANUAL_EXIGE_ACTIVACION", True)
    monkeypatch.setattr(pas.config, "PROCESO_ANUAL_ANIO_DESDE", 2027)
    monkeypatch.setattr(pas.config, "PROCESO_ANUAL_BLOQUEA_NO_ACTIVOS", True)
    return bd
def llamar(bd, usuario=COLEGIO, anio=2027, tipo=310, grado=1, letra="A", curso="1° Medio A"):
    pas.exigir_proceso_activo(Cur(bd), usuario, anio, 17, tipo, grado, letra, curso)
def calc_vacio(*a, **k):
    return {"checklist": rpa.calcular_checklist(None, [], False, False, {"configurado": False})}
def test_bandera_apagada_no_consulta_nada(monkeypatch):
    bd = BD()
    instalar(monkeypatch, bd)
    monkeypatch.setattr(pas.config, "PROCESO_ANUAL_EXIGE_ACTIVACION", False)
    llamar(bd)
    assert bd.sqls == []
def test_la_bandera_viene_apagada_por_defecto():
    import config
    texto = Path(__file__).resolve().parent.parent.joinpath(".env.example").read_text(encoding="utf-8")
    assert "PROCESO_ANUAL_EXIGE_ACTIVACION=false" in texto and "PROCESO_ANUAL_ANIO_DESDE=2027" in texto
    fuente = Path(config.__file__).read_text(encoding="utf-8")
    assert re.search(r'PROCESO_ANUAL_EXIGE_ACTIVACION", "false"', fuente)
def test_anio_anterior_al_minimo_no_se_valida(entorno):
    llamar(entorno, anio=2026)
    assert entorno.sqls == []
def test_anio_desde_configurable(entorno, monkeypatch):
    monkeypatch.setattr(pas.config, "PROCESO_ANUAL_ANIO_DESDE", 2028)
    llamar(entorno, anio=2027)
    assert entorno.sqls == []
def test_ti_esta_exento(entorno):
    llamar(entorno, usuario=TI)
    assert entorno.sqls == []
def test_tipos_adultos_y_especial_no_entran(entorno):
    llamar(entorno, tipo=363)
    llamar(entorno, tipo=212)
    assert entorno.sqls == []
def test_tabla_ausente_permite_y_deja_warning(monkeypatch, caplog):
    bd = BD(tablas=())
    instalar(monkeypatch, bd)
    monkeypatch.setattr(pas.config, "PROCESO_ANUAL_EXIGE_ACTIVACION", True)
    with caplog.at_level(logging.WARNING):
        llamar(bd)
    assert "apply_proceso_anual_migration.py" in caplog.text
def test_colegio_no_iniciado_recibe_409_con_lo_que_falta(entorno, monkeypatch):
    monkeypatch.setattr(pas, "calcular_estado", calc_vacio)
    entorno.cuando("FROM matriculas.proceso_anual", [])
    with pytest.raises(HTTPException) as e:
        llamar(entorno)
    assert e.value.status_code == 409
    d = e.value.detail
    assert "aun no esta activo" in d and "estructura de cursos" in d and "lista SAE" in d and "regimen" in d
def test_colegio_en_configuracion_tambien_recibe_409(entorno, monkeypatch):
    monkeypatch.setattr(pas, "calcular_estado", calc_vacio)
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("en_configuracion")])
    with pytest.raises(HTTPException) as e:
        llamar(entorno, usuario=MATRICULADOR)
    assert e.value.status_code == 409
def test_proceso_cerrado_da_409(entorno):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("cerrado")])
    with pytest.raises(HTTPException) as e:
        llamar(entorno)
    assert e.value.status_code == 409 and "cerrado" in e.value.detail
def test_proceso_activo_con_curso_confirmado_permite(entorno):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    entorno.cuando("FROM matriculas.oferta_educativa", [(1,)])
    llamar(entorno)
def test_proceso_activo_con_curso_no_confirmado_da_409(entorno):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    entorno.cuando("FROM matriculas.oferta_educativa", [])
    with pytest.raises(HTTPException) as e:
        llamar(entorno, curso="5° Medio Z")
    assert e.value.status_code == 409 and "estructura de cursos confirmada" in e.value.detail and "5° Medio Z" in e.value.detail
def test_el_curso_se_busca_por_tipo_grado_letra_o_por_clave(entorno):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    entorno.cuando("FROM matriculas.oferta_educativa", [(1,)])
    llamar(entorno, tipo=310, grado=2, letra="b", curso="2° Medio B")
    sql, params = entorno.ejecutado("FROM matriculas.oferta_educativa")[0]
    assert "cod_tipo_ensenanza = %s AND cod_grado = %s AND letra = %s" in sql and "curso_etiqueta" in sql
    assert params[2:5] == (310, 2, "B") and params[5] == "2 medio b"
def test_confirmar_renovacion_sin_tipo_ni_grado_usa_solo_el_texto(entorno):
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    entorno.cuando("FROM matriculas.oferta_educativa", [(1,)])
    pas.exigir_proceso_activo(Cur(entorno), COLEGIO, 2027, 17, curso_texto="1° Medio A")
    assert entorno.ejecutado("FROM matriculas.oferta_educativa")[0][1][2:4] == (-1, -1)
def test_el_gate_se_llama_antes_del_sae_en_crear_y_en_confirmar():
    fuente = (Path(pas.__file__).parent / "matricula_service.py").read_text(encoding="utf-8")
    for nombre in ("def crear_nueva_matricula_db", "def confirmar_renovacion_db"):
        cuerpo = fuente[fuente.index(nombre):]
        siguiente = cuerpo.find("\ndef ", 10)
        cuerpo = cuerpo[:siguiente] if siguiente > 0 else cuerpo
        assert "proceso_anual_service.exigir_proceso_activo" in cuerpo
        assert cuerpo.index("exigir_proceso_activo") < cuerpo.index("sae_service.exigir_permiso_matricula"), nombre
def test_crear_matricula_pasa_por_el_gate_dentro_de_la_transaccion():
    fuente = (Path(pas.__file__).parent / "matricula_service.py").read_text(encoding="utf-8")
    cuerpo = fuente[fuente.index("def crear_nueva_matricula_db"):]
    assert cuerpo.index("detectar_prematricula_pendiente(") < cuerpo.index("exigir_proceso_activo")


def test_sin_bloqueo_de_no_activos_un_colegio_no_activo_matricula(entorno, monkeypatch):
    monkeypatch.setattr(pas.config, "PROCESO_ANUAL_BLOQUEA_NO_ACTIVOS", False)
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("en_configuracion")])
    llamar(entorno, usuario=MATRICULADOR)
    entorno.cuando("FROM matriculas.proceso_anual", [])
    llamar(entorno)


def test_sin_bloqueo_de_no_activos_el_activo_sigue_validando_el_curso(entorno, monkeypatch):
    monkeypatch.setattr(pas.config, "PROCESO_ANUAL_BLOQUEA_NO_ACTIVOS", False)
    entorno.cuando("FROM matriculas.proceso_anual", [fila_proceso("activo")])
    entorno.cuando("FROM matriculas.oferta_educativa", [])
    with pytest.raises(HTTPException) as e:
        llamar(entorno)
    assert e.value.status_code == 409 and "estructura" in e.value.detail


def test_bloqueo_de_no_activos_viene_apagado_por_defecto():
    import config
    fuente = Path(config.__file__).read_text(encoding="utf-8")
    assert re.search(r'PROCESO_ANUAL_BLOQUEA_NO_ACTIVOS", "false"', fuente)
