"""Reglas puras de la suspension de clases en tramite: dia lectivo, alcance, plazos y transiciones. Sin BD."""
from datetime import date

import pytest
from fastapi import HTTPException

import calendario_2027_datos as datos
import calendario_escolar as cal
from services import calendario_service, suspension_service

PERIODOS = [
    {"hito": h, "fecha_inicio": i, "fecha_fin": f, "regimen": r, "con_jec": j}
    for (h, i, f, r, j, _d) in datos.PERIODOS
]
ESPECIALES = [
    {"fecha": f, "tipo": t, "regimen": r, "con_jec": j, "cod_grado_desde": gd, "cod_grado_hasta": gh}
    for (f, t, r, j, gd, gh, _d) in datos.DIAS_ESPECIALES
]
MARTES = date(2027, 4, 20)  # dia lectivo normal


def susp(estado="en_tramite", fecha=MARTES, grado=None, letra=None, tipo=None, rex=None):
    return {
        "id": 1, "fecha": fecha, "cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra,
        "motivo": "Corte de agua", "oficio_numero": "OF-12", "oficio_fecha": date(2027, 4, 21), "estado": estado,
        "rex_numero": rex, "rex_fecha": None, "motivo_rechazo": None, "resuelta_en": None, "recuperaciones": [],
    }


def modificaciones_de(suspensiones, reales=()):
    """Lo que arma cargar_contexto: suspensiones vigentes primero, luego las modificaciones con REX."""
    mods = [calendario_service._suspension_como_modificacion(s) for s in suspensiones if s["estado"] != "rechazada"]
    return mods + list(reales)


def motivo(mods, fecha=MARTES, grado=None, letra=None, tipo=None):
    return cal.motivo_no_lectivo(
        fecha, "semestral", True, PERIODOS, ESPECIALES, mods, grado, cod_tipo_ensenanza=tipo, letra=letra,
    )


def test_sin_suspension_el_dia_es_lectivo():
    assert motivo([]) is None


def test_en_tramite_hace_el_dia_no_lectivo_con_su_motivo():
    assert motivo(modificaciones_de([susp("en_tramite")])) == "suspension_en_tramite"


def test_autorizada_hace_el_dia_no_lectivo_con_su_motivo():
    m = modificaciones_de([susp("autorizada", rex="REX 99")])
    assert motivo(m) == "suspension_autorizada"


def test_rechazada_devuelve_el_dia_a_lectivo():
    assert motivo(modificaciones_de([susp("rechazada")])) is None


def test_modificacion_con_rex_trabajado_gana_a_la_suspension_del_mismo_dia():
    real = {"fecha": MARTES, "cod_tipo_ensenanza": None, "cod_grado": None, "letra": None,
            "trabajado": True, "rex_numero": "55"}
    assert motivo(modificaciones_de([susp("en_tramite")], [real])) is None


def test_modificacion_con_rex_no_trabajado_sigue_siendo_modificacion():
    real = {"fecha": MARTES, "cod_tipo_ensenanza": None, "cod_grado": None, "letra": None,
            "trabajado": False, "rex_numero": "55"}
    assert motivo(modificaciones_de([susp("en_tramite")], [real])) == "modificacion"


def test_modificacion_sin_motivo_codigo_se_comporta_como_siempre():
    real = {"fecha": MARTES, "trabajado": False, "rex_numero": "55"}
    assert motivo([real]) == "modificacion"


def test_alcance_por_grado_y_letra():
    mods = modificaciones_de([susp("en_tramite", grado=3, letra="A")])
    assert motivo(mods, grado=3, letra="A") == "suspension_en_tramite"
    assert motivo(mods, grado=3, letra="B") is None
    assert motivo(mods, grado=4, letra="A") is None
    assert motivo(mods) is None  # sin curso: no alcanza (el alcance exige coincidir)


def test_alcance_de_todo_el_colegio_alcanza_a_cualquier_curso():
    mods = modificaciones_de([susp("en_tramite")])
    assert motivo(mods, grado=7, letra="C", tipo=110) == "suspension_en_tramite"


def test_el_mas_especifico_gana_entre_suspensiones():
    mods = modificaciones_de([susp("en_tramite"), susp("autorizada", grado=3, rex="9")])
    assert motivo(mods, grado=3) == "suspension_autorizada"
    assert motivo(mods, grado=5) == "suspension_en_tramite"


def test_fin_de_semana_sigue_siendo_fin_de_semana():
    sabado = date(2027, 4, 24)
    mods = modificaciones_de([susp("en_tramite", fecha=sabado)])
    # la modificacion decide primero (regla 1): el sabado suspendido queda como suspension, no cambia lo lectivo
    assert motivo(mods, fecha=sabado) == "suspension_en_tramite"
    assert motivo([], fecha=sabado) == "fin_de_semana"


def test_etiquetas_nuevas():
    assert "en tramite" in cal.ETIQUETAS_TIPO["suspension_en_tramite"]
    assert "autorizada" in cal.ETIQUETAS_TIPO["suspension_autorizada"]


# ------------------------------------------------------------------ plazos
def test_dias_habiles_entre():
    assert cal.dias_habiles_entre(date(2027, 4, 19), date(2027, 4, 19)) == 0
    assert cal.dias_habiles_entre(date(2027, 4, 19), date(2027, 4, 23)) == 4   # lun -> vie
    assert cal.dias_habiles_entre(date(2027, 4, 23), date(2027, 4, 26)) == 1   # vie -> lun (fin de semana no cuenta)
    assert cal.dias_habiles_entre(date(2027, 4, 26), date(2027, 4, 19)) == 0


