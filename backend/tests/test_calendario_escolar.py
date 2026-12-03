"""Reglas puras del calendario escolar (día lectivo, régimen, JEC, EPJA, modificaciones con REX) con los datos de la REX 2427."""
from datetime import date

import pytest

import calendario_2027_datos as datos
import calendario_escolar as cal

PERIODOS = [
    {"hito": h, "fecha_inicio": i, "fecha_fin": f, "regimen": r, "con_jec": j}
    for (h, i, f, r, j, _d) in datos.PERIODOS
]
ESPECIALES = [
    {"fecha": f, "tipo": t, "regimen": r, "con_jec": j, "cod_grado_desde": gd, "cod_grado_hasta": gh}
    for (f, t, r, j, gd, gh, _d) in datos.DIAS_ESPECIALES
]


def lectivo(fecha, regimen="semestral", con_jec=True, modificaciones=(), cod_grado=None, **kw):
    return cal.es_dia_lectivo(fecha, regimen, con_jec, PERIODOS, ESPECIALES, modificaciones, cod_grado, **kw)


def motivo(fecha, regimen="semestral", con_jec=True, modificaciones=(), **kw):
    return cal.motivo_no_lectivo(fecha, regimen, con_jec, PERIODOS, ESPECIALES, modificaciones, None, **kw)


def dias(mes, regimen="semestral", con_jec=True, **kw):
    return cal.dias_trabajados_mes(2027, mes, regimen, con_jec, PERIODOS, ESPECIALES, [], None, **kw)


# ------------------------------------------------------------------ fines de semana, inicio y fin de clases
def test_fin_de_semana_no_es_lectivo():
    assert motivo(date(2027, 3, 6)) == "fin_de_semana"   # sábado
    assert motivo(date(2027, 3, 7)) == "fin_de_semana"   # domingo


def test_planificacion_1_y_2_de_marzo_y_ingreso_el_3():
    assert motivo(date(2027, 3, 1)) in ("planificacion", "fuera_de_periodo")
    assert motivo(date(2027, 3, 2)) in ("planificacion", "fuera_de_periodo")
    assert lectivo(date(2027, 3, 3))
    assert motivo(date(2027, 2, 26)) == "fuera_de_periodo"


def test_fin_de_clases_con_y_sin_jec():
    assert lectivo(date(2027, 12, 3), con_jec=True)
    assert motivo(date(2027, 12, 6), con_jec=True) == "fuera_de_periodo"
    assert lectivo(date(2027, 12, 17), con_jec=False)
    assert lectivo(date(2027, 12, 10), con_jec=False)
    assert motivo(date(2027, 12, 20), con_jec=False) == "fuera_de_periodo"
    assert motivo(date(2027, 12, 10), con_jec=True) == "fuera_de_periodo"


def test_fin_de_clases_epja_19_de_noviembre():
    assert lectivo(date(2027, 11, 19), con_jec=False, epja=True)
    assert motivo(date(2027, 11, 22), con_jec=False, epja=True) == "fuera_de_periodo"
    assert lectivo(date(2027, 11, 22), con_jec=False, epja=False)


# ------------------------------------------------------------------ feriados
@pytest.mark.parametrize("dia", [
    date(2027, 3, 26), date(2027, 5, 21), date(2027, 6, 21), date(2027, 6, 28),
    date(2027, 9, 17), date(2027, 10, 11), date(2027, 11, 1), date(2027, 12, 8),
])
def test_feriados_con_incidencia_no_son_lectivos(dia):
    # sin JEC el año llega hasta el 17 de diciembre: el 8 de diciembre se ve como feriado
    assert motivo(dia, con_jec=False) == "feriado"
    assert motivo(dia, regimen="trimestral", con_jec=False) == "feriado"


def test_16_de_julio_con_vacaciones_y_con_receso_trimestral():
    assert not lectivo(date(2027, 7, 16), "semestral")
    assert not lectivo(date(2027, 7, 16), "trimestral", receso_trimestral=False)  # vacaciones de invierno
    assert motivo(date(2027, 7, 16), "trimestral", receso_trimestral=True) == "feriado"
    # El día anterior sí hay clases solo si el colegio optó por recesos trimestrales
    assert lectivo(date(2027, 7, 15), "trimestral", receso_trimestral=True)
    assert motivo(date(2027, 7, 15), "trimestral", receso_trimestral=False) == "vacaciones"


# ------------------------------------------------------------------ semestral vs trimestral
def test_vacaciones_de_invierno_semestral():
    assert lectivo(date(2027, 7, 2))
    assert motivo(date(2027, 7, 5)) == "vacaciones"
    assert motivo(date(2027, 7, 19)) == "planificacion"
    assert motivo(date(2027, 7, 20)) == "planificacion"
    assert lectivo(date(2027, 7, 21))


def test_recesos_trimestrales_solo_con_receso_trimestral():
    for f in (date(2027, 6, 7), date(2027, 6, 11), date(2027, 6, 14), date(2027, 9, 13), date(2027, 9, 20)):
        assert motivo(f, "trimestral", receso_trimestral=True) == "receso"
        assert lectivo(f, "trimestral", receso_trimestral=False), f
        assert lectivo(f, "semestral"), f
    assert lectivo(date(2027, 6, 15), "trimestral", receso_trimestral=True)
    assert lectivo(date(2027, 9, 21), "trimestral", receso_trimestral=True)


def test_semestral_no_tiene_los_dias_sin_clases_de_julio_en_trimestral_con_vacaciones():
    # 19 y 20 de julio son "sin clases" del régimen semestral; el trimestral con vacaciones vuelve el 19
    assert lectivo(date(2027, 7, 19), "trimestral", receso_trimestral=False)


