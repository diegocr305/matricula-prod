"""Validacion de modificaciones y suspensiones: alcance por curso, sin negativos, letra y fecha dentro del anio."""
from datetime import date

import pytest
from fastapi import HTTPException

import reglas_alcance_calendario as reglas
from services import alcance_calendario as svc


def test_todo_el_colegio_es_valido():
    assert reglas.validar_alcance(None, None, None) == (None, None, None)
    assert reglas.validar_alcance(None, None, "") == (None, None, None)


def test_curso_completo_normaliza_letra():
    assert reglas.validar_alcance(310, 1, " a ") == (310, 1, "A")


@pytest.mark.parametrize("tipo,grado", [(-7, 1), (310, -1), (0, 1), (310, 0)])
def test_rechaza_negativos_y_cero(tipo, grado):
    with pytest.raises(ValueError, match="positivo"):
        reglas.validar_alcance(tipo, grado, "A")


@pytest.mark.parametrize("letra", ["1", "A1", "ABCD", "A-", "@"])
def test_letra_invalida(letra):
    with pytest.raises(ValueError, match="letra"):
        reglas.validar_alcance(310, 1, letra)


def test_grado_o_letra_sin_tipo():
    with pytest.raises(ValueError, match="tipo de ensenanza"):
        reglas.validar_alcance(None, 3, None)
    with pytest.raises(ValueError, match="letra"):
        reglas.validar_alcance(310, None, "A")


def test_fecha_dentro_del_anio():
    reglas.validar_fecha_en_anio(date(2027, 6, 15), 2027)
    with pytest.raises(ValueError, match="dentro del anio 2027"):
        reglas.validar_fecha_en_anio(date(2026, 12, 31), 2027)
    with pytest.raises(ValueError):
        reglas.validar_anio(1500)


class CursorFalso:
    def __init__(self, existe=True):
        self.existe = existe
        self.consultas = []
        self._ultima = ""

    def execute(self, sql, params=()):
        self.consultas.append((sql, params))
        self._ultima = sql

    def fetchone(self):
        if "to_regclass" in self._ultima:
            return (True,)
        return (1,) if self.existe else None


def datos(**extra):
    base = {"anio": 2027, "fecha": date(2027, 6, 15), "cod_tipo_ensenanza": None, "cod_grado": None, "letra": None}
    base.update(extra)
    return base


def test_servidor_todo_el_colegio_no_consulta_cursos():
    cur = CursorFalso()
    assert svc.validar_y_normalizar(cur, 17, datos()) == (None, None, None)
    assert not any("matriculas.curso" in c[0] for c in cur.consultas)


def test_servidor_curso_existente():
    cur = CursorFalso(existe=True)
    assert svc.validar_y_normalizar(cur, 17, datos(cod_tipo_ensenanza=310, cod_grado=1, letra="a")) == (310, 1, "A")
    sql, params = [c for c in cur.consultas if "FROM matriculas.curso" in c[0]][0]
    assert params == (17, 2027, 310, 1, "A")


def test_servidor_curso_inexistente_responde_422_en_espanol():
    with pytest.raises(HTTPException) as e:
        svc.validar_y_normalizar(CursorFalso(existe=False), 17, datos(cod_tipo_ensenanza=310, cod_grado=9, letra="Z"))
    assert e.value.status_code == 422 and "no existe en este colegio" in e.value.detail


def test_servidor_rechaza_negativo_y_fecha_fuera_del_anio():
    with pytest.raises(HTTPException) as e:
        svc.validar_y_normalizar(CursorFalso(), 17, datos(cod_tipo_ensenanza=-7, cod_grado=1))
    assert e.value.status_code == 422 and "positivo" in e.value.detail
    with pytest.raises(HTTPException) as e2:
        svc.validar_y_normalizar(CursorFalso(), 17, datos(fecha=date(2028, 1, 10)))
    assert e2.value.status_code == 422 and "2027" in e2.value.detail


def test_servidor_rechaza_fechas_de_documento_absurdas():
    with pytest.raises(HTTPException) as e:
        svc.validar_y_normalizar(CursorFalso(), 17, datos(oficio_fecha=date(1900, 1, 1)), campos_fecha=("fecha",))
    assert e.value.status_code == 422 and "oficio" in e.value.detail
