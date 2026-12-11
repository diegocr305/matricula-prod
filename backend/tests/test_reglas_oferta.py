"""Reglas puras de la oferta educativa: vacantes, semaforo, validacion, combinacion y avisos del wizard."""
import pytest
import reglas_oferta as r


def oferta(rec=True, cap=30, cupos=25, numero="REX 1"):
    return {"reconocimiento_oficial": rec, "capacidad_autorizada": cap, "cupos_ofrecidos": cupos,
            "rex_reconocimiento_numero": numero}


def test_vacantes_son_cupos_menos_matriculados():
    assert r.calcular_vacantes(25, 20, 30) == {"vacantes": 5, "holgura_capacidad": 10}


def test_vacantes_pueden_ser_negativas():
    assert r.calcular_vacantes(25, 28, 30)["vacantes"] == -3


def test_sin_cupos_registrados_no_hay_vacantes():
    assert r.calcular_vacantes(None, 10, None) == {"vacantes": None, "holgura_capacidad": None}


def test_semaforo_sin_fila_o_todo_nulo_es_sin_datos():
    assert r.semaforo_oferta(None) == "sin_datos"
    assert r.semaforo_oferta({"reconocimiento_oficial": None, "capacidad_autorizada": None, "cupos_ofrecidos": None}) == "sin_datos"


def test_semaforo_reconocimiento_falso_o_nulo_con_datos_es_rojo():
    assert r.semaforo_oferta(oferta(rec=False)) == "sin_reconocimiento"
    assert r.semaforo_oferta(oferta(rec=None)) == "sin_reconocimiento"
    assert r.COLOR_SEMAFORO["sin_reconocimiento"] == "rojo"


def test_semaforo_sobre_capacidad_en_capacidad_y_ok():
    assert r.semaforo_oferta(oferta(cap=30), 31) == "sobre_capacidad"
    assert r.semaforo_oferta(oferta(cap=30), 30) == "en_capacidad"
    assert r.semaforo_oferta(oferta(cap=30), 29) == "ok"
    assert r.COLOR_SEMAFORO["en_capacidad"] == "amarillo" and r.COLOR_SEMAFORO["ok"] == "verde"


def test_prioridad_sin_reconocimiento_gana_a_sobre_capacidad():
    assert r.semaforo_oferta(oferta(rec=False, cap=10), 50) == "sin_reconocimiento"


def test_reconocimiento_sin_capacidad_es_ok():
    assert r.semaforo_oferta(oferta(cap=None, cupos=None), 500) == "ok"


def test_matriculado_ignora_pre_matriculas():
    # Las pre-matriculas no cuentan como matriculadas: el SQL las excluye y las informa aparte.
    assert "NOT IN ('por renovar', 'pendiente firma')" in r.SQL_ES_MATRICULADO
    assert "'Activa', 'Pendiente Retiro'" in r.SQL_ES_MATRICULADO and "fecha_retiro IS NULL" in r.SQL_ES_MATRICULADO
    # 'Pendiente Firma' solo cuenta como matriculada si la firma digital ya llego (estado_firma 'Firmada').
    sin_listas = r.SQL_ES_MATRICULADO.replace("'por renovar', 'pendiente firma'", "")
    assert "m.estado = 'Pendiente Firma' AND lower(COALESCE(m.estado_firma, '')) = 'firmada'" in sin_listas
    assert sin_listas.count("'Pendiente Firma'") == 1
    assert "NOT (m.estado = 'Pendiente Firma' AND lower(COALESCE(m.estado_firma, '')) = 'firmada')" in r.SQL_ES_EN_PROCESO
    assert "IN ('por renovar', 'pendiente firma')" in r.SQL_ES_EN_PROCESO and "fecha_retiro IS NULL" in r.SQL_ES_EN_PROCESO
    assert r.ESTADOS_MATRICULADO == ("Activa", "Pendiente Retiro")


def test_en_proceso_no_cambia_el_semaforo():
    # El semaforo recibe solo matriculados; en_proceso nunca entra.
    assert r.semaforo_oferta(oferta(cap=30), 29) == "ok"


def base():
    return {"cod_tipo_ensenanza": 110, "cod_grado": 1, "letra": "a", "curso_etiqueta": "1 basico A",
            "reconocimiento_oficial": True, "rex_reconocimiento_numero": "REX 5", "capacidad_autorizada": 40,
            "cupos_ofrecidos": 35}


