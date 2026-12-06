"""Reglas puras del motor documental: transiciones, folio, huella, codigo publico y permisos. Sin BD ni red."""
import re

import pytest

import reglas_documental as r
import roles


def usuario(rol, id_usuario=1, colegio=17):
    return {"id_usuario": id_usuario, "rol": rol, "id_establecimiento": colegio}


def doc(**kw):
    base = {"id": 1, "id_establecimiento": 17, "estado": "firmado", "sensible": False, "id_redactor": 10, "tipo": "memorandum"}
    base.update(kw)
    return base


# --------------------------------------------------------------------------- estados
def test_transiciones_validas_e_invalidas():
    assert r.puede_transicionar("borrador", "en_firma")
    assert r.puede_transicionar("en_firma", "firmado")
    assert r.puede_transicionar("en_firma", "rechazado")
    assert r.puede_transicionar("en_firma", "borrador")  # retirar de firma
    assert r.puede_transicionar("firmado", "anulado")
    assert r.puede_transicionar("borrador", "anulado")
    assert not r.puede_transicionar("borrador", "firmado")  # no se salta la firma
    assert not r.puede_transicionar("firmado", "borrador")
    assert not r.puede_transicionar("firmado", "en_firma")
    assert not r.puede_transicionar("rechazado", "borrador")  # no se reabre: se duplica
    assert not r.puede_transicionar("anulado", "borrador")
    assert not r.puede_transicionar("anulado", "anulado")


def test_todos_los_estados_estan_en_la_tabla():
    assert set(r.TRANSICIONES) == set(r.ESTADOS)


# --------------------------------------------------------------------------- tipos y folio
def test_tipos_con_sigla_y_familia():
    assert set(r.TIPOS) == {"acta_entrevista_apoderado", "acta_consejo_profesores", "acta_reunion_apoderados",
                            "acta_consejo_escolar", "acta_compromiso", "memorandum"}
    assert r.sigla("memorandum") == "MEM"
    assert r.familia("acta_compromiso") == "acta" and r.familia("memorandum") == "memorandum"
    assert len({d["sigla"] for d in r.TIPOS.values()}) == len(r.TIPOS)


def test_formato_de_folio():
    assert r.formato_folio("ACT-ENT", "1520", 2027, 1) == "ACT-ENT-1520-2027-0001"
    assert r.formato_folio("MEM", 1520, 2027, 3) == "MEM-1520-2027-0003"
    assert r.formato_folio("MEM", 1520, 2027, 12345) == "MEM-1520-2027-12345"
    assert r.formato_folio("MEM", 1520, 2027, 3, adenda=2) == "MEM-1520-2027-0003-A2"
    assert r.folio_adenda("MEM-1520-2027-0003", 1) == "MEM-1520-2027-0003-A1"


# --------------------------------------------------------------------------- huella
def test_huella_determinista_e_independiente_del_orden():
    a = {"b": 1, "a": [1, 2, {"z": 1, "y": 2}]}
    b = {"a": [1, 2, {"y": 2, "z": 1}], "b": 1}
    assert r.huella_contenido(a) == r.huella_contenido(b)
    assert re.fullmatch(r"[0-9a-f]{64}", r.huella_contenido(a))


def test_huella_cambia_si_cambia_el_contenido_o_el_orden_de_una_lista():
    assert r.huella_contenido({"a": 1}) != r.huella_contenido({"a": 2})
    assert r.huella_contenido({"a": [1, 2]}) != r.huella_contenido({"a": [2, 1]})
    assert r.huella_contenido({"t": "Año"}) == r.huella_contenido({"t": "Año"})


# --------------------------------------------------------------------------- codigo publico
def test_codigo_publico_formato_y_alfabeto():
    for _ in range(200):
        c = r.generar_codigo_publico()
        assert re.fullmatch(r"RGM-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}", c)
        assert not set("ILOU") & set(c[4:].replace("-", ""))
        assert r.normalizar_codigo(c) == c


def test_codigos_distintos():
    assert len({r.generar_codigo_publico() for _ in range(500)}) == 500