# ------------------------------------------------------------------ cambio de actividad con asistencia
def test_cambio_de_actividad_con_asistencia_es_lectivo():
    for f in (date(2027, 4, 15), date(2027, 7, 27), date(2027, 8, 11)):
        assert lectivo(f)
    # Si además coincidiera con un feriado, el cambio de actividad con asistencia manda (hay asistencia)
    con_feriado = ESPECIALES + [{"fecha": date(2027, 4, 15), "tipo": "feriado", "regimen": None, "con_jec": None}]
    assert cal.es_dia_lectivo(date(2027, 4, 15), "semestral", True, PERIODOS, con_feriado, [], None)

def test_cambio_de_actividad_respeta_el_rango_de_grados():
    especiales = [{"fecha": date(2027, 4, 16), "tipo": "sin_clases", "regimen": None, "con_jec": None,
                   "cod_grado_desde": 7, "cod_grado_hasta": 8}]
    f = date(2027, 4, 16)
    assert not cal.es_dia_lectivo(f, "semestral", True, PERIODOS, especiales, [], 7)
    assert cal.es_dia_lectivo(f, "semestral", True, PERIODOS, especiales, [], 3)


# ------------------------------------------------------------------ modificaciones del colegio con REX
def test_modificacion_con_rex_pisa_el_calendario_regional():
    sin_clases = [{"fecha": date(2027, 4, 20), "trabajado": False, "rex_numero": "123"}]
    trabajado = [{"fecha": date(2027, 3, 26), "trabajado": True, "rex_numero": "55"}]  # Viernes Santo trabajado
    assert motivo(date(2027, 4, 20), modificaciones=sin_clases) == "modificacion"
    assert lectivo(date(2027, 4, 20))
    assert lectivo(date(2027, 3, 26), modificaciones=trabajado)
    assert not lectivo(date(2027, 3, 26))


def test_modificacion_sin_rex_se_ignora():
    sin_rex = [{"fecha": date(2027, 4, 20), "trabajado": False, "rex_numero": "  "}]
    assert lectivo(date(2027, 4, 20), modificaciones=sin_rex)


def test_modificacion_acotada_a_tipo_grado_y_letra():
    mod = [{"fecha": date(2027, 4, 20), "trabajado": False, "rex_numero": "9",
            "cod_tipo_ensenanza": 310, "cod_grado": 2, "letra": "b"}]
    f = date(2027, 4, 20)
    assert not lectivo(f, modificaciones=mod, cod_tipo_ensenanza=310, cod_grado=2, letra="B")
    assert lectivo(f, modificaciones=mod, cod_tipo_ensenanza=310, cod_grado=2, letra="A")
    assert lectivo(f, modificaciones=mod, cod_tipo_ensenanza=110, cod_grado=2, letra="B")
    assert lectivo(f, modificaciones=mod)  # sin curso indicado no alcanza


def test_modificacion_mas_especifica_gana():
    f = date(2027, 4, 20)
    mods = [
        {"fecha": f, "trabajado": False, "rex_numero": "1"},                                  # todo el colegio
        {"fecha": f, "trabajado": True, "rex_numero": "2", "cod_tipo_ensenanza": 310},       # solo ese tipo
    ]
    assert lectivo(f, modificaciones=mods, cod_tipo_ensenanza=310)
    assert not lectivo(f, modificaciones=mods, cod_tipo_ensenanza=110)


def test_regimen_desconocido_falla():
    with pytest.raises(ValueError):
        cal.es_dia_lectivo(date(2027, 3, 3), "bimestral", True)


def test_sin_datos_solo_rigen_los_fines_de_semana():
    assert cal.es_dia_lectivo(date(2027, 4, 14), "semestral", True)
    assert not cal.es_dia_lectivo(date(2027, 4, 17), "semestral", True)


# ------------------------------------------------------------------ días trabajados
def test_dias_trabajados_por_mes_semestral_con_jec():
    assert dias(1) == 0 and dias(2) == 0
    assert dias(3) == 20     # 23 hábiles - 1 y 2 de marzo - viernes santo
    assert dias(6) == 20     # 22 hábiles - 21 y 28 de junio
    assert dias(7) == 10     # 1-2 jul + 21-30 jul (vacaciones 5-16 y sin clases 19-20)
    assert dias(11) == 21    # 22 hábiles - 1 nov
    assert dias(12) == 3     # 1, 2 y 3 de diciembre (fin con JEC)


def test_dias_trabajados_sin_jec_y_epja():
    assert dias(12, con_jec=False) == 12
    assert dias(11, con_jec=False, epja=True) == 14
    assert dias(12, con_jec=False, epja=True) == 0


def test_dias_trabajados_trimestral_segun_receso():
    assert dias(6, "trimestral", receso_trimestral=True) == 14
    assert dias(7, "trimestral", receso_trimestral=True) == 21
    assert dias(7, "trimestral", receso_trimestral=False) == 12   # vacaciones 5-16 jul; 1-2 jul y 19-30 jul con clases
    assert dias(9, "trimestral", receso_trimestral=True) == 16


def test_total_anual_de_dias_trabajados():
    """Control de cordura contra el calendario impreso: con JEC 179 días (hasta el 3 dic), sin JEC 9 más (hasta el 17 dic)."""
    def total(**kw):
        return sum(dias(m, **kw) for m in range(1, 13))
    assert total(con_jec=True) == 179
    assert total(con_jec=False) == 188
    assert total(con_jec=False, epja=True) < total(con_jec=True)