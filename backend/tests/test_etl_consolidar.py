# -*- coding: utf-8 -*-
"""Reglas de consolidación del ETL: clasificación, plan de acciones y calidad. Datos ficticios."""
import datetime as dt

from etl.consolidar import clasificar, construir_plan, detectar_ipe_run, medir_calidad

F = dt.date(2012, 5, 1)


def sige(curso="5° Básico A", retirado=False, **kw):
    r = {"origen": "sige", "nombres": "Ana", "apellido_paterno": "Prueba", "apellido_materno": "Uno", "sexo": "Femenino",
         "fecha_nacimiento": F, "direccion": "Calle 1", "comuna": "Valparaíso", "curso": curso, "cod_ensenanza": 110,
         "fecha_ingreso_curso": dt.date(2026, 3, 1), "retirado": retirado,
         "fecha_retiro": dt.date(2026, 6, 1) if retirado else None, "dv_valido": True}
    r.update(kw)
    return r


def planilla(curso="5° Básico A", retirado=False, **kw):
    r = {"origen": "planilla", "nombres": "Ana", "apellido_paterno": "Prueba", "apellido_materno": "Uno", "sexo": "Femenino",
         "fecha_nacimiento": F, "domicilio": "Pasaje 2 10 Valparaíso", "calle": "Pasaje 2", "numero": "10", "sector": "",
         "comuna": "Valparaíso", "curso": curso, "tipo_ensenanza_cod": 110, "fecha_matricula": dt.date(2026, 3, 4),
         "retirado": retirado, "fecha_retiro": dt.date(2026, 6, 1) if retirado else None, "motivo_retiro": "cambio de ciudad" if retirado else "",
         "apt_nombre": "Mamá Prueba", "apt_rut": "12000001", "apt_telefono": "911111111", "apt_correo": "m@x.cl", "dv_valido": True}
    r.update(kw)
    return r


def rgm(curso="5° Básico A", estado="Activa", **kw):
    r = {"origen": "rgm", "nombres": "Ana", "apellido_paterno": "Prueba", "apellido_materno": "Uno", "sexo": "Femenino",
         "fecha_nacimiento": F, "domicilio": "Calle 1 Valparaíso", "calle": "Calle 1", "numero": "5", "sector": "", "comuna": "Valparaíso",
         "curso": curso, "estado": estado, "cod_ensenanza": 110, "fecha_matricula": dt.date(2026, 3, 4),
         "fecha_ingreso_curso": dt.date(2026, 3, 4), "fecha_retiro": None, "motivo_retiro": "",
         "apt_rut": "12000001", "apt_nombre": "Mamá Prueba", "apt_telefono": "911111111", "apt_correo": "m@x.cl"}
    r.update(kw)
    return r


def acciones(plan, tipo):
    return [a for a in plan if a["accion"] == tipo]


def test_altas_segun_fuente():
    S = {"1": sige(), "2": sige(), "9": sige()}
    P = {"1": planilla(), "3": planilla()}
    R = {"9": rgm()}
    cat = clasificar(S, P, R)
    assert cat["ALTA_CONFIRMADA"] == ["1"] and cat["ALTA_SOLO_SIGE"] == ["2"] and cat["ALTA_SOLO_PLANILLA"] == ["3"]


def test_retiro_solo_se_aplica_si_coinciden_ambas_fuentes():
    S = {"1": sige(retirado=True), "2": sige(retirado=True), "3": sige()}
    P = {"1": planilla(retirado=True), "2": planilla(), "3": planilla(retirado=True)}
    R = {k: rgm() for k in "123"}
    cat = clasificar(S, P, R)
    assert cat["RETIRO_CONFIRMADO"] == ["1"]
    assert cat["RETIRO_SOLO_SIGE"] == ["2"]
    assert cat["RETIRO_SOLO_PLANILLA"] == ["3"]
    plan = construir_plan(S, P, R, cat, {})
    assert [a["clave"] for a in acciones(plan, "APLICAR_RETIRO")] == ["1"]
    assert sorted(a["clave"] for a in acciones(plan, "PENDIENTE_RETIRO")) == ["2", "3"]


