"""Identificadores fijos de la plantilla oficial del Mineduc (ceds-nds-v7_1_encryptedD3.db) y columnas de cada CSV.
Los ids vienen de las tablas Ref* y Role ya pobladas en la plantilla; no se exportan ni se redefinen."""

# --- Roles (tabla Role, ya poblada) ---
ROL_ESTUDIANTE = 6
ROL_APODERADO = 15

# --- Organizaciones ---
ORG_MINEDUC = 1                      # ya existe en la plantilla: nunca se emite una fila con este id
ORG_PRIMER_ID_PROPIO = 2
TIPO_ORG_K12SCHOOL = 10
TIPO_ORG_LEA = 11                    # sostenedor
TIPO_ORG_CURSO = 21
TIPO_ORG_MODALIDAD = 38
TIPO_ORG_JORNADA = 39
TIPO_ORG_NIVEL = 40
TIPO_ORG_RAMA = 41
TIPO_ORG_SECTOR = 42
TIPO_ORG_ESPECIALIDAD = 43
TIPO_ORG_TIPO_CURSO = 44
TIPO_ORG_CODIGO_ENSE = 45
TIPO_ORG_GRADO = 46
REL_ORG_INTERNA = 3                  # RefOrganizationRelationshipId = InternalOrganization
SISTEMA_ID_ORG_RBD = 48
TIPO_ID_ORG_MINEDUC = 17

# --- Identificadores de persona ---
ID_RUN = 51
ID_IPE = 52
ID_DOC_PAIS_ORIGEN = 53
ID_N_LISTA = 54                      # V2 (libro de clases): no se emite en V1
ID_N_MATRICULA = 55

# --- Estados de persona (PersonStatus) ---
EST_EXCEDENTE_SIN_SUBV = 24
EST_EN_PRACTICA = 26
EST_MATRICULA_DEFINITIVA = 27
EST_PROMOVIDO = 28
EST_PROVISORIA = 29
EST_RETIRADO_DEFINITIVO = 30
EST_CONVALIDACION_ESTUDIOS = 34
# --- Incidentes (entrega de documentos de retiro, fn2CB/fn1FC) ---
INCIDENTE_ENTREGA_DOCS_RETIRO = 33   # RefIncidentBehavior "Entrega de documentos retiro de un estudiante"
INCIDENTE_PERSONA_APODERADO = 43     # RefIncidentPersonType "Apoderado"
INCIDENTE_ROL_ENTREVISTADO = 5       # RefIncidentPersonRoleType "Entrevistado" (el apoderado)

# --- Relaciones entre personas ---
REL_PADRE = 8
REL_MADRE = 19
REL_OTRO = 23
REL_APODERADO = 31

# --- Otros catálogos ---
SEXO_MASCULINO = 1
SEXO_FEMENINO = 2
PAIS_CHILE_ISO = "CL"
LOC_ORG_MAILING, LOC_ORG_PHYSICAL, LOC_ORG_SHIPPING = 1, 2, 3
TEL_ORG_PRINCIPAL, TEL_ORG_ADMINISTRATIVO = 2, 3
EMAIL_PERSONAL, EMAIL_ORGANIZACIONAL = 1, 3
EMAIL_INSTITUCIONAL_ALUMNO = 3
TEL_PERSONA_CASA, TEL_PERSONA_MOVIL = 1, 3
LOC_PERSONA_ESTUDIANTE, LOC_PERSONA_PADRE, LOC_PERSONA_MADRE, LOC_PERSONA_APODERADO = 7, 9, 10, 11
INSCRIPCION_VIGENTE = 2              # RefEnrollmentStatusId = Currently enrolled

# Marcas de fecha por defecto
FECHA_CENTINELA_PENDIENTE = "1900-01-01"

