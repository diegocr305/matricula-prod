"""Construcción de tablas CEDS con datos sintéticos (sin BD): integridad referencial y reglas del plan."""
import datetime
import json

from ede_export import constantes as K
from ede_export.construccion import construir_tablas
from ede_export.validaciones import validar_run
from ede_fixtures import apo as _apo, datos_local as _datos, lectura as _lectura, mat as _mat, run as _run


def _construir(mats, apos, **kw):
    return construir_tablas(_lectura(mats, apos, **{k: kw.pop(k) for k in ("salud", "con_previa") if k in kw}),
                            _datos(), **kw)


def test_integridad_referencial_en_memoria():
    mats = [_mat(i) for i in range(1, 6)]
    tablas, _ = _construir(mats, [_apo(100 + i) for i in range(1, 6)], relleno=True)
    personas = {p["PersonId"] for p in tablas["Person"]}
    orgs = {o["OrganizationId"] for o in tablas["Organization"]} | {K.ORG_MINEDUC}
    opr = {r["OrganizationPersonRoleId"] for r in tablas["OrganizationPersonRole"]}
    for tabla in ("PersonIdentifier", "PersonAddress", "PersonTelephone", "PersonEmailAddress", "PersonBirthplace",
                  "OrganizationPersonRole", "PersonStatus", "PersonDegreeOrCertificate"):
        assert all(f["PersonId"] in personas for f in tablas[tabla]), tabla
    assert all(r["PersonId"] in personas and r["RelatedPersonId"] in personas for r in tablas["PersonRelationship"])
    assert all(r["OrganizationId"] in orgs for r in tablas["OrganizationPersonRole"])
    assert all(r["Parent_OrganizationId"] in orgs and r["OrganizationId"] in orgs for r in tablas["OrganizationRelationship"])
    assert all(k["OrganizationPersonRoleId"] in opr for k in tablas["K12StudentEnrollment"])
    assert {r["RoleId"] for r in tablas["OrganizationPersonRole"]} <= {K.ROL_ESTUDIANTE, K.ROL_APODERADO}
    assert K.ORG_MINEDUC not in {o["OrganizationId"] for o in tablas["Organization"]}


def test_un_solo_registro_por_adulto_y_una_relacion_31_por_alumno():
    mats = [_mat(1), _mat(2, id_apoderado_principal=101, id_apoderado_suplente=103)]  # misma madre para 2 alumnos
    apos = [_apo(101), _apo(103, rut_pasaporte=_run(10_000_103), relacion_estudiante="Abuela Materna")]
    tablas, informe = _construir(mats, apos, relleno=True)
    adultos = {r["PersonId"] for r in tablas["PersonRelationship"]}
    for tabla in ("PersonAddress", "PersonTelephone", "PersonEmailAddress"):
        por_persona = [f["PersonId"] for f in tablas[tabla] if f["PersonId"] in adultos]
        assert len(por_persona) == len(set(por_persona)), tabla
    rel31 = [r for r in tablas["PersonRelationship"] if r["RefPersonRelationshipId"] == K.REL_APODERADO]
    assert sorted(r["RelatedPersonId"] for r in rel31) == sorted({r["RelatedPersonId"] for r in rel31})
    assert len(rel31) == 2
    suplente = [r for r in tablas["PersonRelationship"] if r["RefPersonRelationshipId"] == K.REL_OTRO]
    assert len(suplente) == 1 and suplente[0]["ContactPriorityNumber"] == 2
    assert len({p["PersonId"] for p in tablas["Person"]}) == len(tablas["Person"])
    # la madre compartida es una sola Person: 2 alumnos + 2 adultos
    assert len(tablas["Person"]) == 4


def test_estados_27_28_29_una_por_alumno_y_30_en_retirada():
    mats = [_mat(1), _mat(2), _mat(3, tipo_matricula="Provisoria"),
            _mat(4, estado="Retirada", fecha_retiro=datetime.date(2026, 6, 1), motivo_retiro="Cambio de ciudad")]
    tablas, _ = _construir(mats, [_apo(100 + i) for i in range(1, 5)], con_previa={2})
    por_alumno = {}
    for s in tablas["PersonStatus"]:
        por_alumno.setdefault(s["PersonId"], []).append(s["RefPersonStatusTypeId"])
    tipos = sorted(sorted(v) for v in por_alumno.values())
    assert [t for t in tipos if len(t) == 1] == [[27], [28], [29]]
    retirada = [v for v in tipos if 30 in v][0]
    assert retirada == [27, 30]
    s30 = next(s for s in tablas["PersonStatus"] if s["RefPersonStatusTypeId"] == 30)
    assert s30["Description"] == "Cambio de ciudad" and s30["StatusStartDate"] == s30["StatusEndDate"] == "2026-06-01"
    # inscripción solo para matrículas vigentes
    assert len(tablas["K12StudentEnrollment"]) == 3


def test_excedente_y_practica():
    mats = [_mat(1, es_excedente=True, numero_resolucion_excedente="123", fecha_resolucion_excedente=datetime.date(2026, 4, 1),
                 es_alumno_practica=True)]
    tablas, _ = _construir(mats, [_apo(101)])
    est = {s["RefPersonStatusTypeId"]: s for s in tablas["PersonStatus"]}
    assert set(est) == {27, 24, 26} and est[24]["docNumber"] == 123 and est[24]["StatusStartDate"] == "2026-04-01"


