"""Texto libre de matricula.curso + cod_grado -> (grado, letra, clave) y agrupación de cursos para produccion/13_poblar_cursos.py."""
import importlib.util
from pathlib import Path

import pytest

from parseo_cursos import parsear_curso


@pytest.mark.parametrize("texto,grado,letra", [
    ("4° básico B", 4, "B"),
    ("2º Básico C", 2, "C"),
    ("1° medio A", 1, "A"),
    ("2° Medio E", 2, "E"),
    ("2do nivel (3° medio) A", 3, "A"),
    ("2do nivel (3° y 4° medio) K", 3, "K"),
    ("8° Básico P", 8, "P"),
])
def test_sin_cod_grado_el_grado_sale_del_texto(texto, grado, letra):
    p = parsear_curso(texto)
    assert (p["grado"], p["letra"]) == (grado, letra)
    assert p["grado_desde_texto"] is True


def test_el_cod_grado_de_la_matricula_manda_sobre_el_numero_del_texto():
    # parvularia: "2° nivel de Transición (Kinder)" es grado SIGE 5; EPJA: "Nivel Básico 3(7° y 8° básico)" es grado 3
    p = parsear_curso("2° nivel de Transición (Kinder) A", cod_grado_matricula=5)
    assert (p["grado"], p["letra"], p["grado_texto"], p["grado_desde_texto"]) == (5, "A", 2, False)
    p = parsear_curso("Nivel Básico 3(7° y 8° básico) C", cod_grado_matricula=3)
    assert (p["grado"], p["letra"]) == (3, "C")
    p = parsear_curso("Nivel Medio Mayor A", cod_grado_matricula=23)
    assert (p["grado"], p["letra"], p["grado_texto"]) == (23, "A", None)

def test_sin_letra_usa_la_de_la_matricula_o_vacia():
    assert parsear_curso("1° medio", letra_matricula="c")["letra"] == "C"
    assert parsear_curso("1° medio")["letra"] == ""


def test_no_confunde_una_palabra_con_la_letra():
    assert parsear_curso("1° medio")["letra"] == ""        # 'medio' no es una letra
    assert parsear_curso("Kinder", cod_grado_matricula=5)["letra"] == ""


def test_sin_grado_no_se_parsea():
    assert parsear_curso("Curso especial") is None
    assert parsear_curso("") is None and parsear_curso(None) is None


def test_clave_y_etiqueta_son_las_del_alcance():
    p = parsear_curso(" 8º BASICO  A ")
    assert p["clave"] == "8 basico a"
    assert p["etiqueta"]  # texto canónico para mostrar


def _cargar_script():
    ruta = Path(__file__).resolve().parent.parent / "produccion" / "13_poblar_cursos.py"
    spec = importlib.util.spec_from_file_location("poblar_cursos", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_agrupar_cursos_une_variantes_de_texto_y_lista_no_parseables():
    mod = _cargar_script()
    filas = [
        # (id_est, anio, cod_tipo, cod_grado, letra, texto, n)
        (17, 2026, 310, 1, "A", "1° Medio A", 30),
        (17, 2026, 310, 1, "A", "1º medio a", 5),     # misma clave de curso, otra escritura
        (17, 2026, 310, 2, "B", "2° medio B", 40),
        (17, 2026, 10, 5, "A", "Kinder A", 20),        # sin '°': cod_grado 5
        (17, 2026, None, 1, "A", "1° Medio Z", 2),     # sin tipo de enseñanza
        (17, 2026, 110, None, None, "Curso raro", 3),  # sin grado determinable
    ]
    cursos, no_cargados, est = mod.agrupar_cursos(filas)
    assert len(cursos) == 3
    primero = next(c for c in cursos if c["cod_grado"] == 1)
    assert primero["curso_textos"] == ["1° Medio A", "1º medio a"] and primero["matriculas"] == 35
    assert primero["curso_etiqueta"] == "1° Medio A"       # el texto más frecuente manda
    kinder = next(c for c in cursos if c["cod_tipo_ensenanza"] == 10)
    assert (kinder["cod_grado"], kinder["letra"]) == (5, "A")
    assert sum(no_cargados.values()) == 5 and len(no_cargados) == 2
    assert est["grado_texto_distinto_de_codigo"] == 0


def test_agrupar_cursos_usa_cod_grado_y_cuenta_cuando_el_texto_difiere():
    mod = _cargar_script()
    cursos, _, est = mod.agrupar_cursos([(17, 2026, 10, 5, "A", "2° nivel de Transición (Kinder) A", 7)])
    assert cursos[0]["cod_grado"] == 5 and est["grado_texto_distinto_de_codigo"] == 7