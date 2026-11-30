"""Jerarquía de Organization exigida por la vista jerarquiasList del validador:
Mineduc(1) -> sostenedor -> K12School(RBD) -> Modalidad -> Jornada -> Nivel -> Rama -> Sector -> Especialidad
-> TipoCurso -> CódigoEnseñanza -> Grado -> Curso. Un nodo por camino (no es un DAG). Funciones puras."""
from collections import Counter

from . import constantes as K
from .referencias import comuna_por_nombre, region_de_comuna
from .transformaciones import id_pais_chile, ruta_oficial_curso

SIN_INFORMACION = "000:Sin Información"
TIPO_CURSO_SIMPLE = "01:Simple"


class Ids:
    """Secuencias por tabla, determinísticas. Organization parte en 2 (el 1 es Mineduc, ya en la plantilla)."""

    def __init__(self):
        self._n = {"Organization": K.ORG_PRIMER_ID_PROPIO - 1}

    def sig(self, tabla):
        self._n[tabla] = self._n.get(tabla, 0) + 1
        return self._n[tabla]


def _anexar(tablas, tabla, fila):
    tablas.setdefault(tabla, []).append(fila)


def _direccion_local(d):
    comuna = comuna_por_nombre(d["direccion.comuna"])
    region = region_de_comuna(comuna)
    return {
        "StreetNumberAndName": f"{d['direccion.calle']} {d['direccion.numero']}"[:40],
        "ApartmentRoomOrSuiteNumber": d["direccion.depto"][:30],
        "BuildingSiteNumber": d["direccion.edificio"][:30],
        "City": d["direccion.ciudad"][:30],
        "RefStateId": region["id"] if region else None,
        "PostalCode": d["direccion.codigo_postal"][:17],
        "CountyName": comuna["description"][:30],
        "RefCountyId": comuna["id"],
        "RefCountryId": id_pais_chile(),
        "Latitude": d["direccion.latitud"][:20],
        "Longitude": d["direccion.longitud"][:20],
    }