def test_validar_normaliza_letra_y_acepta_valida():
    v = r.validar_fila_oferta(base())
    assert v["letra"] == "A" and v["capacidad_autorizada"] == 40 and v["observaciones"] is None


@pytest.mark.parametrize("cambio", [
    {"capacidad_autorizada": -1}, {"capacidad_autorizada": None, "cupos_ofrecidos": -5}, {"curso_etiqueta": "  "},
    {"rex_reconocimiento_numero": " "}, {"reconocimiento_oficial": "si"}, {"capacidad_autorizada": "abc"},
])
def test_validar_rechaza_datos_invalidos(cambio):
    with pytest.raises(ValueError):
        r.validar_fila_oferta({**base(), **cambio})


def test_reconocimiento_no_exige_resolucion():
    v = r.validar_fila_oferta({**base(), "reconocimiento_oficial": False, "rex_reconocimiento_numero": None})
    assert v["reconocimiento_oficial"] is False


def test_combinar_une_cursos_y_oferta():
    cursos = [{"cod_tipo_ensenanza": 110, "cod_grado": 2, "letra": "A", "curso_etiqueta": "2 A", "matriculados": 10, "en_proceso": 3},
              {"cod_tipo_ensenanza": 110, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1 A", "matriculados": 31, "en_proceso": 0}]
    ofertas = [{"cod_tipo_ensenanza": 110, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1 A", "reconocimiento_oficial": True,
                "rex_reconocimiento_numero": "R", "capacidad_autorizada": 30, "cupos_ofrecidos": 30},
               {"cod_tipo_ensenanza": 110, "cod_grado": 3, "letra": "", "curso_etiqueta": "3 sin matriculas", "reconocimiento_oficial": True,
                "rex_reconocimiento_numero": "R", "capacidad_autorizada": 30, "cupos_ofrecidos": 30}]
    filas = r.combinar_cursos_y_oferta(cursos, ofertas)
    assert [f["cod_grado"] for f in filas] == [1, 2, 3]
    assert filas[0]["semaforo"] == "sobre_capacidad" and filas[0]["vacantes"] == -1
    assert filas[1]["semaforo"] == "sin_datos" and filas[1]["en_proceso"] == 3
    assert filas[2]["matriculados"] == 0 and filas[2]["vacantes"] == 30 and filas[2]["semaforo"] == "ok"


def test_avisos_sin_datos_no_hay_aviso():
    assert r.avisos_wizard(None, 40, 0) == []


def test_avisos_sin_reconocimiento_es_rojo():
    avisos = r.avisos_wizard(oferta(rec=False, cap=None), 0, 0)
    assert [a["codigo"] for a in avisos] == ["sin_reconocimiento"] and avisos[0]["nivel"] == "rojo"


def test_avisos_sobrecupo_se_mide_con_matriculados_y_por_confirmar_solo_avisa():
    por = r.avisos_wizard(oferta(cap=30), 25, 5)[0]
    assert por["codigo"] == "por_confirmar" and por["nivel"] == "amarillo"
    assert "Hay 5 pre-matriculas por confirmar en este curso; si todas confirman, quedara en sobrecupo." == por["texto"]
    assert r.avisos_wizard(oferta(cap=30), 28, 5)[0]["codigo"] == "por_confirmar"
    completo = r.avisos_wizard(oferta(cap=30), 30, 5)[0]
    assert completo["codigo"] == "en_capacidad" and completo["nivel"] == "amarillo"
    sobre = r.avisos_wizard(oferta(cap=30), 31, 0)[0]
    assert sobre["codigo"] == "sobre_capacidad" and "31 matriculados de 30" in sobre["texto"]
    assert r.avisos_wizard(oferta(cap=30), 10, 5) == []
    assert r.avisos_wizard(oferta(cap=30), 29, 0) == []


def test_resumen_por_colegio():
    filas = [
        {"id_establecimiento": 1, "rbd": "10", "nombre": "A", "matriculados": 5, "en_proceso": 1, "vacantes": 2, "semaforo": "ok"},
        {"id_establecimiento": 1, "rbd": "10", "nombre": "A", "matriculados": 3, "en_proceso": 0, "vacantes": None, "semaforo": "sin_datos"},
    ]
    res = r.resumen_por_colegio(filas)
    assert len(res) == 1 and res[0]["cursos"] == 2 and res[0]["matriculados"] == 8 and res[0]["vacantes"] == 2
    assert res[0]["conteos"]["ok"] == 1 and res[0]["conteos"]["sin_datos"] == 1
