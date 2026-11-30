from datetime import date, datetime

from reglas_ausencia import dias_habiles, evaluar, sumar_habiles

INICIO = date(2026, 3, 2)  # lunes


def g(tipo, d, contacto=False, doc=False):
    return {"tipo": tipo, "fecha_hora": datetime.combine(d, datetime.min.time()), "contacto_logrado": contacto,
            "tiene_documento": doc}


def test_dias_habiles_excluyen_fines_de_semana_y_feriados():
    assert dias_habiles(date(2026, 3, 2), date(2026, 3, 6)) == 5
    assert dias_habiles(date(2026, 3, 2), date(2026, 3, 8)) == 5
    assert dias_habiles(date(2026, 4, 30), date(2026, 5, 4)) == 2  # 1 de mayo feriado
    assert sumar_habiles(date(2026, 3, 2), 5) == date(2026, 3, 6)


def test_etapas_en_orden():
    assert evaluar(INICIO, [], date(2026, 3, 20))["etapa"] == "observacion"
    assert evaluar(INICIO, [], date(2026, 4, 2))["etapa"] == "llamada"
    e = evaluar(INICIO, [g("llamada", date(2026, 4, 2))], date(2026, 4, 3))
    assert e["etapa"] == "correo_carta" and e["plazo"]
    gs = [g("llamada", date(2026, 4, 2)), g("correo_carta", date(2026, 4, 6))]
    assert evaluar(INICIO, gs, date(2026, 4, 8))["etapa"] == "esperando_respuesta"
    assert evaluar(INICIO, gs, date(2026, 4, 30))["etapa"] == "visita"
    gs.append(g("visita", date(2026, 4, 30)))
    assert evaluar(INICIO, gs, date(2026, 4, 30))["etapa"] == "informe"
    gs.append(g("informe_direccion", date(2026, 5, 4), doc=True))
    assert evaluar(INICIO, gs, date(2026, 4, 20))["puede_dar_baja"] is False


def test_baja_solo_con_40_dias_e_informe():
    gs = [g("llamada", date(2026, 4, 2)), g("correo_carta", date(2026, 4, 6)), g("visita", date(2026, 4, 22)),
          g("informe_direccion", date(2026, 4, 24), doc=True)]
    assert evaluar(INICIO, gs, date(2026, 4, 24))["etapa"] == "espera_40"
    e = evaluar(INICIO, gs, date(2026, 5, 4))
    assert e["puede_dar_baja"] and e["etapa"] == "baja_procedente"
    sin_doc = gs[:-1] + [g("informe_direccion", date(2026, 4, 24), doc=False)]
    assert not evaluar(INICIO, sin_doc, date(2026, 5, 4))["puede_dar_baja"]


def test_si_se_ubica_al_apoderado_no_procede_baja():
    gs = [g("llamada", date(2026, 4, 2)), g("correo_carta", date(2026, 4, 6), contacto=True)]
    e = evaluar(INICIO, gs, date(2026, 6, 1))
    assert e["etapa"] == "ubicado" and not e["puede_dar_baja"]