@pytest.mark.parametrize("texto,esperado", [
    ("rgm-0a1b-2c3d-4e5f", "RGM-0A1B-2C3D-4E5F"),
    ("  RGM 0A1B 2C3D 4E5F ", "RGM-0A1B-2C3D-4E5F"),
    ("RGM0A1B2C3D4E5F", "RGM-0A1B-2C3D-4E5F"),
    ("RGM-OAIB-2C3D-4E5F", "RGM-0A1B-2C3D-4E5F"),  # tolerancia Crockford O->0, I->1
    ("RGM-0A1B-2C3D", None),
    ("RGM-0A1B-2C3D-4E5U", None),  # U no esta en el alfabeto
    ("ABC-0A1B-2C3D-4E5F", None),
    ("", None), (None, None), (123, None), ("RGM-" + "A" * 80, None),
    ("RGM-0A1B-2C3D-4E5F'; DROP TABLE x;--", None),
])
def test_normalizar_codigo(texto, esperado):
    assert r.normalizar_codigo(texto) == esperado


def test_codigo_legado():
    assert r.parsear_codigo_legado("vlp-123-ab12ef") == (123, "AB12EF")
    assert r.parsear_codigo_legado("VLP-1-ZZZZZZ") is None
    assert r.parsear_codigo_legado("RGM-0A1B-2C3D-4E5F") is None
    assert r.parsear_codigo_legado(None) is None


# --------------------------------------------------------------------------- contenido
def test_validar_contenido_acta_estricto_y_borrador():
    assert r.validar_contenido("acta_compromiso", {}, estricto=False) == []
    errores = r.validar_contenido("acta_compromiso", {})
    assert len(errores) == 4
    ok = {"fecha": "2027-05-01", "lugar": "Sala", "asistentes": ["A"], "temas": ["T"], "acuerdos": [{"descripcion": "x"}]}
    assert r.validar_contenido("acta_compromiso", ok) == []
    assert r.validar_contenido("acta_compromiso", {**ok, "acuerdos": [{"descripcion": " "}]})


def test_validar_contenido_memorandum():
    assert len(r.validar_contenido("memorandum", {})) == 4
    ok = {"remitente": "Dir", "destinatarios": ["a"], "materia": "m", "cuerpo": "c"}
    assert r.validar_contenido("memorandum", ok) == []


def test_validar_contenido_rechaza_formas_y_tamanos():
    assert r.validar_contenido("memorandum", "texto")
    assert r.validar_contenido("otro_tipo", {})
    assert r.validar_contenido("memorandum", {"cuerpo": "x" * (r.MAX_TEXTO + 1)}, estricto=False)
    assert r.validar_contenido("acta_compromiso", {"asistentes": ["a"] * (r.MAX_ITEMS + 1)}, estricto=False)


def test_titulo():
    assert r.titulo_de("memorandum", {"materia": "Suspensión"}) == "Suspensión"
    assert r.titulo_de("acta_compromiso", {"temas": [{"titulo": "Asistencia"}]}) == "Asistencia"
    assert r.titulo_de("acta_compromiso", {}) == "Acta de compromiso"


# --------------------------------------------------------------------------- permisos
def test_roles_centrales_salen_de_roles_py():
    assert set(r.ROLES_CENTRALES) == {roles.ADMIN_SLEP, roles.UATP, roles.VISUALIZADOR_SLEP, roles.PLANIFICACION_SLEP, roles.ADMISION_SLEP}


@pytest.mark.parametrize("rol,puede", [
    ("Colegio", True), ("Matriculador", True), ("Docente_Jefe", True), ("Director", True),
    ("Visualizador_Colegio", False), ("UATP", False), ("admin_slep", False), ("Visualizador_SLEP", False), ("Planificacion_SLEP", False),
    ("rol_raro", False),
])
def test_puede_crear(rol, puede):
    assert r.puede_crear(usuario(rol)) is puede


def test_puede_crear_exige_establecimiento():
    assert not r.puede_crear({"id_usuario": 1, "rol": "Colegio", "id_establecimiento": None})


@pytest.mark.parametrize("rol,puede", [("Colegio", True), ("Matriculador", True), ("Docente_Jefe", True), ("Visualizador_Colegio", False), ("UATP", False)])
def test_puede_firmar(rol, puede):
    assert r.puede_firmar(usuario(rol)) is puede


@pytest.mark.parametrize("rol,puede", [("Colegio", True), ("Director/a", True), ("Matriculador", False), ("Docente_Jefe", False), ("admin_slep", False)])
def test_solo_el_director_anula(rol, puede):
    assert r.puede_anular(usuario(rol)) is puede


