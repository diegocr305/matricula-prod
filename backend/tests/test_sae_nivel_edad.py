"""Bloqueo SAE por nivel de ensenanza y aviso de edad (steering 27). BD simulada, sin red."""
import inspect
import re
import pytest
from fastapi import HTTPException
import reglas_nivel_edad as rne
import reglas_sae as rs
from _sae_fake import ANIO, EST, Cur, bd, fila_resultado, usuario  # noqa: F401  (bd es fixture)
from services import matricula_service as ms
from services import sae_service as svc

RUN = "12345678-5"


def _exigir(bd, tipo, grado, **kw):
    return svc.exigir_permiso_matricula(Cur(bd), usuario(), ANIO, EST, run=RUN, cod_tipo=tipo, cod_grado=grado,
                                        previas=[], **kw)


# ---- nivel ----
@pytest.mark.parametrize("tipo,nivel", [
    (10, "parvularia"), (110, "basica"), (310, "media"), (410, "media"), (510, "media"), (610, "media"), (810, "media"),
    (212, None), (165, None), (363, None), (None, None), ("x", None)])
def test_nivel_de_tipo(tipo, nivel):
    assert rne.nivel_de_tipo(tipo) == nivel


def test_parvularia_contra_media_bloquea_con_mensaje_claro(bd):
    """Caso del incidente: SAE 1° medio (310) y se matricula en pre-kinder (10, grado 4)."""
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", tipo=310, grado=1)
    with pytest.raises(HTTPException) as e:
        _exigir(bd, 10, 4, validar_nivel=True)
    assert e.value.status_code == 409
    assert "Educación Media (1° medio)" in e.value.detail and "Educación Parvularia" in e.value.detail
    assert "excepción SAE" in e.value.detail


@pytest.mark.parametrize("tipo_sae,tipo_elegido", [(310, 410), (310, 810), (410, 310), (310, 310)])
def test_media_hc_y_tp_son_el_mismo_nivel(bd, tipo_sae, tipo_elegido):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", tipo=tipo_sae, grado=1)
    ev = _exigir(bd, tipo_elegido, 1, validar_nivel=True)  # no lanza 409; a lo sumo el aviso grado_distinto de siempre
    assert ev["accion"] in ("permitir", "advertir") and ev["codigo"] in ("ok", "grado_distinto")


