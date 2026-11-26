# -*- coding: utf-8 -*-
"""Reglas del plan de carga (SIGE manda, planilla solo completa la ficha). Datos ficticios, sin base de datos."""
import datetime as dt

from etl.plan_carga import MOTIVO_DESVINCULADO, MOTIVO_TRASLADO, planificar
from etl.rut import dv_rut

ANIO, RBD = 2026, "9001"
F = dt.date(2012, 5, 1)
RUT_ALU, RUT_APO = "10000001", "12000001"


def sige(curso="5° básico A", retirado=False, **kw):
    r = {"origen": "sige", "dv": dv_rut(RUT_ALU), "nombres": "Ana", "apellido_paterno": "Prueba", "apellido_materno": "Uno",
         "sexo": "Femenino", "fecha_nacimiento": F, "direccion": "Calle Falsa 123", "comuna": "Valparaíso", "cod_ensenanza": 110,
         "cod_grado": "5", "curso": curso, "letra_curso": "A", "fecha_ingreso_curso": dt.date(2026, 3, 2), "retirado": retirado,
         "fecha_retiro": dt.date(2026, 6, 1) if retirado else None}
    r.update(kw)
    return r


def planilla(**kw):
    r = {"origen": "planilla", "nombres": "Ana", "apellido_paterno": "Prueba", "apellido_materno": "Uno", "sexo": "Femenino",
         "fecha_nacimiento": F, "calle": "Calle Falsa", "numero": "123", "sector": "Cerro Alegre", "comuna": "Valparaíso",
         "curso": "5° Básico A", "fecha_matricula": dt.date(2026, 3, 1), "retirado": False, "correo_estudiante": "ana@gmail.com",
         "apt_nombre": "Mama Prueba Uno", "apt_rut": RUT_APO, "apt_telefono": "9 1111 1111", "apt_correo": "mama@gmail.com",
         "aps_nombre": "", "aps_rut": "", "aps_telefono": "", "aps_correo": ""}
    r.update(kw)
    return r


def rgm(estado="Activa", **kw):
    r = {"origen": "rgm", "id_matricula": 7, "curso": "5° Básico A", "estado": estado, "cod_ensenanza": 110, "cod_grado": 5, "letra_curso": "A",
         "nivel_ensenanza": "Básica", "fecha_matricula": dt.date(2026, 3, 2), "fecha_ingreso_curso": dt.date(2026, 3, 2), "fecha_retiro": None,
         "motivo_retiro": "", "numero_correlativo": 3, "nombres": "Ana", "apellido_paterno": "Prueba", "apellido_materno": "Uno"}
    r.update(kw)
    return r


def snap(**kw):
    r = {"id": 55, "nombres": "Ana", "apellido_paterno": "Prueba", "apellido_materno": "Uno", "sexo": "F", "fecha_nacimiento": F,
         "domicilio": "Calle Falsa 123 Valparaíso", "calle": None, "numero": None, "sector": None, "comuna": None,
         "correo_personal": None, "correo_institucional": None, "principal": None, "suplente": None, "salud": None}
    r.update(kw)
    return r


def plan(S=None, P=None, R=None, conocidos=None, sn=None, apod=None, cross=None, **kw):
    return planificar(S or {}, P or {}, R or {}, conocidos or {}, sn or {}, apod or {}, cross or {}, kw.pop("rbd", RBD), ANIO, **kw)


def de(ops, nombre):
    return [o for o in ops if o["op"] == nombre]


def tipos(revisar):
    return sorted(x["tipo"] for x in revisar)


def test_alumno_nuevo_se_crea_con_ficha_apoderado_y_salud():
    P = planilla(salud_prevision="FONASA", salud_letra_fonasa="B", salud_diagnostico="No", salud_nee="Sí", salud_nee_tipo="Transitoria")
    ops, rev, _ = plan({RUT_ALU: sige()}, {RUT_ALU: P})
    est = de(ops, "ESTUDIANTE_NUEVO")[0]["datos"]
    assert est["run_ipe"] == f"{RUT_ALU}-{dv_rut(RUT_ALU)}" and est["fecha_nacimiento"] == F and est["calle"] == "Calle Falsa"
    assert est["correo_personal"] == "ana@gmail.com" and est["domicilio"] == "Calle Falsa 123, Cerro Alegre, Valparaíso"
    mat = de(ops, "MATRICULA_NUEVA")[0]["datos"]
    assert mat["estado"] == "Activa" and mat["curso"] == "5° Básico A" and mat["fecha_matricula"] == dt.date(2026, 3, 1)
    apo = de(ops, "APODERADO_NUEVO")[0]["datos"]
    assert apo["rut"] == f"{RUT_APO}-{dv_rut(RUT_APO)}" and apo["telefono"] == "911111111" and apo["apellido_materno"] == "Uno"
    assert de(ops, "APODERADO_VINCULAR")[0]["rol"] == "principal"
    assert de(ops, "FICHA_NUEVA")[0]["datos"] == {"sistema_salud": "FONASA", "letra_fonasa": "B", "diagnostico_medico": "No", "nee": "Sí", "nee_tipo": "transitoria"}
    assert tipos(rev) == []


