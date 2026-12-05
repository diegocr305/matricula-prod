"""Reglas puras de la proyeccion de demanda contra cupos y de las alertas del proceso anual."""
import pytest
import reglas_proyeccion as p
def grado(etiqueta="1° medio", **kw):
    g = p.proyectar_grado(kw.pop("continuidad", 0), kw.pop("nuevos", 0), kw.pop("cupos", 0))
    g["etiqueta"] = etiqueta
    return g
def alertas(**kw):
    base = dict(estado_proceso="en_configuracion", sae_aplicable=True, lista_sae=True, sae_no_aplica=False,
                estructura_confirmada=True, grados=[], cursos=[], pasos_pendientes=[])
    base.update(kw)
    return p.construir_alertas(**base)
def codigos(al):
    return [a["codigo"] for a in al]
def test_constantes_documentadas():
    assert p.HOLGURA_PCT == 0.25 and p.HOLGURA_MIN_CUPOS == 10
def test_demanda_es_continuidad_mas_nuevos_sin_doble_conteo():
    g = p.proyectar_grado(100, 20, 150)
    assert g["demanda"] == 120 and g["oferta"] == 150 and g["diferencia"] == 30
def test_deficit():
    g = p.proyectar_grado(140, 20, [40, 40, 40])
    assert g["estado"] == p.DEFICIT and g["diferencia"] == -40
def test_equilibrado_dentro_del_umbral():
    # oferta 120, demanda 110: diferencia 10 < max(10, 25% de 120 = 30)
    assert p.proyectar_grado(110, 0, 120)["estado"] == p.EQUILIBRADO
def test_igual_a_la_oferta_es_equilibrado():
    assert p.proyectar_grado(100, 20, 120)["estado"] == p.EQUILIBRADO
def test_holgura_excesiva_en_el_umbral_exacto():
    # oferta 200, umbral max(10, 50) = 50: diferencia 50 ya es holgura excesiva, 49 no
    assert p.proyectar_grado(150, 0, 200)["estado"] == p.HOLGURA_EXCESIVA
    assert p.proyectar_grado(151, 0, 200)["estado"] == p.EQUILIBRADO
def test_holgura_usa_el_minimo_de_10_cupos_en_oferta_chica():
    # oferta 20: 25% = 5, pero el minimo es 10
    assert p.proyectar_grado(11, 0, 20)["estado"] == p.EQUILIBRADO
    assert p.proyectar_grado(10, 0, 20)["estado"] == p.HOLGURA_EXCESIVA
def test_grado_con_demanda_sin_cursos():
    g = p.proyectar_grado(30, 5, [])
    assert g["estado"] == p.SIN_OFERTA and g["oferta"] == 0
    assert p.proyectar_grado(30, 5, None)["estado"] == p.SIN_OFERTA
def test_curso_sin_demanda():
    assert p.proyectar_grado(0, 0, [40])["estado"] == p.SIN_DEMANDA
def test_sin_demanda_ni_oferta_es_equilibrado():
    assert p.proyectar_grado(0, 0, [])["estado"] == p.EQUILIBRADO
def test_sin_lista_sae_los_nuevos_son_cero():
    g = p.proyectar_grado(90, 0, [40, 40, 40])
    assert g["demanda"] == 90
def test_curso_de_mas_si_quitar_el_menor_sigue_cubriendo():
    assert p.proyectar_grado(60, 0, [40, 40, 40])["curso_de_mas"] is True
    assert p.proyectar_grado(90, 0, [40, 40, 40])["curso_de_mas"] is False
    assert p.proyectar_grado(10, 0, [40])["curso_de_mas"] is False
def test_cupos_none_se_tratan_como_cero_en_lista():
    assert p.proyectar_grado(10, 0, [None, 20])["oferta"] == 20
def test_avance():
    a = p.avance(50, 20, 10, 100)
    assert a["pct_matriculados"] == 50.0 and a["pct_confirmados"] == 20.0 and a["pct_firmados"] == 10.0
    assert p.avance(0, 0, 0, 0)["pct_matriculados"] is None