def test_nadie_se_retira_por_ausencia():
    S, P, R = {"1": sige()}, {"1": planilla()}, {"1": rgm(), "2": rgm()}
    cat = clasificar(S, P, R)
    assert cat["SOLO_EN_RGM"] == ["2"]
    plan = construir_plan(S, P, R, cat, {})
    assert not acciones(plan, "APLICAR_RETIRO") and not acciones(plan, "PENDIENTE_RETIRO")
    assert [a["clave"] for a in acciones(plan, "REVISAR_SOLO_RGM")] == ["2"]


def test_cursos_disputa_consenso_y_fuente_unica():
    S = {"1": sige("6° Básico A"), "2": sige("6° Básico A"), "3": sige("6° Básico A")}
    P = {"1": planilla("6° Básico B"), "2": planilla("6° Básico A")}
    R = {"1": rgm("5° Básico A"), "2": rgm("5° Básico A"), "3": rgm("5° Básico A")}
    cat = clasificar(S, P, R)
    assert cat["CURSO_DISPUTA_SIGE_PLANILLA"] == ["1"]
    assert cat["CURSO_CONSENSO_DISTINTO_RGM"] == ["2"]
    assert cat["CURSO_SIGE_DISTINTO_RGM"] == ["3"]
    plan = construir_plan(S, P, R, cat, {})
    assert [a["clave"] for a in acciones(plan, "ACTUALIZAR_CURSO")] == ["2"]          # solo el consenso se actualiza
    assert sorted(a["clave"] for a in acciones(plan, "REVISAR_CURSO")) == ["1", "3"]


def test_planilla_sin_letra_no_genera_conflicto():
    S = {"1": sige("7° Básico A")}
    P = {"1": planilla("SEPTIMO")}
    R = {"1": rgm("7° Básico A")}
    cat = clasificar(S, P, R)
    assert "CURSO_DISPUTA_SIGE_PLANILLA" not in cat and cat["CUADRADO"] == ["1"]


def test_funciona_sin_planilla():
    S = {"1": sige(), "2": sige()}
    R = {"1": rgm(), "3": rgm()}
    cat = clasificar(S, {}, R)
    assert cat["ALTA_SOLO_SIGE"] == ["2"] and cat["SOLO_EN_RGM"] == ["3"]
    assert "FALTA_EN_PLANILLA_CON_SIGE" not in cat
    assert construir_plan(S, {}, R, cat, {})        # el plan se arma igual


def test_dato_vacio_no_pisa_y_completa_solo_lo_que_falta():
    # RGM con fecha de relleno del importador y sexo sin informar: se completan desde SIGE/planilla.
    R = {"1": rgm(fecha_nacimiento=dt.date(2000, 1, 1), sexo="No Informado")}
    S = {"1": sige()}
    P = {"1": planilla()}
    plan = construir_plan(S, P, R, clasificar(S, P, R), {})
    completar = {a["campo"]: a for a in acciones(plan, "COMPLETAR")}
    assert completar["fecha_nacimiento"]["valor_propuesto"] == str(F)
    assert "sexo" in completar
    assert "domicilio" not in completar            # el RGM ya tenía domicilio: no se toca

    # Si ninguna fuente aporta el dato, no se propone nada (un vacío nunca reemplaza)
    S2, P2 = {"1": sige(fecha_nacimiento=None, sexo=None)}, {"1": planilla(fecha_nacimiento=None, sexo=None)}
    plan2 = construir_plan(S2, P2, R, clasificar(S2, P2, R), {})
    campos2 = {a["campo"] for a in acciones(plan2, "COMPLETAR")}
    assert "fecha_nacimiento" not in campos2 and "sexo" not in campos2

    # Si el RGM ya tiene un dato válido y la fuente viene vacía, no hay acción
    R3 = {"1": rgm()}
    S3, P3 = {"1": sige(fecha_nacimiento=None)}, {"1": planilla(fecha_nacimiento=None)}
    assert not [a for a in construir_plan(S3, P3, R3, clasificar(S3, P3, R3), {}) if a["campo"] == "fecha_nacimiento"]

def test_diferencia_real_de_identidad_se_revisa_no_se_aplica():
    S = {"1": sige(nombres="María José")}
    R = {"1": rgm(nombres="Maria Jose")}              # solo acentos: no es diferencia
    assert not acciones(construir_plan(S, {}, R, clasificar(S, {}, R), {}), "REVISAR_IDENTIDAD")
    S = {"1": sige(nombres="Camila")}
    R = {"1": rgm(nombres="Catalina")}                # nombre distinto de verdad
    assert len(acciones(construir_plan(S, {}, R, clasificar(S, {}, R), {}), "REVISAR_IDENTIDAD")) == 1


