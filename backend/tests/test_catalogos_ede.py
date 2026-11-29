from catalogos_ede import (normalizar_identidad_genero, normalizar_nacionalidad, normalizar_nivel_educacional,
                           normalizar_nombre_social, normalizar_pueblo, SIN_PUEBLO)


def test_nacionalidad():
    for v in ("Chileno/a", "CHILENA", "chileno /a", "chileno"):
        assert normalizar_nacionalidad(v) == "Chile"
    assert normalizar_nacionalidad("Venezolano/a") == "Venezuela"
    assert normalizar_nacionalidad("haitiano/a") == "Haití"
    assert normalizar_nacionalidad("40807") is None and normalizar_nacionalidad("") is None


def test_pueblo():
    assert normalizar_pueblo("No pertenece a ninguna etnia") == SIN_PUEBLO
    assert normalizar_pueblo("si mapuche") == "Mapuche" and normalizar_pueblo("Mapudungún") == "Mapuche"
    assert normalizar_pueblo("atacameño likanantai") == "Lickanantay (Atacameño)"
    assert normalizar_pueblo("NO APLICA") is None and normalizar_pueblo("") is None


def test_nivel_educacional():
    assert normalizar_nivel_educacional("Media completa") == "Media completa"
    assert normalizar_nivel_educacional("4 Medio") == "Media completa"
    assert normalizar_nivel_educacional("2do medio") == "Media incompleta"
    assert normalizar_nivel_educacional("8vo basico") == "Básica completa"
    assert normalizar_nivel_educacional("6 básico") == "Básica incompleta"
    assert normalizar_nivel_educacional("Superior imcompleta") == "Superior incompleta"
    assert normalizar_nivel_educacional("Técnico superior") == "Técnica superior completa"
    assert normalizar_nivel_educacional("universitario") == "Superior completa"
    assert normalizar_nivel_educacional("Sin información") is None and normalizar_nivel_educacional("3") is None


def test_identidad_y_nombre_social():
    assert normalizar_identidad_genero("Cisgénero") == "Cisgénero"
    assert normalizar_identidad_genero("Trans no binario") == "No binario"
    assert normalizar_identidad_genero("No aplica") is None and normalizar_identidad_genero("F") is None
    assert normalizar_nombre_social("NO APLICA") is None and normalizar_nombre_social("Sí") is None
    assert normalizar_nombre_social("ISIDORA", "ISIDORA BELEN") is None
    assert normalizar_nombre_social("camilo", "CAMILA ANDREA") == "Camilo"