def construir(tablas, ids, rbd, nombre_colegio, anio, cursos, datos):
    """Agrega a `tablas` toda la jerarquía y los datos del local. `cursos` = iterable de (cod_ense, grado, letra);
    `datos` = plano ya resuelto de datos_establecimiento.resolver. Devuelve (curso_a_org, id_colegio, omitidos)."""
    omitidos = Counter()
    org = lambda nombre, tipo, corto=None: _crear_org(tablas, ids, nombre, tipo, corto)

    id_sost = org(datos["sostenedor"][:128], K.TIPO_ORG_LEA)
    _relacion(tablas, ids, K.ORG_MINEDUC, id_sost)
    cuerpo = "".join(c for c in str(rbd).split("-")[0] if c.isdigit())
    ident = f"RBD{int(cuerpo):05d}"
    nombre = nombre_colegio
    sufijo = f" ({cuerpo})"
    if nombre.endswith(sufijo):
        nombre = nombre[: -len(sufijo)]
    id_col = org(nombre.strip()[:128], K.TIPO_ORG_K12SCHOOL, ident)
    _relacion(tablas, ids, id_sost, id_col)
    _anexar(tablas, "OrganizationIdentifier", {
        "OrganizationIdentifierId": ids.sig("OrganizationIdentifier"), "Identifier": ident,
        "RefOrganizationIdentificationSystemId": K.SISTEMA_ID_ORG_RBD, "OrganizationId": id_col,
        "RefOrganizationIdentifierTypeId": K.TIPO_ID_ORG_MINEDUC})

    # datos del local: un solo Location compartido por el colegio y sus cursos
    id_loc = ids.sig("Location")
    _anexar(tablas, "Location", {"LocationId": id_loc})
    _anexar(tablas, "LocationAddress", {"LocationId": id_loc, **_direccion_local(datos)})
    for tipo in (K.LOC_ORG_MAILING, K.LOC_ORG_PHYSICAL, K.LOC_ORG_SHIPPING):
        _org_location(tablas, ids, id_col, id_loc, tipo)
    _anexar(tablas, "OrganizationEmail", {"OrganizationEmailId": ids.sig("OrganizationEmail"), "OrganizationId": id_col,
                                          "ElectronicMailAddress": datos["correo"], "RefEmailTypeId": K.EMAIL_ORGANIZACIONAL})
    for clave, tipo in (("telefono_principal", K.TEL_ORG_PRINCIPAL), ("telefono_administrativo", K.TEL_ORG_ADMINISTRATIVO)):
        _anexar(tablas, "OrganizationTelephone", {
            "OrganizationTelephoneId": ids.sig("OrganizationTelephone"), "OrganizationId": id_col,
            "TelephoneNumber": datos[clave], "PrimaryTelephoneNumberIndicator": 1 if tipo == K.TEL_ORG_PRINCIPAL else 0,
            "RefInstitutionTelephoneTypeId": tipo})
    _anexar(tablas, "OrganizationWebsite", {"OrganizationId": id_col, "Website": datos["sitio_web"][:300]})
    _anexar(tablas, "OrganizationCalendar", {
        "OrganizationCalendarId": ids.sig("OrganizationCalendar"), "OrganizationId": id_col, "CalendarCode": str(anio),
        "CalendarDescription": f"Año escolar {anio}", "CalendarYear": str(anio)})

    # nodos intermedios: un nodo por camino (clave = tupla de nombres desde la modalidad)
    nodos = {}

    def nodo(camino, nombre, tipo, padre):
        if camino not in nodos:
            nodos[camino] = org(nombre, tipo)
            _relacion(tablas, ids, padre, nodos[camino])
        return nodos[camino]

    curso_a_org = {}
    for cod, grado, letra in sorted(set(cursos), key=lambda c: tuple(str(x) for x in c)):
        ruta = ruta_oficial_curso(cod, grado, letra)
        if ruta is None:
            omitidos["curso_fuera_de_lista_oficial"] += 1
            continue
        c = (ruta["modalidad"],)
        p = nodo(c, ruta["modalidad"], K.TIPO_ORG_MODALIDAD, id_col)
        for nombre_n, tipo in ((datos["jornada"], K.TIPO_ORG_JORNADA), (ruta["nivel"], K.TIPO_ORG_NIVEL),
                               (SIN_INFORMACION, K.TIPO_ORG_RAMA), (SIN_INFORMACION, K.TIPO_ORG_SECTOR),
                               (SIN_INFORMACION, K.TIPO_ORG_ESPECIALIDAD), (TIPO_CURSO_SIMPLE, K.TIPO_ORG_TIPO_CURSO),
                               (ruta["codigo"], K.TIPO_ORG_CODIGO_ENSE), (ruta["grado"], K.TIPO_ORG_GRADO),
                               (ruta["letra"], K.TIPO_ORG_CURSO)):
            c = c + ((tipo, nombre_n),)
            p = nodo(c, nombre_n, tipo, p)
        _org_location(tablas, ids, p, id_loc, K.LOC_ORG_PHYSICAL)
        curso_a_org[(cod, grado, letra)] = p
    return curso_a_org, id_col, omitidos


def _crear_org(tablas, ids, nombre, tipo, corto=None):
    oid = ids.sig("Organization")
    _anexar(tablas, "Organization", {"OrganizationId": oid, "Name": nombre, "RefOrganizationTypeId": tipo,
                                     "ShortName": corto})
    return oid


def _relacion(tablas, ids, padre, hijo):
    _anexar(tablas, "OrganizationRelationship", {
        "OrganizationRelationshipId": ids.sig("OrganizationRelationship"), "Parent_OrganizationId": padre,
        "OrganizationId": hijo, "RefOrganizationRelationshipId": K.REL_ORG_INTERNA})


def _org_location(tablas, ids, org_id, loc_id, tipo):
    _anexar(tablas, "OrganizationLocation", {
        "OrganizationLocationId": ids.sig("OrganizationLocation"), "OrganizationId": org_id, "LocationId": loc_id,
        "RefOrganizationLocationTypeId": tipo})