def test_alta_sin_fecha_de_nacimiento_se_crea_con_fecha_provisoria():
    S = {"1": sige(fecha_nacimiento=None)}
    P = {"1": planilla(fecha_nacimiento=None)}
    plan = construir_plan(S, P, {}, clasificar(S, P, {}), {})
    assert [a["accion"] for a in plan] == ["CREAR_ALUMNO_FECHA_PENDIENTE"]
    assert plan[0]["valor_propuesto"] == "1900-01-01" and "pendiente" in plan[0]["nota"]
    # si alguna fuente trae la fecha, se crea normal con esa fecha
    P = {"1": planilla()}
    S2 = {"1": sige(fecha_nacimiento=None)}
    plan = construir_plan(S2, P, {}, clasificar(S2, P, {}), {})
    assert [a["accion"] for a in plan] == ["CREAR_ALUMNO_Y_MATRICULA"]


def test_fecha_provisoria_cuenta_como_dato_faltante_y_se_completa():
    from reglas_estudiante import FECHA_NACIMIENTO_PENDIENTE
    R = {"1": rgm(fecha_nacimiento=FECHA_NACIMIENTO_PENDIENTE)}
    S, P = {"1": sige()}, {"1": planilla()}
    plan = construir_plan(S, P, R, clasificar(S, P, R), {})
    fn = [a for a in plan if a["accion"] == "COMPLETAR" and a["campo"] == "fecha_nacimiento"]
    assert fn and fn[0]["valor_propuesto"] == str(F)
    filas, _ = medir_calidad(S, P, R)
    assert next(f for f in filas if f["campo"] == "fecha_nacimiento")["ok_hoy"] == 0


def test_ipe_en_rgm_y_run_en_sige_se_unifica_en_vez_de_duplicar():
    ipe = "1008135254"
    S = {"29210864": sige()}
    R = {ipe: rgm()}
    cat = clasificar(S, {}, R)
    pares = detectar_ipe_run(S, {}, R, cat)
    assert pares == {ipe: "29210864"}
    plan = construir_plan(S, {}, R, cat, pares)
    assert not acciones(plan, "CREAR_ALUMNO_Y_MATRICULA")
    assert acciones(plan, "UNIFICAR_IDENTIDAD")


def test_medir_calidad_cuenta_lo_completable():
    S = {"1": sige(), "2": sige()}
    P = {"1": planilla(), "2": planilla()}
    R = {"1": rgm(apt_nombre="", apt_rut="", apt_telefono="", apt_correo=""), "2": rgm()}
    filas, resumen = medir_calidad(S, P, R)
    apod = next(f for f in filas if f["campo"] == "apoderado_titular")
    assert apod["universo"] == 2 and apod["ok_hoy"] == 1 and apod["completable"] == 1 and apod["pct_consolidado"] == 100.0
    assert resumen["pct_consolidado"] >= resumen["pct_hoy"]

def test_alta_de_alumno_que_ya_existe_solo_crea_matricula():
    S = {"1": sige(), "2": sige()}
    P = {"1": planilla(), "2": planilla()}
    cat = clasificar(S, P, {})
    conocidos = {"1": 555}                                   # el alumno 1 ya existe en el RGM (historial / otro colegio)
    plan = construir_plan(S, P, {}, cat, {}, conocidos)
    por_clave = {a["clave"]: a for a in plan}
    assert por_clave["1"]["accion"] == "CREAR_MATRICULA" and "555" in por_clave["1"]["nota"]
    assert por_clave["2"]["accion"] == "CREAR_ALUMNO_Y_MATRICULA"


def test_alumno_existente_sin_fecha_en_fuentes_no_queda_bloqueado():
    S = {"1": sige(fecha_nacimiento=None)}
    P = {"1": planilla(fecha_nacimiento=None)}
    plan = construir_plan(S, P, {}, clasificar(S, P, {}), {}, {"1": 7})
    assert [a["accion"] for a in plan] == ["CREAR_MATRICULA"]       # la fecha ya está en el RGM
