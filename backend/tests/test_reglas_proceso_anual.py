"""Reglas puras del proceso anual: transiciones, checklist, faltantes y validacion de la estructura."""
import pytest
from fastapi import HTTPException
import reglas_proceso_anual as r
def curso(**kw):
    base = {"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1° Medio A",
            "capacidad_autorizada": 40, "cupos_ofrecidos": 35, "reconocimiento_oficial": True,
            "rex_reconocimiento_numero": "REX 1"}
    base.update(kw)
    return base
FILA_CONFIRMADA = {"estructura_confirmada_en": "2026-12-01", "sae_estado": "pendiente"}
REGIMEN_OK = {"configurado": True}
def items(checklist):
    return {i["codigo"]: i for i in checklist}
# ------------------------------------------------------------------ transiciones
@pytest.mark.parametrize("origen,destino,esperado", [
    ("no_iniciado", "en_configuracion", True), ("en_configuracion", "activo", True), ("activo", "cerrado", True),
    ("no_iniciado", "activo", False), ("en_configuracion", "cerrado", False), ("activo", "en_configuracion", False),
    ("cerrado", "activo", False), ("cerrado", "en_configuracion", False), ("activo", "activo", False),
])
def test_transiciones(origen, destino, esperado):
    assert r.transicion_valida(origen, destino) is esperado
def test_estados_del_modelo():
    assert r.ESTADOS == ("no_iniciado", "en_configuracion", "activo", "cerrado")
# ------------------------------------------------------------------ checklist
def test_checklist_completo_permite_activar():
    c = r.calcular_checklist(FILA_CONFIRMADA, [curso()], True, False, REGIMEN_OK)
    assert r.puede_activar(c) and r.faltantes(c) == []
    assert all(i["ok"] for i in c)
def test_checklist_vacio_lista_los_tres_pasos_obligatorios():
    c = r.calcular_checklist(None, [], False, False, {"configurado": False})
    f = r.faltantes(c)
    assert len(f) == 3
    assert any("estructura" in t for t in f) and any("SAE" in t for t in f) and any("regimen" in t for t in f)
def test_estructura_sin_confirmar_no_cuenta_aunque_haya_cursos():
    c = r.calcular_checklist({"estructura_confirmada_en": None}, [curso()], True, False, REGIMEN_OK)
    assert items(c)["estructura"]["ok"] is False
    assert "confirme" in items(c)["estructura"]["detalle"]
def test_estructura_con_cupos_distintos_de_la_capacidad_igual_esta_ok():
    # Los cupos ya no se ingresan: lo que mande el cliente se ignora y manda la capacidad.
    c = r.calcular_checklist(FILA_CONFIRMADA, [curso(cupos_ofrecidos=50)], True, False, REGIMEN_OK)
    assert items(c)["estructura"]["ok"] is True
def test_estructura_sin_capacidad_o_cupos_no_esta_ok():
    c = r.calcular_checklist(FILA_CONFIRMADA, [curso(capacidad_autorizada=None)], True, False, REGIMEN_OK)
    assert items(c)["estructura"]["ok"] is False
def test_sae_pendiente_se_resuelve_con_lista_o_con_no_aplica():
    sin = r.calcular_checklist(FILA_CONFIRMADA, [curso()], False, False, REGIMEN_OK)
    assert items(sin)["sae"]["ok"] is False
    assert items(r.calcular_checklist(FILA_CONFIRMADA, [curso()], True, False, REGIMEN_OK))["sae"]["ok"] is True
    assert items(r.calcular_checklist(FILA_CONFIRMADA, [curso()], False, True, REGIMEN_OK))["sae"]["ok"] is True
def test_colegio_sin_sae_aplicable_pide_declarar_no_aplica():
    c = r.calcular_checklist(FILA_CONFIRMADA, [curso()], False, False, REGIMEN_OK, sae_aplicable=False)
    assert items(c)["sae"]["ok"] is False and "no aplica" in items(c)["sae"]["detalle"]
def test_reconocimiento_es_informativo_no_obligatorio():
    c = r.calcular_checklist(FILA_CONFIRMADA, [curso(reconocimiento_oficial=None)], True, False, REGIMEN_OK)
    rec = items(c)["reconocimiento"]
    assert rec["ok"] is False and rec["obligatorio"] is False
    assert r.puede_activar(c)
