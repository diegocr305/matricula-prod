"""Reglas puras de promocion (reglas_promocion): mapa por nivel, egresos, exclusiones y curso canonico."""
import pytest

import reglas_promocion as rp

TODOS = {10, 110, 310, 410, 510, 610, 810}


def dest(tipo, grado, impartidos=TODOS):
    return rp.destino_promocion(tipo, grado, impartidos)


def test_parvularia_pares_conocidos():
    d = dest(10, 4)
    assert (d["accion"], d["cod_tipo_ensenanza"], d["cod_grado"]) == ("promueve", 10, 5)
    d = dest(10, 5)
    assert (d["accion"], d["cod_tipo_ensenanza"], d["cod_grado"], d["label"]) == ("promueve", 110, 1, "1° básico")


@pytest.mark.parametrize("grado", [1, 2])  # el grado 3 (Nivel Medio Mayor) ya promueve a Pre-kinder
def test_parvularia_sala_cuna_y_medio_sin_regla(grado):
    assert dest(10, grado)["accion"] == "sin_regla"


@pytest.mark.parametrize("grado", range(1, 8))
def test_basica_promueve_al_siguiente(grado):
    d = dest(110, grado)
    assert (d["accion"], d["cod_tipo_ensenanza"], d["cod_grado"]) == ("promueve", 110, grado + 1)


def test_8_basico_pasa_a_1_medio():
    d = dest(110, 8)
    assert (d["accion"], d["cod_tipo_ensenanza"], d["cod_grado"], d["nivel"]) == ("promueve", 310, 1, "Educación Media")
    assert rp.construir_curso(d["label"], "A") == "1° Medio A"


def test_8_basico_en_colegio_solo_basico_egresa_del_establecimiento():
    assert dest(110, 8, {110})["accion"] == "egresa_establecimiento"
    assert dest(110, 8, {110, 310})["accion"] == "promueve"


@pytest.mark.parametrize("tipo", [310, 410, 510, 610, 810])
def test_media_1_a_3_promueve_y_4_egresa(tipo):
    for g in (1, 2, 3):
        d = dest(tipo, g)
        assert (d["accion"], d["cod_tipo_ensenanza"], d["cod_grado"]) == ("promueve", tipo, g + 1)
    assert dest(tipo, 4)["accion"] == "egresa"


@pytest.mark.parametrize("tipo", [165, 167, 363, 463, 563, 663, 212, 214, 215, 216, 218])
def test_adultos_y_especial_excluidos(tipo):
    assert dest(tipo, 1)["accion"] == "excluido"


def test_par_desconocido_sin_regla():
    assert dest(110, 9)["accion"] == "sin_regla"
    assert dest(999, 1)["accion"] == "sin_regla"
    assert dest(None, 1)["accion"] == "sin_regla"
    assert dest(310, "x")["accion"] == "sin_regla"


def test_sin_tipos_impartidos_no_verifica():
    assert rp.destino_promocion(110, 8)["accion"] == "promueve"


def test_construir_curso_canonico():
    assert rp.construir_curso("1° medio", "A") == "1° Medio A"
    assert rp.construir_curso("8° básico", " b ") == "8° Básico B"
    assert rp.construir_curso("2° medio", None) == "2° Medio"


def test_tipos_con_sae():
    assert 110 in rp.TIPOS_CON_SAE and 310 in rp.TIPOS_CON_SAE and 10 not in rp.TIPOS_CON_SAE
