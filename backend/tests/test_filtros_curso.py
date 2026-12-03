"""Deduplicacion de cursos por clave normalizada y filtro SQL por esa clave."""
import filtros_curso as cf
from alcance_cursos import clave_curso


def test_agrupa_variantes_en_una_etiqueta_canonica():
    r = cf.agrupar_cursos(["3° Medio A", "3° medio A", "3º MEDIO  a", "3° Medio B", None, ""])
    assert r == ["3° Medio A", "3° Medio B"]


def test_cursos_por_anio_y_plan_no_mezcla_anios_ni_tipos():
    filas = [(2026, 310, "1° Medio A"), (2027, 310, "1° medio A"), (2027, 310, "1° Medio A"), (2026, 110, "8° Básico A"),
             (2025, 310, "4° Medio A")]
    r = cf.cursos_por_anio_y_plan(filas)
    assert r["cursos_por_anio_plan"]["2026|310"] == ["1° Medio A"]
    assert r["cursos_por_anio_plan"]["2027|310"] == ["1° Medio A"]
    assert "2027|110" not in r["cursos_por_anio_plan"]
    assert r["cursos_por_anio"]["2026"] == ["1° Medio A", "8° Básico A"]
    assert r["cursos_por_plan"]["310"] == ["1° Medio A", "4° Medio A"]
    assert r["cursos"] == ["1° Medio A", "4° Medio A", "8° Básico A"]


def test_condicion_curso_usa_la_clave_del_servidor():
    sql, params = cf.condicion_curso("m.curso", "3° Medio A")
    assert params == [clave_curso("3° medio a")] == ["3 medio a"]
    assert "lower(" in sql and "m.curso" in sql and sql.endswith("= %s")
    assert "%" not in sql.replace("%s", "")
    assert cf.condicion_curso("m.curso", "  ") == ("", [])
    assert cf.condicion_curso("m.curso", None) == ("", [])


def test_etiqueta_con_enie_y_tildes_es_estable():
    assert clave_curso("Párvulos Ñandú A") == "parvulos nandu a"
    assert "\u00f1" in cf.sql_clave("m.curso")