def test_alumno_sin_fecha_de_nacimiento_se_crea_con_fecha_provisoria_y_queda_en_la_lista():
    ops, rev, _ = plan({RUT_ALU: sige(fecha_nacimiento=None)}, {RUT_ALU: planilla(fecha_nacimiento=None)})
    assert de(ops, "ESTUDIANTE_NUEVO")[0]["datos"]["fecha_nacimiento"] == dt.date(1900, 1, 1)
    assert tipos(rev) == ["SIN_FECHA_NACIMIENTO"]


def test_alumno_que_ya_existe_en_el_rgm_solo_recibe_matricula():
    ops, _, _ = plan({RUT_ALU: sige()}, conocidos={RUT_ALU: 55})
    assert [o["op"] for o in ops] == ["MATRICULA_NUEVA"] and ops[0]["id_estudiante"] == 55


def test_retiro_es_traslado_si_esta_vigente_en_otro_colegio_y_desvinculado_si_no():
    S = {RUT_ALU: sige(retirado=True)}
    for cross, esperado in (({RUT_ALU: {"9002"}}, MOTIVO_TRASLADO), ({}, MOTIVO_DESVINCULADO), ({RUT_ALU: {RBD}}, MOTIVO_DESVINCULADO)):
        ops, _, _ = plan(S, R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55}, cross=cross)
        r = de(ops, "MATRICULA_RETIRO")[0]
        assert r["despues"] == {"estado": "Retirada", "fecha_retiro": dt.date(2026, 6, 1), "motivo_retiro": esperado}
        assert r["antes"]["estado"] == "Activa"


def test_retirado_sin_motivo_en_el_rgm_solo_completa_el_motivo():
    R = {RUT_ALU: rgm("Inactiva", fecha_retiro=dt.date(2026, 6, 1))}
    ops, _, _ = plan({RUT_ALU: sige(retirado=True)}, R=R, conocidos={RUT_ALU: 55})
    c = de(ops, "MATRICULA_COMPLETAR")[0]
    assert c["despues"] == {"motivo_retiro": MOTIVO_DESVINCULADO} and not de(ops, "MATRICULA_RETIRO")


def test_alumno_nuevo_retirado_se_crea_como_retirado():
    ops, _, _ = plan({RUT_ALU: sige(retirado=True)}, cross={RUT_ALU: {"9002"}})
    d = de(ops, "MATRICULA_NUEVA")[0]["datos"]
    assert d["estado"] == "Retirada" and d["motivo_retiro"] == MOTIVO_TRASLADO and d["fecha_retiro"] == dt.date(2026, 6, 1)


def test_reactivacion_se_aplica_segun_sige():
    R = {RUT_ALU: rgm("Retirada", fecha_retiro=dt.date(2026, 5, 1), motivo_retiro="x")}
    ops, rev, _ = plan({RUT_ALU: sige()}, R=R, conocidos={RUT_ALU: 55})
    r = de(ops, "MATRICULA_REACTIVAR")[0]
    assert not rev and r["despues"]["estado"] == "Activa" and r["despues"]["fecha_retiro"] is None


def test_cambio_de_curso_y_de_ensenanza_se_actualizan_al_de_sige():
    R = {RUT_ALU: rgm("Activa", curso="5° Básico B", cod_ensenanza=110)}
    ops, _, _ = plan({RUT_ALU: sige("6° básico A", cod_grado="6")}, R=R, conocidos={RUT_ALU: 55})
    c = de(ops, "MATRICULA_CURSO")[0]
    assert c["despues"]["curso"] == "6° Básico A" and c["despues"]["cod_grado"] == 6 and c["antes"]["curso"] == "5° Básico B"
    # mismo curso pero otra enseñanza (410 vs 510)
    R = {RUT_ALU: rgm("Activa", curso="1° Medio A", cod_ensenanza=410)}
    ops, _, _ = plan({RUT_ALU: sige("1° medio A", cod_ensenanza=510, cod_grado="1")}, R=R, conocidos={RUT_ALU: 55})
    assert de(ops, "MATRICULA_CURSO")[0]["despues"]["cod_tipo_ensenanza"] == 510


