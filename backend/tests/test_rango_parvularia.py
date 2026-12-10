from services.matricula_service import obtener_rango_curso as r


def test_heterogeneo_no_se_compara():
    assert r('Nivel Medio Heterogéneo 3') == 0
    assert r('Sala Cuna Heterogéneo 1') == 0


def test_transicion_especial():
    assert r('Nivel de Transición 1 B') == 40
    assert r('Nivel de Transición 2 A') == 50
    assert r('Nivel Medio Mayor A') < r('Nivel de Transición 1 A')


def test_basica_y_media_sin_cambio():
    assert r('8° Básico A') == 108
    assert r('1° Medio A') == 201