def test_borrador_solo_lo_ve_el_redactor():
    d = doc(estado="borrador")
    assert r.puede_ver(usuario("Docente_Jefe", 10), d, [], [], [])
    assert not r.puede_ver(usuario("Colegio", 1), d, [], [], [])  # ni el Director/a


def test_colegio_ajeno_nunca():
    assert not r.puede_ver(usuario("Colegio", 1, colegio=99), doc(), [], [], [])
    assert not r.puede_ver(usuario("Colegio", 10, colegio=99), doc(id_redactor=10), [], [], [])


def test_no_sensible_lo_ve_todo_el_colegio_con_la_pestana():
    for rol in ("Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio"):
        assert r.puede_ver(usuario(rol, 5), doc(), [], [], [])


def test_sensible_solo_involucrados():
    d = doc(sensible=True)
    assert not r.puede_ver(usuario("Matriculador", 5), d, [], [], [])
    assert not r.puede_ver(usuario("Visualizador_Colegio", 5), d, [{"id_usuario": 6}], [], [])
    assert r.puede_ver(usuario("Matriculador", 10), d, [], [], [])  # redactor
    assert r.puede_ver(usuario("Matriculador", 5), d, [{"id_usuario": 5}], [], [])  # firmante
    assert r.puede_ver(usuario("Docente_Jefe", 5), d, [], [{"id_usuario": 5}], [])  # destinatario interno
    assert r.puede_ver(usuario("Docente_Jefe", 5), d, [], [], [{"id_usuario": 5, "rol": None, "revocado_en": None}])  # acceso
    assert r.puede_ver(usuario("Colegio", 1), d, [], [], [])  # Director/a


def test_acceso_revocado_no_cuenta():
    d = doc(sensible=True)
    assert not r.puede_ver(usuario("Docente_Jefe", 5), d, [], [], [{"id_usuario": 5, "rol": None, "revocado_en": "2027-01-01"}])


def test_nivel_central_no_ve_nada_por_defecto():
    for rol in ("UATP", "Planificacion_SLEP", "Visualizador_SLEP", "admin_slep"):
        assert not r.puede_ver(usuario(rol, 7, colegio=None), doc(), [], [], [])
        assert not r.puede_ver(usuario(rol, 7, colegio=None), doc(sensible=True), [], [], [])


def test_nivel_central_ve_lo_compartido_por_usuario_o_por_rol():
    u = usuario("UATP", 7, colegio=None)
    assert r.puede_ver(u, doc(), [], [], [{"id_usuario": 7, "rol": None, "revocado_en": None}])
    assert r.puede_ver(u, doc(), [], [], [{"id_usuario": None, "rol": "UATP", "revocado_en": None}])
    assert not r.puede_ver(u, doc(), [], [], [{"id_usuario": None, "rol": "Planificacion_SLEP", "revocado_en": None}])
    assert not r.puede_ver(u, doc(), [], [], [{"id_usuario": 7, "rol": None, "revocado_en": "2027-01-01"}])
    assert not r.puede_ver(u, doc(estado="borrador"), [], [], [{"id_usuario": 7, "rol": None, "revocado_en": None}])


def test_un_acceso_por_rol_no_sirve_a_un_rol_de_colegio():
    # el acceso por rol existe solo para el nivel central; un rol de colegio de otro colegio no entra por ahi
    assert not r.puede_ver(usuario("Matriculador", 5, colegio=99), doc(), [], [], [{"id_usuario": None, "rol": "Matriculador", "revocado_en": None}])


def test_puede_compartir():
    assert r.puede_compartir(usuario("Colegio", 1), doc(), [])
    assert r.puede_compartir(usuario("Matriculador", 5), doc(), [{"id_usuario": 5}])
    assert not r.puede_compartir(usuario("Matriculador", 5), doc(), [{"id_usuario": 6}])
    assert not r.puede_compartir(usuario("Colegio", 1, colegio=99), doc(), [])
    assert not r.puede_compartir(usuario("UATP", 7, colegio=None), doc(), [{"id_usuario": 7}])
    assert not r.puede_compartir(usuario("Colegio", 1), doc(estado="borrador"), [])


def test_rol_central_valido():
    assert r.rol_central_valido("UATP") and r.rol_central_valido("planificacion_slep")
    assert not r.rol_central_valido("Colegio") and not r.rol_central_valido("x")