def test_atrasada_a_los_15_dias_corridos_desde_el_oficio():
    oficio = date(2027, 4, 21)
    quince = cal.clasificar_suspension("en_tramite", oficio, date(2027, 5, 6), MARTES)
    dieciseis = cal.clasificar_suspension("en_tramite", oficio, date(2027, 5, 7), MARTES)
    assert quince["dias_transcurridos"] == 15 and quince["atrasada"] is False
    assert dieciseis["dias_transcurridos"] == 16 and dieciseis["atrasada"] is True


def test_solo_en_tramite_puede_estar_atrasada():
    for estado in ("autorizada", "rechazada"):
        assert cal.clasificar_suspension(estado, date(2027, 1, 4), date(2027, 6, 1), date(2027, 1, 4))["atrasada"] is False


def test_fuera_de_plazo_de_solicitud_a_los_5_dias_habiles():
    dia = date(2027, 4, 19)  # lunes
    dentro = cal.clasificar_suspension("en_tramite", date(2027, 4, 26), date(2027, 4, 26), dia)   # 5 habiles
    fuera = cal.clasificar_suspension("en_tramite", date(2027, 4, 27), date(2027, 4, 27), dia)    # 6 habiles
    assert dentro["fuera_de_plazo_solicitud"] is False
    assert fuera["fuera_de_plazo_solicitud"] is True


def test_constantes_de_plazo():
    assert cal.PLAZO_SOLICITUD_DIAS_HABILES == 5 and cal.PLAZO_REX_DIAS == 15


# ------------------------------------------------------------------ transiciones
@pytest.mark.parametrize("actual,destino", [
    ("autorizada", "autorizada"), ("autorizada", "rechazada"),
    ("rechazada", "autorizada"), ("rechazada", "rechazada"), ("en_tramite", "en_tramite"),
])
def test_transiciones_invalidas_dan_409(actual, destino):
    with pytest.raises(HTTPException) as e:
        suspension_service.validar_transicion(actual, destino)
    assert e.value.status_code == 409


@pytest.mark.parametrize("destino", ["autorizada", "rechazada"])
def test_desde_en_tramite_se_puede_resolver(destino):
    suspension_service.validar_transicion("en_tramite", destino)


# ------------------------------------------------------------------ seguimiento
def test_seguimiento_agrupa_por_colegio_y_marca_atrasadas():
    hoy = date(2027, 5, 20)
    a = {**susp("en_tramite"), "id": 1, "id_establecimiento": 17, "rbd": "1520", "nombre": "Liceo A"}
    b = {**susp("rechazada", fecha=date(2027, 4, 21)), "id": 2, "id_establecimiento": 17, "rbd": "1520", "nombre": "Liceo A"}
    c = {**susp("autorizada", fecha=date(2027, 4, 22), rex="7"), "id": 3, "id_establecimiento": 5, "rbd": "1500", "nombre": "Escuela B",
         "recuperaciones": [{"id": 1, "fecha_recuperacion": date(2027, 5, 1), "observacion": None, "realizada": True}]}
    colegios = suspension_service.armar_seguimiento([a, b, c], hoy)
    assert [x["id_establecimiento"] for x in colegios] == [5, 17]  # orden por nombre
    liceo = colegios[1]
    assert len(liceo["sin_rex"]) == 1 and liceo["sin_rex"][0]["atrasada"] is True
    assert liceo["sin_rex"][0]["dias_transcurridos"] == 29
    assert len(liceo["rechazadas"]) == 1
    assert liceo["conteos"]["atrasadas"] == 1 and liceo["conteos"]["rechazada"] == 1
    # en tramite sin recuperaciones: pendiente "sin recuperacion registrada"; la rechazada no cuenta
    assert [p["sin_recuperacion_registrada"] for p in liceo["recuperaciones_pendientes"]] == [True]
    assert liceo["conteos"]["sin_recuperacion"] == 1
    # la autorizada con una recuperacion realizada no esta pendiente
    assert colegios[0]["recuperaciones_pendientes"] == []


def test_recuperacion_registrada_pero_no_realizada_sigue_pendiente():
    s = {**susp("autorizada", rex="7"), "id_establecimiento": 5, "rbd": "1500", "nombre": "B",
         "recuperaciones": [{"id": 1, "fecha_recuperacion": date(2027, 5, 1), "observacion": None, "realizada": False}]}
    [colegio] = suspension_service.armar_seguimiento([s], date(2027, 5, 10))
    [p] = colegio["recuperaciones_pendientes"]
    assert p["recuperaciones_registradas"] == 1 and p["sin_recuperacion_registrada"] is False
    assert colegio["conteos"]["sin_recuperacion"] == 0


def test_alcance_en_texto():
    assert suspension_service.etiqueta_alcance(susp()) == "Todo el colegio"
    assert "grado 3" in suspension_service.etiqueta_alcance(susp(grado=3, letra="A"))


def test_excel_del_seguimiento_se_genera():
    s = {**susp("en_tramite"), "id_establecimiento": 17, "rbd": "1520", "nombre": "Liceo A"}
    colegios = suspension_service.armar_seguimiento([s], date(2027, 5, 30))
    buffer, cantidad = suspension_service.generar_excel_seguimiento(
        {"anio": 2027, "colegios": colegios}, {"usuario": "x@slepvalparaiso.cl", "emitido": "hoy"},
    )
    assert cantidad == 2  # una fila en "Sin REX" y otra en "Recuperacion pendiente"
    assert buffer.read(2) == b"PK"
