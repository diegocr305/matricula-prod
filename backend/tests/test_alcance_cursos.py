"""Alcance por curso: normalización, fail-closed y caché (lógica pura, sin BD)."""
import pytest
from fastapi import HTTPException

import alcance_cursos as ac


def test_clave_curso_ignora_mayusculas_tildes_grado_y_espacios():
    assert ac.clave_curso("8° básico a") == ac.clave_curso(" 8º BASICO  A ") == "8 basico a"
    assert ac.clave_curso("1° Medio A") == "1 medio a"
    assert ac.clave_curso("8° Básico A") != ac.clave_curso("8° Básico B")


def test_etiqueta_curso_es_canonica():
    assert ac.etiqueta_curso("8° básico a") == "8° Básico A"


def test_alcance_efectivo():
    assert ac.alcance_efectivo("Colegio", [(2027, "1 medio a")]) is None
    assert ac.alcance_efectivo("Visualizador_Colegio", []) is None
    assert ac.alcance_efectivo("Matriculador", []) is None
    assert ac.alcance_efectivo("Matriculador", [(2027, "1 medio a")]) == frozenset({(2027, "1 medio a")})
    assert ac.alcance_efectivo("Docente_Jefe", [(2027, "1 medio a")]) == frozenset({(2027, "1 medio a")})
    # fail-closed: profesor jefe sin cursos vigentes no ve nada
    assert ac.alcance_efectivo("profesor_jefe", []) == frozenset()


def test_curso_en_alcance_none_permite_todo_y_vacio_nada():
    assert ac.curso_en_alcance(None, 2027, "cualquiera") is True
    assert ac.curso_en_alcance(frozenset(), 2027, "1° Medio A") is False


def test_curso_en_alcance_por_anio_y_curso():
    alcance = frozenset({(2027, "1 medio a")})
    assert ac.curso_en_alcance(alcance, 2027, "1° medio a")
    assert ac.curso_en_alcance(alcance, "2027", " 1º MEDIO  A ")
    assert not ac.curso_en_alcance(alcance, 2026, "1° Medio A")
    assert not ac.curso_en_alcance(alcance, 2027, "1° Medio B")
    assert not ac.curso_en_alcance(alcance, None, "1° Medio A")
    assert not ac.curso_en_alcance(alcance, 2027, None)


def test_filtrar_cursos_permitidos():
    alcance = frozenset({(2027, "1 medio a"), (2027, "2 medio b")})
    cursos = ["1° Medio A", "1° Medio B", "2° Medio B"]
    assert ac.filtrar_cursos_permitidos(alcance, 2027, cursos) == ["1° Medio A", "2° Medio B"]
    assert ac.filtrar_cursos_permitidos(None, 2027, cursos) == cursos
    assert ac.filtrar_cursos_permitidos(frozenset(), 2027, cursos) == []


def test_exigir_curso_en_alcance():
    usuario = {"alcance_cursos": frozenset({(2027, "1 medio a")})}
    ac.exigir_curso_en_alcance(usuario, 2027, "1° Medio A")
    with pytest.raises(HTTPException) as e:
        ac.exigir_curso_en_alcance(usuario, 2027, "1° Medio B")
    assert e.value.status_code == 403
    ac.exigir_curso_en_alcance({"alcance_cursos": None}, 2027, "lo que sea")
    ac.exigir_curso_en_alcance({}, 2027, "lo que sea")  # sin clave = sin restricción (SLEP)


def test_condicion_alcance_sql():
    alcance = frozenset({(2027, "1 medio a")})
    assert ac.condicion_alcance_sql(None, 2027, ["x"]) == ("", [])
    assert ac.condicion_alcance_sql(frozenset(), 2027, ["1° Medio A"]) == ("1 = 0", [])
    sql, params = ac.condicion_alcance_sql(alcance, 2027, ["1° Medio A", "1° Medio B"])
    assert sql == "m.curso = ANY(%s)" and params == [["1° Medio A"]]
    sql, params = ac.condicion_alcance_sql(alcance, None, [(2027, "1° Medio A"), (2026, "1° Medio A")], alias="mat")
    assert sql == "(mat.anio_escolar, mat.curso) IN %s" and params == [((2027, "1° Medio A"),)]
    assert ac.condicion_alcance_sql(alcance, None, [(2026, "1° Medio A")]) == ("1 = 0", [])


@pytest.fixture(autouse=True)
def _limpiar_cache():
    ac.invalidar_cache()
    yield
    ac.invalidar_cache()


def _cargador_fijo(datos, llamadas):
    def _c(correo, id_est):
        llamadas.append((correo, id_est))
        return datos
    return _c


def test_cargar_alcance_cachea_30_segundos_e_invalida():
    llamadas = []
    datos = {"existe": True, "activo": True, "rol": "Docente_Jefe", "filas": [(2027, "1 medio a")]}
    reloj = [100.0]
    c = _cargador_fijo(datos, llamadas)
    e1 = ac.cargar_alcance("A@x.cl", 17, cargador=c, ahora=lambda: reloj[0])
    ac.cargar_alcance("a@x.cl", 17, cargador=c, ahora=lambda: reloj[0] + 10)
    assert len(llamadas) == 1
    assert e1["alcance"] == frozenset({(2027, "1 medio a")})
    ac.cargar_alcance("a@x.cl", 17, cargador=c, ahora=lambda: reloj[0] + 31)
    assert len(llamadas) == 2
    ac.invalidar_cache("a@x.cl", 17)
    ac.cargar_alcance("a@x.cl", 17, cargador=c, ahora=lambda: reloj[0] + 32)
    assert len(llamadas) == 3


def test_cargar_alcance_sin_fila_es_sin_restriccion_y_docente_sin_cursos_no_ve_nada():
    sin_fila = {"existe": False, "activo": True, "rol": None, "filas": []}
    e = ac.cargar_alcance("legado@x.cl", 5, rol_token="Matriculador", cargador=lambda *_: sin_fila)
    assert e["existe"] is False and e["activo"] is True and e["alcance"] is None
    docente = {"existe": True, "activo": True, "rol": "Docente_Jefe", "filas": []}
    e = ac.cargar_alcance("doc@x.cl", 5, cargador=lambda *_: docente)
    assert e["alcance"] == frozenset()