def test_sae_aplicable_por_tipos():
    assert r.sae_aplicable_por_tipos({110, 310}) is True
    assert r.sae_aplicable_por_tipos({10}) is False
    assert r.sae_aplicable_por_tipos({363, 212}) is False
    assert r.sae_aplicable_por_tipos({10, 110}) is True
    assert r.sae_aplicable_por_tipos(set()) is True
def test_tipos_fuera_del_proceso():
    assert r.tipo_en_proceso(110) and r.tipo_en_proceso(310) and r.tipo_en_proceso(410)
    assert not r.tipo_en_proceso(363) and not r.tipo_en_proceso(212) and not r.tipo_en_proceso(165)
# ------------------------------------------------------------------ validar_estructura
def test_estructura_valida_al_confirmar():
    ok, err = r.validar_estructura([curso(), curso(letra="B", curso_etiqueta="1° Medio B")], confirmar=True)
    assert err == [] and len(ok) == 2
def test_borrador_admite_capacidad_vacia_y_los_cupos_enviados_se_ignoran():
    ok, err = r.validar_estructura([curso(capacidad_autorizada=None, cupos_ofrecidos=None)], confirmar=False)
    assert err == [] and len(ok) == 1
    ok, err = r.validar_estructura([curso(capacidad_autorizada=40, cupos_ofrecidos=41)], confirmar=False)
    assert err == [] and ok[0]["capacidad_autorizada"] == 40 and ok[0]["cupos_ofrecidos"] == 40
def test_confirmar_solo_exige_capacidad_y_escribe_cupos_igual_a_la_capacidad():
    _, err = r.validar_estructura([curso(capacidad_autorizada=None, cupos_ofrecidos=None)], confirmar=True)
    assert err and "capacidad autorizada" in err[0] and "cupos" not in err[0]
    ok, err = r.validar_estructura([curso(capacidad_autorizada=35, cupos_ofrecidos=None)], confirmar=True)
    assert err == [] and ok[0]["cupos_ofrecidos"] == 35
def test_confirmar_sin_cursos_falla():
    _, err = r.validar_estructura([], confirmar=True)
    assert err and "al menos un curso" in err[0]
def test_curso_duplicado():
    _, err = r.validar_estructura([curso(), curso(letra="a")], confirmar=False)
    assert any("repetido" in e for e in err)
@pytest.mark.parametrize("letra", ["", "AAAA", "1", "A1", "Ñ"])
def test_letra_invalida(letra):
    ok, err = r.validar_estructura([curso(letra=letra)])
    assert ok == [] and "letra" in err[0]
@pytest.mark.parametrize("letra", ["A", "b", "AB", "abc"])
def test_letra_valida_se_pasa_a_mayuscula(letra):
    ok, err = r.validar_estructura([curso(letra=letra)])
    assert err == [] and ok[0]["letra"] == letra.upper()
def test_tipo_inexistente_y_tipo_excluido():
    _, err = r.validar_estructura([curso(cod_tipo_ensenanza=999)])
    assert "catalogo" in err[0]
    _, err = r.validar_estructura([curso(cod_tipo_ensenanza=363)])
    assert "adultos" in err[0]
@pytest.mark.parametrize("grado", [0, 9, 20])
def test_grado_fuera_de_rango(grado):
    _, err = r.validar_estructura([curso(cod_grado=grado)])
    assert err and "grado" in err[0]
def test_error_de_fila_no_detiene_las_demas():
    ok, err = r.validar_estructura([curso(curso_etiqueta=""), curso(letra="B", curso_etiqueta="1° Medio B")])
    assert len(ok) == 1 and len(err) == 1
# ------------------------------------------------------------------ motivo
def test_motivo_valido_y_limites():
    assert r.validar_motivo("  Se agrega un curso por demanda  ") == "Se agrega un curso por demanda"
    for malo in ("corto", None, "x" * 501):
        with pytest.raises(HTTPException) as e:
            r.validar_motivo(malo)
        assert e.value.status_code == 422
