"""Equivalencia de media (steering 28): SAE 310 en colegios que imparten media tecnico-profesional, pre-matricula y monitoreo. Sin BD."""
import pytest
import reglas_oferta as ro
import reglas_promocion as rp
import reglas_proceso_anual as rpa
import reglas_proyeccion as rpy
import reglas_panel_proceso as rpp
from services import proyeccion_service as ps
def curso(tipo, grado, letra, cap=30):
    return {"cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra, "curso_etiqueta": f"{grado}° Medio {letra}",
            "capacidad_autorizada": cap, "cupos_ofrecidos": cap}
# ------------------------------------------------------------------ grupos
def test_grupos_310_sin_cursos_310_pasa_a_tp():
    m = rpy.construir_grupos_media([(410, 1), (510, 1), (410, 2)])
    assert m[(310, 1)] == (410, 1) and m[(510, 1)] == (410, 1) and m[(310, 2)] == (410, 2)
    assert (410, 1) not in m
def test_grupos_colegio_con_310_y_tp_no_cambia_el_310():
    m = rpy.construir_grupos_media([(310, 3), (410, 3), (310, 4)])
    assert (310, 3) not in m and (310, 4) not in m
def test_grupos_sin_tp_no_cambia_nada():
    assert rpy.construir_grupos_media([(310, 1), (110, 8)]) == {}
# ------------------------------------------------------------------ proyeccion del 1504
class _Cur:
    def execute(self, *a, **k): pass
    def fetchall(self): return []
def _calc(estructura):
    return {"fila": {"estado": "en_configuracion", "estructura_confirmada_en": "2026-12-09"}, "estructura": estructura, "lista_sae": False,
            "no_aplica": False, "sae_aplicable": True, "checklist": [], "disponible": True}
def _proyectar(monkeypatch, estructura, por_grado, nuevos):
    monkeypatch.setattr(ps, "_conteos_por_grado", lambda cur, i, a: por_grado)
    monkeypatch.setattr(ps, "_nuevos_sae_por_grado", lambda cur, i, a: nuevos)
    monkeypatch.setattr(ps, "_conteos_por_curso", lambda cur, i, a: {})
    monkeypatch.setattr(ps, "_prematricula_en_curso_no_confirmado", lambda *a: 0)
    monkeypatch.setattr(ps, "_modificaciones_tras_activar", lambda *a: 0)
    calc = _calc(estructura)
    calc["lista_sae"] = True
    monkeypatch.setattr(ps.sae_service, "_resumen_colegio_cur", lambda *a: {"conteos": {}})
    return ps.proyeccion_cur(_Cur(), 1, 2027, calc)
def _c(n):
    return {"continuidad": n, "matriculados": 0, "confirmados": 0, "firmados": 0}
def test_1504_demanda_310_se_suma_a_1_medio_tp_y_no_hay_alerta_sin_cursos(monkeypatch):
    estructura = [curso(410, 1, "A"), curso(410, 1, "B"), curso(510, 1, "A"), curso(410, 2, "A")]
    p = _proyectar(monkeypatch, estructura, {(310, 1): _c(100), (410, 2): _c(20)}, {(310, 1): 163})
    g1 = [g for g in p["grados"] if g["cod_grado"] == 1]
    assert len(g1) == 1 and g1[0]["cod_tipo_ensenanza"] == 410 and g1[0]["demanda"] == 263 and g1[0]["nuevos_sae"] == 163
    assert g1[0]["etiqueta"] == "1° medio técnico-profesional" and g1[0]["oferta"] == 90 and len(g1[0]["cursos"]) == 3
    assert not any(a["codigo"] == "grado_con_demanda_sin_cursos" for a in p["alertas"])
    assert not any("sobran" in a["texto"] and "demanda 0" in a["texto"] for a in p["alertas"])
    assert {"cod_tipo_ensenanza": 310, "cod_grado": 1, "continuidad": 100, "nuevos_sae": 163} in p["demanda_cruda"]
def test_colegio_con_310_y_tp_en_el_mismo_grado_no_cambia(monkeypatch):
    estructura = [curso(310, 3, "A"), curso(410, 3, "A")]
    p = _proyectar(monkeypatch, estructura, {(310, 3): _c(20), (410, 3): _c(25)}, {(310, 3): 5})
    por_tipo = {g["cod_tipo_ensenanza"]: g for g in p["grados"]}
    assert por_tipo[310]["demanda"] == 25 and por_tipo[410]["demanda"] == 25
