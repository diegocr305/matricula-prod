import pytest
from fastapi import HTTPException

from services import identidad_persona as ip


@pytest.mark.parametrize("guardado,nuevo", [
    (("María José", "González", "Pérez"), ("MARIA JOSE", "GONZALEZ", "PEREZ")),   # tildes y mayúsculas
    (("María José", "González", "Pérez"), ("María", "González", "")),             # segundo nombre omitido
    (("Ana", "Rojas", "Soto"), ("Ana", "Soto", "Rojas")),                        # apellidos invertidos
    (("Apoderado", "Titular", ""), ("Pedro", "Muñoz", "Vera")),                  # guardado de relleno
    (("", "", ""), ("Pedro", "Muñoz", "Vera")),
    (("Pedro", "Muñoz", "Vera"), ("", "", "")),                                  # nada tipeado
])
def test_compatibles(guardado, nuevo):
    assert ip.nombres_compatibles(guardado, nuevo)


@pytest.mark.parametrize("guardado,nuevo", [
    (("Andrés", "Moya", "Silva"), ("Diego", "Amones", "")),       # caso real: otra persona
    (("Carla", "Fuentes", "Díaz"), ("Juan", "Pérez", "Soto")),
    (("Carla", "Fuentes", "Díaz"), ("Carla", "Pérez", "Soto")),   # solo coincide el nombre de pila
])
def test_incompatibles(guardado, nuevo):
    assert not ip.nombres_compatibles(guardado, nuevo)


def test_es_relleno():
    assert ip.es_relleno("Sin registrar") and ip.es_relleno(" apoderado ") and ip.es_relleno(None)
    assert not ip.es_relleno("Pedro")


class CursorFalso:
    def __init__(self, filas):
        self.filas = list(filas)

    def execute(self, sql, params=None):
        self.ultimo = (sql, params)

    def fetchone(self):
        return self.filas.pop(0) if self.filas else None


def test_verificar_identidad_409_con_nombre_registrado():
    cur = CursorFalso([("13851438-2", "Andres", "Moya", "Silva")])
    with pytest.raises(HTTPException) as e:
        ip.verificar_identidad(cur, 9, "Diego", "Amones", "", "del apoderado titular")
    assert e.value.status_code == 409
    assert "Andres Moya Silva" in e.value.detail and "13851438-2" in e.value.detail


def test_verificar_identidad_ok_misma_persona():
    cur = CursorFalso([("13851438-2", "Andrés", "Moya", "Silva")])
    ip.verificar_identidad(cur, 9, "ANDRES", "MOYA", "", "del apoderado titular")


def test_mismo_rut_normaliza_y_acepta_relleno():
    assert ip.mismo_rut(CursorFalso([("237234324",)]), 1, "23723432-4")
    assert ip.mismo_rut(CursorFalso([("PEND-2372-P",)]), 1, "11111111-1")
    assert not ip.mismo_rut(CursorFalso([("23723432-4",)]), 1, "11111111-1")


def test_sql_completar_identidad_no_pisa_nombre_real():
    sql = ip.sql_completar_identidad()
    assert sql.count("%s") == 3
    assert "ELSE nombres END" in sql and "ELSE apellido_paterno END" in sql