def test_colegio_protegido_no_aplica_retiros_ni_cursos_pero_si_agrega_lo_que_falta():
    R = {"10000001": rgm(), "10000002": rgm(curso="5° Básico B", id_matricula=8)}
    S = {"10000001": sige(retirado=True), "10000002": sige("6° básico A", cod_grado="6"), "10000003": sige()}
    ops, rev, st = plan(S, R=R, conocidos={"10000001": 1, "10000002": 2}, rbd="1520")
    assert st["protegido"] and not de(ops, "MATRICULA_RETIRO") and not de(ops, "MATRICULA_CURSO")
    assert tipos(rev) == ["PROTEGIDO_CURSO", "PROTEGIDO_RETIRO"] and de(ops, "MATRICULA_NUEVA")


def test_solo_planilla_y_solo_rgm_van_a_la_lista_y_no_se_crean_ni_retiran():
    ops, rev, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla(), "10000009": planilla(retirado=True)},
                       R={RUT_ALU: rgm(), "10000008": rgm(id_matricula=9)}, conocidos={RUT_ALU: 55})
    assert tipos(rev) == ["SOLO_PLANILLA", "SOLO_RGM"]
    assert not any(o.get("clave") in ("10000009", "10000008") for o in ops)


def test_la_ficha_solo_llena_vacios_y_nunca_pisa():
    sn = snap(domicilio="Calle Falsa 123 Valparaíso", calle="Otra Calle", comuna=None, correo_personal="viejo@gmail.com", sexo="F")
    ops, _, _ = plan({RUT_ALU: sige(sexo="Masculino")}, {RUT_ALU: planilla(correo_estudiante="nuevo@gmail.com")},
                     R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55}, sn={RUT_ALU: sn})
    d = de(ops, "ESTUDIANTE_COMPLETAR")[0]["despues"]
    assert d == {"numero": "123", "sector": "Cerro Alegre", "comuna": "Valparaíso"}     # no toca calle, correo, sexo ni domicilio


def test_domicilio_se_guarda_tal_cual_sin_comparar_ni_pisar():
    sn = snap(domicilio="Av Siempre Viva 742 Valparaíso")           # no coincide con la planilla: da igual
    ops, rev, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla()}, R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55}, sn={RUT_ALU: sn})
    d = de(ops, "ESTUDIANTE_COMPLETAR")[0]["despues"]
    assert d["calle"] == "Calle Falsa" and d["numero"] == "123" and "domicilio" not in d      # estructuradas sí; el domicilio existente no se pisa
    assert "DOMICILIO_DISTINTO" not in tipos(rev)


def test_alumno_sin_domicilio_toma_el_de_la_planilla_y_si_no_el_de_sige():
    ops, _, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla(calle="", numero="", sector="", comuna="")})
    assert de(ops, "ESTUDIANTE_NUEVO")[0]["datos"]["domicilio"] == "Calle Falsa 123 Valparaíso"          # el de SIGE tal cual
    ops, _, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla()})
    assert de(ops, "ESTUDIANTE_NUEVO")[0]["datos"]["domicilio"] == "Calle Falsa 123, Cerro Alegre, Valparaíso"


def test_apoderado_sin_rut_se_crea_con_identificador_pendiente():
    ops, rev, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla(apt_rut="")})
    apo = de(ops, "APODERADO_NUEVO")[0]["datos"]
    assert apo["rut"] == f"PEND-{RUT_ALU}-T" and apo["nombres"] == "Mama" and apo["apellido_paterno"] == "Prueba" and apo["telefono"] == "911111111"
    assert de(ops, "APODERADO_VINCULAR")[0]["rol"] == "principal" and tipos(rev) == ["APODERADO_RUT_PENDIENTE"]
    assert len(apo["rut"]) <= 20


def test_numero_que_no_es_run_se_guarda_como_provisorio_tal_cual():
    ops, rev, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla(apt_rut="555123456")})
    assert de(ops, "APODERADO_NUEVO")[0]["datos"]["rut"] == "555123456" and tipos(rev) == ["RUT_PROVISORIO"]
    ops, rev, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla(apt_rut="1008135254")})      # IPE/IPA oficial: no es provisorio
    assert de(ops, "APODERADO_NUEVO")[0]["datos"]["rut"] == "1008135254" and tipos(rev) == []


def test_rut_pendiente_se_confirma_cuando_la_planilla_trae_el_rut_real():
    pend = {"id": 40, "rut": f"PEND-{RUT_ALU}-T", "clave": "x", "pendiente": True, "telefono": None, "correo_electronico": None}
    ops, _, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla()}, R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55},
                     sn={RUT_ALU: snap(principal=pend, calle="x", numero="1", sector="y", comuna="z", correo_personal="a@b.cl")})
    c = de(ops, "APODERADO_COMPLETAR")[0]
    assert c["id_apoderado"] == 40 and c["despues"] == {"rut_pasaporte": f"{RUT_APO}-{dv_rut(RUT_APO)}"} and c["antes"] == {"rut_pasaporte": pend["rut"]}
    # si la planilla sigue sin RUT, no hay nada que comparar ni que avisar
    ops, rev, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla(apt_rut="")}, R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55},
                       sn={RUT_ALU: snap(principal=pend, calle="x", numero="1", sector="y", comuna="z", correo_personal="a@b.cl")})
    assert not de(ops, "APODERADO_COMPLETAR") and tipos(rev) == []


