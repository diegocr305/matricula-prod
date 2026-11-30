"""Jerarquía de Organization (sin BD)."""
from ede_export import constantes as K
from ede_export import datos_establecimiento as de
from ede_export.jerarquia import Ids, construir
from ede_export.referencias import lista_oficial


def _datos():
    d, faltan, _, _ = de.resolver({}, relleno=True)
    assert not faltan
    return d


def _construir(cursos):
    tablas, ids = {}, Ids()
    c2o, id_col, omit = construir(tablas, ids, "1520", "LICEO DE PRUEBA (1520)", 2026, cursos, _datos())
    return tablas, c2o, id_col, omit


def test_ids_de_organization_parten_en_2_y_no_usan_mineduc():
    tablas, _, _, _ = _construir([(310, 1, "A")])
    ids = [o["OrganizationId"] for o in tablas["Organization"]]
    assert ids[0] == 2 and K.ORG_MINEDUC not in ids and len(set(ids)) == len(ids)


def test_cadena_completa_hasta_el_curso():
    tablas, c2o, id_col, _ = _construir([(310, 1, "A")])
    tipos = {o["OrganizationId"]: o["RefOrganizationTypeId"] for o in tablas["Organization"]}
    padre = {r["OrganizationId"]: r["Parent_OrganizationId"] for r in tablas["OrganizationRelationship"]}
    cadena, nodo = [], c2o[(310, 1, "A")]
    while nodo in padre:
        cadena.append(tipos.get(nodo, "mineduc"))
        nodo = padre[nodo]
    assert nodo == K.ORG_MINEDUC
    assert cadena == [21, 46, 45, 44, 43, 42, 41, 40, 39, 38, 10, 11]


def test_nombres_de_nodos_existen_en_listas_oficiales():
    tablas, _, _, _ = _construir([(110, 8, "B"), (310, 2, "C"), (810, 1, "A")])
    por_tipo = {}
    for o in tablas["Organization"]:
        por_tipo.setdefault(o["RefOrganizationTypeId"], set()).add(o["Name"])
    asegurar = {38: "modalidadesList", 39: "jornadasList", 40: "nivelList", 41: "ramaList", 42: "sectorList",
                43: "especialidadList", 44: "tipoCursoList", 45: "codigoEnseList", 46: "gradoList"}
    for tipo, lista in asegurar.items():
        assert por_tipo[tipo] <= set(lista_oficial(lista)), (tipo, por_tipo[tipo])
    assert all(len(n) <= 2 and n.isalpha() for n in por_tipo[21])


def test_un_nodo_por_camino_sin_duplicar():
    tablas, c2o, _, _ = _construir([(310, 1, "A"), (310, 1, "B"), (310, 2, "A")])
    assert len(set(c2o.values())) == 3
    nombres_nivel = [o for o in tablas["Organization"] if o["RefOrganizationTypeId"] == 40]
    assert len(nombres_nivel) == 1  # un solo nivel compartido por los 3 cursos
    assert sum(1 for o in tablas["Organization"] if o["RefOrganizationTypeId"] == 46) == 2


def test_colegio_con_rbd_y_nombre_sin_sufijo():
    tablas, _, id_col, _ = _construir([(310, 1, "A")])
    col = next(o for o in tablas["Organization"] if o["OrganizationId"] == id_col)
    assert col["Name"] == "LICEO DE PRUEBA" and col["ShortName"] == "RBD01520" and col["RefOrganizationTypeId"] == 10
    ident = tablas["OrganizationIdentifier"][0]
    assert ident["Identifier"] == "RBD01520" and ident["RefOrganizationIdentificationSystemId"] == 48
    assert ident["RefOrganizationIdentifierTypeId"] == 17


def test_datos_del_local_completos_para_fn3dd_y_fn3c3():
    tablas, c2o, id_col, _ = _construir([(310, 1, "A")])
    tipos_col = {l["RefOrganizationLocationTypeId"] for l in tablas["OrganizationLocation"] if l["OrganizationId"] == id_col}
    assert tipos_col == {1, 2, 3}
    curso = c2o[(310, 1, "A")]
    assert any(l["OrganizationId"] == curso and l["RefOrganizationLocationTypeId"] == 2 for l in tablas["OrganizationLocation"])
    assert {t["RefInstitutionTelephoneTypeId"] for t in tablas["OrganizationTelephone"]} == {2, 3}
    assert tablas["OrganizationEmail"][0]["RefEmailTypeId"] == 3
    assert len(tablas["OrganizationWebsite"]) == 1 and len(tablas["OrganizationCalendar"]) == 1
    la = tablas["LocationAddress"][0]
    assert all(la[k] for k in ("StreetNumberAndName", "ApartmentRoomOrSuiteNumber", "BuildingSiteNumber", "City", "RefStateId",
                               "PostalCode", "RefCountyId", "RefCountryId", "Latitude", "Longitude"))
    assert len(la["StreetNumberAndName"]) <= 40


def test_curso_fuera_de_lista_oficial_se_omite_y_se_cuenta():
    tablas, c2o, _, omit = _construir([(218, 1, "A"), (310, 1, "A")])
    assert (218, 1, "A") not in c2o and omit["curso_fuera_de_lista_oficial"] == 1


def test_faltantes_sin_relleno():
    d, faltan, rell, inval = de.resolver({"jornada": "Sin información", "telefono_principal": "123"}, relleno=False)
    assert "jornada" in inval and "telefono_principal" in inval
    assert "direccion.calle" in faltan and "correo" in faltan and not rell