def test_run_invalido_y_pendiente_se_omiten_y_se_cuentan():
    mats = [_mat(1, run_ipe="12345678-0"), _mat(2, id_apoderado_principal=102)]
    apos = [_apo(101, rut_pasaporte="PEND-0001"), _apo(102)]
    tablas, informe = _construir(mats, apos)
    c = informe["omitidos_por_motivo"]
    assert c["alumno_run_invalido"] == 1 and c["adulto_run_pendiente"] == 1
    ruts = [i["Identifier"] for i in tablas["PersonIdentifier"] if i["RefPersonIdentificationSystemId"] == K.ID_RUN]
    assert ruts and all(validar_run(r) for r in ruts)
    assert not any("PEND" in str(i["Identifier"]) for i in tablas["PersonIdentifier"])
    assert len(tablas["Person"]) == 4  # el apoderado con RUN pendiente igual se exporta como persona


def test_correlativo_ipe_y_telefonos():
    mats = [_mat(1, numero_correlativo=12345, run_ipe=_run(100_000_005)), _mat(2, id_apoderado_principal=102)]
    apos = [_apo(101, telefono="95624564"), _apo(102, telefono="+56997008814")]
    tablas, informe = _construir(mats, apos)
    sistemas = [(i["RefPersonIdentificationSystemId"]) for i in tablas["PersonIdentifier"]]
    assert K.ID_IPE in sistemas
    matr = [i["Identifier"] for i in tablas["PersonIdentifier"] if i["RefPersonIdentificationSystemId"] == K.ID_N_MATRICULA]
    assert matr == ["2"] and informe["omitidos_por_motivo"]["alumno_sin_correlativo_valido"] == 1
    tels = [t["TelephoneNumber"] for t in tablas["PersonTelephone"]]
    assert tels == ["+56997008814"] and tablas["PersonTelephone"][0]["RefPersonTelephoneNumberTypeId"] == K.TEL_PERSONA_MOVIL
    assert informe["omitidos_por_motivo"]["adulto_telefono_descartado"] == 1


def test_telefono_fijo_va_como_segundo_numero_casa():
    mats = [_mat(1)]
    apos = [_apo(101, telefono="982810561", telefono_fijo="322345678")]
    tablas, _ = _construir(mats, apos)
    tels = {t["TelephoneNumber"]: t for t in tablas["PersonTelephone"]}
    assert set(tels) == {"+56982810561", "+56322345678"}
    assert tels["+56322345678"]["RefPersonTelephoneNumberTypeId"] == K.TEL_PERSONA_CASA
    assert tels["+56322345678"]["PrimaryTelephoneNumberIndicator"] == 0


def test_fechas_largas_y_centinela():
    mats = [_mat(1, fecha_nacimiento=datetime.date(1900, 1, 1), fecha_matricula=datetime.date(2026, 7, 1))]
    tablas, informe = _construir(mats, [_apo(101)])
    est = next(r for r in tablas["OrganizationPersonRole"] if r["RoleId"] == K.ROL_ESTUDIANTE)
    assert est["EntryDate"] == "2026-07-01 00:00:00-04:00"
    assert tablas["Person"][0]["Birthdate"] is None
    assert informe["omitidos_por_motivo"]["alumno_fecha_nacimiento_pendiente"] == 1


def test_relleno_solo_con_flag():
    tablas, _ = _construir([_mat(1)], [_apo(101)], relleno=False)
    assert all(a["PostalCode"] is None and a["ApartmentRoomOrSuiteNumber"] is None for a in tablas["PersonAddress"])
    tablas, _ = _construir([_mat(1)], [_apo(101)], relleno=True)
    assert all(a["PostalCode"] == "0000000" and a["ApartmentRoomOrSuiteNumber"] for a in tablas["PersonAddress"])
    assert {a["ApartmentRoomOrSuiteNumber"] for a in tablas["PersonAddress"]} >= {"Cerro Alegre"}


def test_diagnostico_solo_completos():
    mats = [_mat(1), _mat(2, apellido_materno=None)]
    tablas, informe = _construir(mats, [_apo(101), _apo(102)], relleno=True, solo_completos=True)
    assert informe["omitidos_por_motivo"]["alumnos_exportados"] == 1
    assert informe["omitidos_por_motivo"]["excluidas_por_diagnostico_solo_completos"] == 1


def test_alumno_sin_apoderado_se_exporta_y_se_cuenta():
    tablas, informe = _construir([_mat(1, id_apoderado_principal=None)], [])
    assert informe["omitidos_por_motivo"]["alumno_sin_relacion_apoderado_31"] == 1
    assert not tablas.get("PersonRelationship")


def test_salud_solo_con_flag_y_matricula_unica_por_alumno():
    mats = [_mat(1), _mat(5, id_estudiante=1, letra_curso="B")]  # cambio de curso: se exporta el último
    salud = {1: {"sistema_salud": "Fonasa", "diagnostico_medico": "Asma"}}
    t1, i1 = _construir(mats, [_apo(101)], salud=salud)
    assert "PersonHealth" not in t1 and i1["omitidos_por_motivo"]["alumnos_exportados"] == 1
    t2, _ = _construir(mats, [_apo(101)], salud=salud, incluir_salud=True)
    assert "Asma" in t2["PersonHealth"][0]["description"]


def test_informe_sin_datos_personales():
    mats = [_mat(1)]
    _, informe = _construir(mats, [_apo(101)])
    texto = json.dumps(informe, ensure_ascii=False)
    for dato in ("Pérez", "Juan", "correo.cl", "982810561", "Calle Uno"):
        assert dato not in texto