def test_tp_sin_curso_del_mismo_grado_se_agrupa_con_los_otros_tp(monkeypatch):
    estructura = [curso(410, 3, "A", 30), curso(510, 3, "A", 30)]
    p = _proyectar(monkeypatch, estructura, {(410, 3): _c(20), (610, 3): _c(1)}, {})
    assert len(p["grados"]) == 1 and p["grados"][0]["demanda"] == 21 and p["grados"][0]["oferta"] == 60
def test_columna_nuevos_sae_por_curso_cuenta_el_310_en_los_cursos_tp():
    filas = [{**curso(410, 1, "A"), "matriculados": 0, "en_proceso": 0}, {**curso(410, 1, "B"), "matriculados": 0, "en_proceso": 0}]
    ro.anexar_vacantes(filas, {(310, 1): 40})
    assert filas[0]["nuevos_sae_grado"] == 40 and filas[0]["cursos_en_grado"] == 2 and filas[0]["vacantes_proyectadas"] == 20
# ------------------------------------------------------------------ pre-matricula (caso 1516)
SOLO_TP_1516 = {410, 510, 610, 110}
MEDIA_1516 = {1: {410: 90, 510: 30}, 2: {410: 80, 510: 30}}
def test_8_basico_en_colegio_solo_tp_promueve_a_1_medio_tp_con_mas_matricula():
    d = rp.destino_promocion(110, 8, SOLO_TP_1516, MEDIA_1516)
    assert (d["accion"], d["cod_tipo_ensenanza"], d["cod_grado"], d["label"]) == ("promueve", 410, 1, "1° medio")
    assert d["redirigido_tp"] is True
def test_empate_elige_el_primero_de_la_estructura():
    d = rp.destino_promocion(110, 8, {110, 510, 610}, {1: {510: 0, 610: 0}})
    assert d["cod_tipo_ensenanza"] == 510
def test_8_basico_sin_ninguna_media_egresa_del_establecimiento():
    assert rp.destino_promocion(110, 8, {110}, {})["accion"] == "egresa_establecimiento"
    assert rp.destino_promocion(110, 8, {110})["accion"] == "egresa_establecimiento"
def test_8_basico_con_310_en_el_grado_no_cambia():
    d = rp.destino_promocion(110, 8, {110, 310, 410}, {1: {310: 50, 410: 30}})
    assert d["cod_tipo_ensenanza"] == 310 and "redirigido_tp" not in d
def test_llamada_antigua_sin_media_por_grado_sigue_igual():
    assert rp.destino_promocion(110, 8, {110, 310})["cod_tipo_ensenanza"] == 310
def test_promocion_310_a_310_sin_310_en_el_grado_destino_va_a_tp():
    d = rp.destino_promocion(310, 1, {310, 410}, {1: {310: 5}, 2: {410: 40}})
    assert (d["cod_tipo_ensenanza"], d["cod_grado"], d["redirigido_tp"]) == (410, 2, True)
def test_tp_a_tp_no_se_toca():
    d = rp.destino_promocion(410, 1, {410, 510}, {2: {510: 40}})
    assert d["cod_tipo_ensenanza"] == 410 and "redirigido_tp" not in d
def test_letra_destino():
    assert rp.letra_destino("B", ["A", "B"]) == "B"
    assert rp.letra_destino("E", ["B", "A"]) == "A"
    assert rp.letra_destino("E", []) == "E"
# ------------------------------------------------------------------ monitoreo: jardines VTF, especial y adultos
@pytest.mark.parametrize("tipos,esperado", [({10}, False), ({212}, False), ({165, 363}, False), ({10, 212}, False), (set(), False),
                                            ({110}, True), ({10, 110}, True), ({310}, True), ({410}, True), ({212, 110}, True)])
def test_requiere_proceso(tipos, esperado):
    assert rpa.requiere_proceso(tipos) is esperado
def test_jardin_vtf_no_requiere_y_queda_verde():
    requiere = rpa.requiere_proceso({10})
    assert rpp.accion_sugerida(2027, "no_iniciado", requiere, False, 0, 80, 0, 0, 80) == "No requiere"
    assert rpp.semaforo("no_iniciado", requiere, 80, 0.0, None) == "verde"