# ------------------------------------------------------------------ alertas
def test_sin_lista_sae_es_critica_solo_si_el_sae_aplica():
    assert "sin_lista_sae" in codigos(alertas(lista_sae=False))
    assert next(a for a in alertas(lista_sae=False) if a["codigo"] == "sin_lista_sae")["nivel"] == p.CRITICA
    assert "sin_lista_sae" not in codigos(alertas(lista_sae=False, sae_aplicable=False))
    assert "sin_lista_sae" not in codigos(alertas(lista_sae=False, sae_no_aplica=True))
def test_estructura_no_confirmada():
    assert "estructura_no_confirmada" in codigos(alertas(estructura_confirmada=False))
def test_alertas_por_estado_de_grado_y_niveles():
    gs = [grado("7° básico", continuidad=30, cupos=0), grado("8° básico", continuidad=60, cupos=40),
          grado("1° medio", cupos=40), grado("2° medio", continuidad=10, cupos=60),
          grado("3° medio", continuidad=38, cupos=40)]
    al = alertas(grados=gs)
    por = {a["codigo"]: a for a in al}
    assert por["grado_con_demanda_sin_cursos"]["nivel"] == p.CRITICA
    assert por["deficit_cupos"]["nivel"] == p.CRITICA and por["deficit_cupos"]["cantidad"] == 20
    assert por["curso_sin_demanda"]["nivel"] == p.ADVERTENCIA
    assert por["holgura_excesiva"]["nivel"] == p.ADVERTENCIA
    assert len([a for a in al if a["codigo"] in ("deficit_cupos", "grado_con_demanda_sin_cursos")]) == 2
def test_holgura_excesiva_menciona_curso_de_mas():
    al = alertas(grados=[grado("1° medio", continuidad=60, cupos=[40, 40, 40])])
    assert "Podria sobrar un curso" in al[0]["texto"]
def test_cupos_sobre_capacidad():
    al = alertas(cursos=[{"etiqueta": "1° Medio A", "capacidad": 40, "cupos": 45}, {"etiqueta": "1° Medio B", "capacidad": 40, "cupos": 40}])
    assert codigos(al) == ["cupos_sobre_capacidad"] and al[0]["cantidad"] == 5
def test_alertas_de_sae_y_curso_no_confirmado():
    al = alertas(prematricula_fuera_lista=3, continua_sin_prematricula=4, prematricula_curso_no_confirmado=7)
    por = {a["codigo"]: a for a in al}
    assert por["prematricula_en_curso_no_confirmado"]["nivel"] == p.CRITICA and por["prematricula_en_curso_no_confirmado"]["cantidad"] == 7
    assert por["prematricula_fuera_de_lista_sae"]["cantidad"] == 3 and por["continua_sin_prematricula"]["cantidad"] == 4
def test_paso_pendiente_solo_si_el_proceso_no_esta_activo():
    assert "paso_activacion_pendiente" in codigos(alertas(pasos_pendientes=["x"]))
    assert "paso_activacion_pendiente" not in codigos(alertas(pasos_pendientes=["x"], estado_proceso="activo"))
def test_estructura_modificada_despues_de_activar():
    assert "estructura_modificada_despues_de_activar" in codigos(alertas(estado_proceso="activo", modificaciones_tras_activar=2))
def test_orden_critica_advertencia_info():
    al = alertas(estructura_confirmada=False, pasos_pendientes=["x"], cursos=[{"etiqueta": "A", "capacidad": 1, "cupos": 2}])
    assert [a["nivel"] for a in al] == sorted([a["nivel"] for a in al], key=lambda n: {"critica": 0, "advertencia": 1, "info": 2}[n])
    assert p.contar_por_nivel(al)["critica"] == 1
def test_las_alertas_no_llevan_datos_personales():
    al = alertas(lista_sae=False, estructura_confirmada=False, pasos_pendientes=["x"], prematricula_fuera_lista=2,
                 grados=[grado("1° medio", continuidad=100, cupos=10)])
    for a in al:
        assert set(a) == {"codigo", "nivel", "texto", "cantidad"}
        assert "run" not in a["texto"].lower().split()