def test_correo_institucional_va_a_su_columna_y_el_sexo_f_m_no_se_cambia():
    ops, _, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla(correo_estudiante="10000001-8@slepvalparaiso.cl")},
                     R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55}, sn={RUT_ALU: snap(calle="x", numero="1", sector="y", comuna="z")})
    d = de(ops, "ESTUDIANTE_COMPLETAR")[0]["despues"]
    assert d == {"correo_institucional": "10000001-8@slepvalparaiso.cl"}


def test_apoderado_existente_se_reutiliza_y_hermanos_comparten_uno_nuevo():
    clave = RUT_APO
    ops, _, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla()}, R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55}, sn={RUT_ALU: snap()},
                     apod={clave: {"id": 900, "telefono": None, "correo_electronico": "ya@x.cl"}})
    assert de(ops, "APODERADO_VINCULAR")[0]["id_apoderado"] == 900 and not de(ops, "APODERADO_NUEVO")
    assert de(ops, "APODERADO_COMPLETAR")[0]["despues"] == {"telefono": "911111111"}      # el correo ya estaba
    S = {"10000001": sige(), "10000002": sige()}
    P = {"10000001": planilla(), "10000002": planilla()}
    ops, _, _ = plan(S, P)
    assert len(de(ops, "APODERADO_NUEVO")) == 1 and len(de(ops, "APODERADO_VINCULAR")) == 2


def test_apoderado_distinto_al_del_rgm_va_a_la_lista_y_suplente_igual_al_titular_no_se_duplica():
    sn = snap(principal={"id": 1, "clave": "99999999", "telefono": "1", "correo_electronico": "a@b.cl"})
    ops, rev, _ = plan({RUT_ALU: sige()}, {RUT_ALU: planilla()}, R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55}, sn={RUT_ALU: sn})
    assert "APODERADO_DISTINTO" in tipos(rev) and not de(ops, "APODERADO_VINCULAR")
    P = planilla(aps_nombre="Mama Prueba Uno", aps_rut=RUT_APO)
    ops, _, _ = plan({RUT_ALU: sige()}, {RUT_ALU: P})
    assert [o["rol"] for o in de(ops, "APODERADO_VINCULAR")] == ["principal"]


def test_ficha_existente_solo_completa_campos_vacios():
    salud = {"id_ficha": 31, "sistema_salud": "ISAPRE", "letra_fonasa": None, "cesfam": "", "centro_emergencia": None, "alergias": None,
             "diagnostico_medico": "No", "medico_tratante": None, "medicamento": None, "nee": "No", "nee_tipo": None}
    P = planilla(salud_prevision="FONASA", salud_letra_fonasa="C", salud_cesfam="CESFAM Uno", salud_nee="Sí")
    ops, _, _ = plan({RUT_ALU: sige()}, {RUT_ALU: P}, R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55},
                     sn={RUT_ALU: snap(calle="x", numero="1", sector="y", comuna="z", correo_personal="a@b.cl", salud=salud)})
    f = de(ops, "FICHA_COMPLETAR")[0]
    assert f["despues"] == {"letra_fonasa": "C", "cesfam": "CESFAM Uno"}            # no pisa ISAPRE ni nee='No'


def test_fecha_provisoria_en_el_rgm_se_completa_desde_sige():
    sn = snap(fecha_nacimiento=dt.date(1900, 1, 1), calle="x", numero="1", sector="y", comuna="z", correo_personal="a@b.cl")
    ops, _, _ = plan({RUT_ALU: sige()}, R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55}, sn={RUT_ALU: sn})
    assert de(ops, "ESTUDIANTE_COMPLETAR")[0]["despues"] == {"fecha_nacimiento": F}


def test_diferencia_de_identidad_va_a_la_lista():
    ops, rev, _ = plan({RUT_ALU: sige(nombres="Camila")}, R={RUT_ALU: rgm()}, conocidos={RUT_ALU: 55},
                       sn={RUT_ALU: snap(nombres="Catalina", calle="x", numero="1", sector="y", comuna="z", correo_personal="a@b.cl")})
    assert tipos(rev) == ["IDENTIDAD_DISTINTA"] and not de(ops, "ESTUDIANTE_COMPLETAR")
