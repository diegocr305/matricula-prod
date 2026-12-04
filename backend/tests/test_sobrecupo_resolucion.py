import reglas_sobrecupo as r


def test_excedente_sin_ruta_pendiente():
    assert r.resolucion_pendiente(True, None)
    assert r.resolucion_pendiente(True, "")


def test_excedente_con_ruta_no_pendiente():
    assert not r.resolucion_pendiente(True, "resoluciones/12.pdf")


def test_no_excedente_nunca_pendiente():
    assert not r.resolucion_pendiente(False, None)
    assert not r.resolucion_pendiente(None, "")


def test_solo_espacios_es_pendiente():
    assert r.resolucion_pendiente(True, "   ")