# Columnas de cada CSV (subconjunto de las columnas de la tabla homónima de la plantilla; el test de contrato lo verifica)
COLUMNAS = {
    "Organization": ["OrganizationId", "Name", "RefOrganizationTypeId", "ShortName"],
    "OrganizationRelationship": ["OrganizationRelationshipId", "Parent_OrganizationId", "OrganizationId",
                                 "RefOrganizationRelationshipId"],
    "OrganizationIdentifier": ["OrganizationIdentifierId", "Identifier", "RefOrganizationIdentificationSystemId",
                               "OrganizationId", "RefOrganizationIdentifierTypeId"],
    "Location": ["LocationId"],
    "LocationAddress": ["LocationId", "StreetNumberAndName", "ApartmentRoomOrSuiteNumber", "BuildingSiteNumber", "City",
                        "RefStateId", "PostalCode", "CountyName", "RefCountyId", "RefCountryId", "Latitude", "Longitude"],
    "OrganizationLocation": ["OrganizationLocationId", "OrganizationId", "LocationId", "RefOrganizationLocationTypeId"],
    "OrganizationEmail": ["OrganizationEmailId", "OrganizationId", "ElectronicMailAddress", "RefEmailTypeId"],
    "OrganizationTelephone": ["OrganizationTelephoneId", "OrganizationId", "TelephoneNumber",
                              "PrimaryTelephoneNumberIndicator", "RefInstitutionTelephoneTypeId"],
    "OrganizationWebsite": ["OrganizationId", "Website"],
    "OrganizationCalendar": ["OrganizationCalendarId", "OrganizationId", "CalendarCode", "CalendarDescription",
                             "CalendarYear"],
    "Person": ["PersonId", "FirstName", "MiddleName", "LastName", "SecondLastName", "Birthdate", "RefSexId",
               "RefTribalAffiliationId"],
    "PersonIdentifier": ["PersonIdentifierId", "PersonId", "Identifier", "RefPersonIdentificationSystemId"],
    "PersonAddress": ["PersonAddressId", "PersonId", "RefPersonLocationTypeId", "StreetNumberAndName",
                      "ApartmentRoomOrSuiteNumber", "City", "RefStateId", "PostalCode", "AddressCountyName",
                      "RefCountyId", "RefCountryId"],
    "PersonTelephone": ["PersonTelephoneId", "PersonId", "TelephoneNumber", "PrimaryTelephoneNumberIndicator",
                        "RefPersonTelephoneNumberTypeId"],
    "PersonEmailAddress": ["PersonEmailAddressId", "PersonId", "EmailAddress", "RefEmailTypeId"],
    "PersonBirthplace": ["PersonId", "City", "RefStateId", "RefCountryId"],
    "OrganizationPersonRole": ["OrganizationPersonRoleId", "OrganizationId", "PersonId", "RoleId", "EntryDate", "ExitDate"],
    "PersonRelationship": ["PersonRelationshipId", "PersonId", "RelatedPersonId", "RefPersonRelationshipId",
                           "CustodialRelationshipIndicator", "ContactPriorityNumber", "LivesWithIndicator",
                           "PrimaryContactIndicator"],
    "PersonStatus": ["PersonStatusId", "PersonId", "RefPersonStatusTypeId", "StatusValue", "StatusStartDate",
                     "StatusEndDate", "docNumber", "Description", "fileScanBase64"],
    "PersonDegreeOrCertificate": ["PersonDegreeOrCertificateId", "PersonId", "DegreeOrCertificateTitleOrSubject",
                                  "RefDegreeOrCertificateTypeId"],
    "PersonHealth": ["PersonHealthId", "PersonId", "description"],
    "K12StudentEnrollment": ["OrganizationPersonRoleId", "RefEnrollmentStatusId", "FirstEntryDateIntoUSSchool"],
    # Documentos de respaldo (base64). PersonStatus.fileScanBase64 e IncidentPerson.fileScanBase64 apuntan a Document.documentId
    "Document": ["documentId", "fileScanBase64"],
    "Incident": ["IncidentId", "IncidentIdentifier", "IncidentDate", "RefIncidentBehaviorId", "OrganizationId"],
    "IncidentPerson": ["IncidentId", "PersonId", "RefIncidentPersonRoleTypeId", "RefIncidentPersonTypeId", "Date",
                       "fileScanBase64"],
}

# Orden de escritura (padres antes que hijos, solo por legibilidad: el contenedor lee todos los CSV a la vez)
ORDEN_TABLAS = list(COLUMNAS.keys())

# Columnas que son llaves foráneas de catálogos Ref*: columna -> tabla Ref (para el test de contrato)
FK_REF = {
    "RefOrganizationTypeId": "RefOrganizationType",
    "RefOrganizationRelationshipId": "RefOrganizationRelationship",
    "RefOrganizationIdentificationSystemId": "RefOrganizationIdentificationSystem",
    "RefOrganizationIdentifierTypeId": "RefOrganizationIdentifierType",
    "RefStateId": "RefState",
    "RefCountyId": "RefCounty",
    "RefCountryId": "RefCountry",
    "RefOrganizationLocationTypeId": "RefOrganizationLocationType",
    "RefEmailTypeId": "RefEmailType",
    "RefInstitutionTelephoneTypeId": "RefInstitutionTelephoneType",
    "RefSexId": "RefSex",
    "RefTribalAffiliationId": "RefTribalAffiliation",
    "RefPersonIdentificationSystemId": "RefPersonIdentificationSystem",
    "RefPersonLocationTypeId": "RefPersonLocationType",
    "RefPersonTelephoneNumberTypeId": "RefPersonTelephoneNumberType",
    "RefPersonRelationshipId": "RefPersonRelationship",
    "RefPersonStatusTypeId": "RefPersonStatusType",
    "RefDegreeOrCertificateTypeId": "RefDegreeOrCertificateType",
    "RefEnrollmentStatusId": "RefEnrollmentStatus",
    "RefIncidentBehaviorId": "RefIncidentBehavior",
    "RefIncidentPersonRoleTypeId": "RefIncidentPersonRoleType",
    "RefIncidentPersonTypeId": "RefIncidentPersonType",
}
