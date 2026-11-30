"""Transformaciones puras RGM -> CEDS (sin BD)."""
import pytest

from ede_export import transformaciones as T
from ede_export.referencias import lista_oficial


def test_separar_nombres():
    assert T.separar_nombres("Juan Carlos") == ("Juan", "Carlos")
    assert T.separar_nombres("  Ana  ") == ("Ana", None)
    assert T.separar_nombres("María José Luisa") == ("María", "José Luisa")
    assert T.separar_nombres(None) == (None, None)


def test_sexo():
    assert T.sexo_a_ref("M") == 1 and T.sexo_a_ref("Masculino") == 1
    assert T.sexo_a_ref("F") == 2 and T.sexo_a_ref("femenino") == 2
    assert T.sexo_a_ref("") is None and T.sexo_a_ref(None) is None and T.sexo_a_ref("X") is None


@pytest.mark.parametrize("texto", ["VALPARAÍSO", "valparaiso", "Valparaíso"])
def test_comuna_variantes(texto):
    cid, sid, nombre = T.comuna_a_ref(texto)
    assert cid and sid and nombre == "Valparaíso"


def test_comuna_vina_y_region():
    cid, sid, nombre = T.comuna_a_ref("Viña del Mar")
    assert cid and nombre == "Viña del Mar"
    # Valparaíso es región 05 (RefState code '05' = id 67)
    assert sid == T.comuna_a_ref("Valparaíso")[1]


def test_comuna_basura_no_se_adivina():
    for t in ("BELLOTO SUR", "ValparaísoVALPARAISO", "", None):
        assert T.comuna_a_ref(t) == (None, None, None)


def test_pais():
    assert T.pais_a_ref("Chileno/a") == T.id_pais_chile()
    assert T.pais_a_ref("Venezolano/a") != T.id_pais_chile()
    assert T.pais_a_ref("Venezolano/a") is not None
    assert T.pais_a_ref("40807", "Haitiano/a") is not None  # cae al siguiente texto reconocible
    assert T.pais_a_ref("xyz", None) is None


def test_etnia():
    assert T.pueblo_a_etnia_id("Mapuche") == 583
    assert T.pueblo_a_etnia_id("Aymara") == 586
    assert T.pueblo_a_etnia_id("Lickanantay (Atacameño)") == 582
    assert T.pueblo_a_etnia_id("Chango") is None
    assert T.pueblo_a_etnia_id("No pertenece") is None
    assert T.pueblo_a_etnia_id(None) is None


def test_nivel_educacional():
    assert T.nivel_educacional_a_grado("Media completa") == (19, None)
    assert T.nivel_educacional_a_grado("básica incompleta") == (16, None)
    assert T.nivel_educacional_a_grado("Postgrado") == (15, "Postgrado")
    assert T.nivel_educacional_a_grado("Sin estudios") is None
    assert T.nivel_educacional_a_grado(None) is None


def test_estados():
    assert T.estado_matricula_ede("Provisoria", True) == 29
    assert T.estado_matricula_ede(None, False) == 27
    assert T.estado_matricula_ede("Definitiva", True) == 28
    import datetime
    assert T.es_retirada("Retirada", None) and T.es_retirada("Activa", datetime.date(2026, 5, 1))
    assert not T.es_retirada("Activa", None)


def test_nombres_oficiales_de_curso():
    assert T.grado_oficial(310, 1) == "310.01:1º medio"
    assert T.grado_oficial(110, 8) == "110.08:8º Básico"
    assert T.codigo_ense_oficial(310) == "310:Enseñanza Media H-C niños y jóvenes"
    assert T.modalidad_oficial(110) == "Regular" and T.modalidad_oficial(363) == "Adulto"
    assert T.modalidad_oficial(212) == "Especial"
    assert T.nivel_oficial(810) == "07:Enseñanza Media Técnico Profesional y Artística (Jóvenes)"
    assert T.codigo_ense_oficial(363) is not None


def test_codigo_fuera_de_lista_oficial():
    assert T.codigo_ense_oficial(218) is None
    assert T.ruta_oficial_curso(218, 1, "A") is None
    assert T.ruta_oficial_curso(310, 9, "A") is None   # grado inexistente
    assert T.ruta_oficial_curso(310, 1, "1") is None   # letra inválida


@pytest.mark.parametrize("cod,grado", [(110, 1), (110, 8), (310, 1), (310, 4), (410, 2), (510, 3), (610, 4), (810, 1)])
def test_ruta_existe_en_listas_oficiales(cod, grado):
    r = T.ruta_oficial_curso(cod, grado, "B")
    assert r["modalidad"] in lista_oficial("modalidadesList")
    assert r["nivel"] in lista_oficial("nivelList")
    assert r["codigo"] in lista_oficial("codigoEnseList")
    assert r["grado"] in lista_oficial("gradoList")
    assert r["letra"] == "B"
