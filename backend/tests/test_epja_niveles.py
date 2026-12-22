import reglas_reingreso as rr


def test_niveles_epja_se_reconocen():
    assert rr.es_curso_adultos("1er nivel (1° y 2° medio) A")
    assert rr.es_curso_adultos("2do nivel (3° medio) A")
    assert rr.es_curso_adultos("3° Medio A", 463)
    assert not rr.es_curso_adultos("1er nivel de transicion (pre-kinder) a")
    assert not rr.es_curso_adultos("3° Medio A", 310)