def test_mismo_nivel_otro_grado_solo_advierte(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", tipo=310, grado=1)
    ev = _exigir(bd, 310, 3, validar_nivel=True)
    assert ev["accion"] == "advertir" and ev["codigo"] == "grado_distinto"


def test_basica_contra_media_bloquea(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "continua", tipo=110, grado=8)
    with pytest.raises(HTTPException) as e:
        _exigir(bd, 310, 1, validar_nivel=True)
    assert "Educación Básica (8° básico)" in e.value.detail


def test_alumno_fuera_de_la_lista_no_se_bloquea_por_nivel():
    ev = rs.evaluar(None, True, True, tipo_sae=None, tipo_elegido=10, validar_nivel=True)
    assert ev["accion"] == "advertir" and ev["codigo"] == "no_figura_del_colegio"


def test_sin_lista_no_bloquea(bd):
    bd.lista = False
    ev = _exigir(bd, 10, 4, validar_nivel=True)
    assert ev["accion"] == "permitir" and ev["codigo"] == "lista_no_cargada"


@pytest.mark.parametrize("tipo", [212, 216, 165, 363, 463])
def test_especial_y_adultos_no_se_comparan(bd, tipo):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", tipo=310, grado=1)
    assert _exigir(bd, tipo, 1, validar_nivel=True)["accion"] in ("permitir", "advertir")
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", tipo=tipo, grado=1)
    assert _exigir(bd, 10, 4, validar_nivel=True)["accion"] in ("permitir", "advertir")


def test_sin_validar_nivel_no_bloquea_renovacion_ni_otros_flujos(bd):
    """Renovacion, cambio de curso, etc. no piden validar_nivel: el comportamiento anterior (solo aviso) se mantiene."""
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", tipo=310, grado=1)
    ev = _exigir(bd, 10, 4)
    assert ev["accion"] == "advertir" and ev["codigo"] == "grado_distinto"


def test_solo_la_matricula_nueva_pide_validar_nivel():
    crear = inspect.getsource(ms.crear_nueva_matricula_db)
    assert re.search(r"validar_nivel\s*=\s*True", crear)
    for nombre, f in inspect.getmembers(ms, inspect.isfunction):
        if nombre != "crear_nueva_matricula_db" and f.__module__ == ms.__name__:
            assert "validar_nivel" not in inspect.getsource(f), nombre


def test_excepcion_autorizada_permite_el_nivel_distinto(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", tipo=310, grado=1)
    bd.exc_abierta = (55, "autorizada", "Familia pidió el cambio")
    ev = _exigir(bd, 10, 4, validar_nivel=True)
    assert ev["accion"] == "permitir" and ev["codigo"] == "excepcion_autorizada"
    assert ev["bloqueo_original"] == "nivel_distinto"


def test_excepcion_solicitada_sigue_bloqueando(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", tipo=310, grado=1)
    bd.exc_abierta = (55, "solicitada", "x")
    with pytest.raises(HTTPException):
        _exigir(bd, 10, 4, validar_nivel=True)


def test_se_puede_crear_excepcion_por_nivel(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", tipo=310, grado=1)
    r = svc.crear_excepcion(usuario("Colegio"), RUN, ANIO, "Familia pidió el cambio de nivel", None, None, 10, 4)
    assert r["estado"] == "autorizada"
    with pytest.raises(HTTPException) as e:  # sin el nivel elegido no hay bloqueo que excepcionar
        svc.crear_excepcion(usuario("Colegio"), RUN, ANIO, "Familia pidió el cambio de nivel")
    assert e.value.status_code == 409


# ---- edad ----
@pytest.mark.parametrize("tipo,grado,esperada", [
    (10, 4, 4), (10, 5, 5), (110, 1, 6), (110, 8, 13), (310, 1, 14), (410, 4, 17), (810, 2, 15)])
def test_edad_esperada(tipo, grado, esperada):
    assert rne.edad_esperada(tipo, grado) == esperada


def test_edad_al_31_de_marzo():
    assert rne.edad_al_corte("2013-03-31", 2027) == 14
    assert rne.edad_al_corte("2013-04-01", 2027) == 13
    assert rne.edad_al_corte(None, 2027) is None and rne.edad_al_corte("basura", 2027) is None


def test_aviso_edad_alumna_de_13_en_prekinder():
    a = rne.aviso_edad("2013-06-10", 2027, 10, 4)  # 13 años al 31-mar-2027 vs 4 esperados
    assert a and a["edad"] == 13 and a["esperada"] == 4 and "Pre-kínder" in a["mensaje"]


def test_aviso_edad_tolerancia_de_dos_anios():
    # 1° basico (6): 4 a 8 años no avisan; 3 y 9 sí.
    for edad, avisa in [(3, True), (4, False), (6, False), (8, False), (9, True)]:
        nac = f"{2027 - edad - 1}-12-31"  # cumple edad exacta al 31-mar-2027
        assert rne.edad_al_corte(nac, 2027) == edad
        assert bool(rne.aviso_edad(nac, 2027, 110, 1)) is avisa, edad


@pytest.mark.parametrize("tipo", [212, 214, 218, 165, 167, 363, 463, 563, 663])
def test_aviso_edad_no_aplica_a_especial_ni_adultos(tipo):
    assert rne.aviso_edad("1960-01-01", 2027, tipo, 1) is None


def test_aviso_edad_sin_fecha_o_sin_regla():
    assert rne.aviso_edad(None, 2027, 110, 1) is None
    assert rne.aviso_edad("", 2027, 110, 1) is None
    assert rne.aviso_edad("2010-01-01", 2027, 10, 2) is None  # sala cuna / nivel medio: sin regla


def test_el_aviso_de_edad_nunca_bloquea():
    ev = rs.evaluar("nuevo", True, True, tipo_sae=10, tipo_elegido=10, validar_nivel=True)
    assert ev["accion"] == "permitir"
    assert "aviso_edad" not in ev
