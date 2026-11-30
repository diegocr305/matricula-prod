"""Validación de la ficha EDE: padre/madre obligatorios salvo casilla 'no se cuenta con datos'."""
from services.ficha_ede_service import validar

SIN_PADRES = {"sin_datos_padre": True, "sin_datos_madre": True}
PADRE = {"nombres": "Juan", "apellido_paterno": "Pérez", "telefono": "912345678"}


def test_casillas_marcadas_no_exigen_datos():
    assert validar(SIN_PADRES) == []


def test_sin_casilla_exige_nombre_y_contacto():
    e = validar({"sin_datos_madre": True, "sin_datos_padre": False})
    assert len(e) == 1 and "padre" in e[0]
    e = validar({"sin_datos_madre": True, "padre": {"nombres": "Juan", "apellido_paterno": "Pérez"}})
    assert len(e) == 1 and "contacto" in e[0]
    assert validar({"sin_datos_madre": True, "padre": PADRE}) == []


def test_correo_y_catalogos():
    e = validar({"sin_datos_madre": True, "padre": {**PADRE, "correo": "malo"}})
    assert any("correo" in x for x in e)
    assert validar({**SIN_PADRES, "pueblo_originario": "Mapuche", "identidad_genero": "Cisgénero",
                    "vive_con": "Madre", "nivel_educacional_apoderado": "Media completa"}) == []
    assert len(validar({**SIN_PADRES, "pueblo_originario": "Vikingo", "identidad_genero": "x",
                        "vive_con": "x", "nivel_educacional_apoderado": "x"})) == 4


def test_solo_se_valida_la_seccion_enviada():
    assert validar({"pueblo_originario": "Mapuche"}) == []
    assert len(validar({"padre": {}, "sin_datos_madre": True})) == 1


def test_vinculo_con_apoderado_no_exige_datos():
    assert validar({"padre_es": "titular", "sin_datos_madre": True, "sin_datos_padre": False}) == []
