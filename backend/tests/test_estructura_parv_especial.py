"""Parvularia completa (Medio Mayor y grados historicos) y educacion especial (212 a 218) en la estructura del proceso anual."""
import reglas_promocion as rp
import reglas_proceso_anual as rpa
from services import proceso_anual_service as pas
from services import proyeccion_service
from tests._proceso_fake import BD, Cur, instalar
DIRECTOR = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 9, "alcance_cursos": None}
def _fila(tipo, grado, letra, etiqueta, cap=30, cup=30):
    return {"cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra, "curso_etiqueta": etiqueta,
            "capacidad_autorizada": cap, "cupos_ofrecidos": cup}
def test_parvularia_acepta_medio_mayor_y_grados_historicos():
    filas = [_fila(10, 3, "A", "Nivel Medio Mayor A"), _fila(10, 6, "A", "Sala Cuna Menor A"), _fila(10, 10, "A", "Heterogéneo A")]
    validas, errores = rpa.validar_estructura(filas, confirmar=True)
    assert errores == [] and len(validas) == 3
def test_especial_acepta_sus_grados_reales_y_rechaza_los_ajenos():
    ok = [_fila(214, g, "A", f"Grado {g} A") for g in (22, 23, 24, 25, 1, 8, 31, 32)]
    validas, errores = rpa.validar_estructura(ok)
    assert errores == [] and len(validas) == 8
    _v, errores = rpa.validar_estructura([_fila(214, 9, "A", "Grado 9 A"), _fila(110, 24, "A", "Grado 24 A")])
    assert len(errores) == 2
def test_adultos_siguen_rechazados():
    _v, errores = rpa.validar_estructura([_fila(363, 1, "A", "1° Medio Adultos A")])
    assert len(errores) == 1 and "adultos" in errores[0]
def test_el_mapa_agrega_medio_mayor_a_pre_kinder():
    d = rp.destino_promocion(10, 3, {10, 110})
    assert (d["accion"], d["cod_tipo_ensenanza"], d["cod_grado"]) == (rp.ACCION_PROMUEVE, 10, 4)
    assert (10, 3) in rp.GRADOS_DE_INGRESO
    assert rp.destino_promocion(10, 1, {10})["accion"] == rp.ACCION_SIN_REGLA
    assert rp.destino_promocion(214, 24, {214})["accion"] == rp.ACCION_EXCLUIDO
def test_etiquetas_canonicas():
    assert rp.etiqueta_grado_curso(10, 3) == "Nivel Medio Mayor"
    assert rp.etiqueta_grado_curso(214, 24) == "Nivel de Transición 1"
    assert rp.etiqueta_grado_curso(214, 8) == "8° Básico" and rp.etiqueta_grado_curso(214, 31) == "Laboral 1"
    assert rp.construir_curso(rp.etiqueta_grado_curso(214, 24), "A") == "Nivel de Transición 1 A"
def test_grados_disponibles_para_un_colegio_especial_y_parvulario():
    g = rpa.grados_disponibles({214}, [(214, 23), (10, 6)], [])
    por_tipo = {(x["cod_tipo_ensenanza"], x["cod_grado"]): x["etiqueta"] for x in g}
    assert por_tipo[(10, 3)] == "Nivel Medio Mayor" and por_tipo[(10, 6)] == "Sala Cuna Menor"
    assert por_tipo[(214, 24)] == "Nivel de Transición 1" and por_tipo[(214, 22)] == "Nivel Medio Menor" and (214, 31) in por_tipo
    assert not any(t in (110, 310) for t, _ in por_tipo)
    assert rpa.solo_especial({214}) and not rpa.solo_especial({214, 110}) and not rpa.solo_especial(set())
def test_la_propuesta_repite_los_cursos_especiales_y_avisa_que_es_opcional(monkeypatch):
    bd = instalar(monkeypatch, BD())
    bd.cuando("GROUP BY m.cod_tipo_ensenanza", [(214, 23, "A", 20), (214, 24, "B", 18), (214, 25, "A", 15)])
    bd.cuando("SELECT DISTINCT m.cod_tipo_ensenanza", [(214, 23), (214, 24), (214, 25)])
    bd.cuando("SELECT DISTINCT cod_tipo_ensenanza", [(214,)])
    r = pas.propuesta_estructura(DIRECTOR, 2027, 9)
    etiquetas = {(f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]): f["curso_etiqueta"] for f in r["filas"]}
    assert etiquetas == {(214, 23, "A"): "Nivel Medio Mayor A", (214, 24, "B"): "Nivel de Transición 1 B",
                         (214, 25, "A"): "Nivel de Transición 2 A"}
    assert r["no_siguen"] == [] and r["solo_especial"] is True
    assert any(g["cod_tipo_ensenanza"] == 10 and g["cod_grado"] == 3 for g in r["grados_disponibles"])
def test_la_proyeccion_ignora_los_cursos_especiales(monkeypatch):
    bd = instalar(monkeypatch, BD())
    bd.cuando("GROUP BY m.cod_tipo_ensenanza, m.cod_grado", [(214, 24, 10, 5, 0, 0), (10, 4, 20, 10, 0, 0)])
    bd.cuando("SELECT COUNT(*)", [(0,)])
    estructura = [_fila(214, 24, "A", "Nivel de Transición 1 A"), _fila(10, 4, "A", "1er nivel de Transición (Pre-kinder) A")]
    calc = {"fila": None, "estructura": estructura, "lista_sae": False, "no_aplica": False, "sae_aplicable": True,
            "checklist": rpa.calcular_checklist(None, estructura, False, False, {"configurado": False}, None, True), "disponible": True}
    r = proyeccion_service.proyeccion_cur(Cur(bd), 9, 2027, calc)
    assert [(g["cod_tipo_ensenanza"], g["cod_grado"]) for g in r["grados"]] == [(10, 4)]