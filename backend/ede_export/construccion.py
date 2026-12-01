"""Arma las tablas CEDS (dict tabla -> lista de filas) a partir de lo leído del RGM. Función pura: no toca BD ni disco.

Entrada `lectura`:
  rbd, nombre_colegio, anio,
  matriculas: lista de dict (columnas de matricula + estudiante, ver lectura_rgm.py),
  apoderados: {id_apoderado: dict}, salud: {id_estudiante: dict}, con_previa: set(id_estudiante)
Salida: (tablas, informe) donde `informe` solo contiene conteos (nunca datos personales)."""
import re
from collections import Counter

from . import constantes as K
from . import documentos as D
from .jerarquia import Ids, construir as construir_jerarquia
from .referencias import normalizar_texto
from .transformaciones import (comuna_a_ref, es_retirada, estado_matricula_ede, id_pais_chile, nivel_educacional_a_grado,
                               pais_a_ref, pueblo_a_etnia_id, separar_nombres, sexo_a_ref)
from .validaciones import (fecha_corta, fecha_larga_zona, formatear_run, normalizar_telefono_e164, validar_email,
                           validar_ipe, validar_run)

CP_RELLENO = "0000000"


def _txt(v, n=None):
    """Texto limpio de una línea o None."""
    if v is None:
        return None
    t = " ".join(str(v).split())
    if not t:
        return None
    return t[:n] if n else t


def _categoria_relacion(texto):
    """Texto libre de apoderado.relacion_estudiante -> 'padre' | 'madre' | None."""
    t = normalizar_texto(texto)
    if t in ("padre", "papa"):
        return "padre"
    if t in ("madre", "mama"):
        return "madre"
    return None


def _vive_con(vive_con, categoria, es_titular):
    """LivesWithIndicator (mejor esfuerzo): 1/0 o None si el RGM no informa."""
    t = normalizar_texto(vive_con)
    if not t:
        return None
    if t == "ambos padres":
        return 1 if categoria in ("padre", "madre") else None
    if t == "madre":
        return 1 if categoria == "madre" else (0 if categoria == "padre" else None)
    if t == "padre":
        return 1 if categoria == "padre" else (0 if categoria == "madre" else None)
    if t in ("tutor legal", "abuelos", "otro familiar"):
        return 1 if es_titular and categoria is None else None
    return None


def _direccion(calle, numero, sector, domicilio, comuna_txt, relleno, cont, quien):
    """Fila base de PersonAddress (sin PersonId/tipo) o None si no hay dirección. Cuenta motivos en `cont`."""
    via = None
    if _txt(calle):
        via = _txt(f"{_txt(calle)} {_txt(numero) or ''}", 100)
    elif _txt(domicilio):
        via = _txt(domicilio, 100)
    if not via:
        cont[f"{quien}_sin_direccion"] += 1
        return None
    cid, sid, nombre = comuna_a_ref(comuna_txt)
    if cid is None:
        cont[f"{quien}_comuna_sin_resolver"] += 1
    depto = (_txt(sector, 30) or "S/N") if relleno else None
    return {"StreetNumberAndName": via, "ApartmentRoomOrSuiteNumber": depto, "City": nombre and nombre[:30],
            "RefStateId": sid, "PostalCode": CP_RELLENO if relleno else None,
            "AddressCountyName": nombre and nombre[:30], "RefCountyId": cid, "RefCountryId": id_pais_chile()}


def _identificadores_persona(valor_run, doc_extranjero, cont, quien):
    """-> lista de (sistema, identificador). RUN/IPE inválidos y 'PEND-*' se omiten y se cuentan."""
    ids = []
    v = _txt(valor_run)
    if v and not v.upper().startswith("PEND"):
        if validar_run(v):
            ids.append((K.ID_RUN, formatear_run(v)))
        elif validar_ipe(v):
            ids.append((K.ID_IPE, formatear_run(v)))
        else:
            cont[f"{quien}_run_invalido"] += 1
    elif v:
        cont[f"{quien}_run_pendiente"] += 1
    else:
        cont[f"{quien}_sin_run"] += 1
    d = _txt(doc_extranjero, 40)
    if d:
        ids.append((K.ID_DOC_PAIS_ORIGEN, d))
    return ids


def _adulto_completo(a, relleno_na=True):
    """Para --diagnostico-solo-completos: nombre, apellidos, dirección resoluble, teléfono y correo válidos."""
    if not (_txt(a.get("nombres")) and _txt(a.get("apellido_paterno")) and _txt(a.get("apellido_materno"))):
        return False
    if not (_txt(a.get("calle")) or _txt(a.get("domicilio"))):
        return False
    if comuna_a_ref(a.get("comuna"))[0] is None:
        return False
    return normalizar_telefono_e164(a.get("telefono")) is not None and validar_email(_txt(a.get("correo_electronico")))


def _matricula_completa(m, apoderados):
    ids = _identificadores_persona(m.get("run_ipe"), None, Counter(), "x")
    if not ids or not (_txt(m.get("nombres")) and _txt(m.get("apellido_paterno")) and _txt(m.get("apellido_materno"))):
        return False
    if sexo_a_ref(m.get("sexo")) is None or m.get("fecha_nacimiento") is None:
        return False
    if fecha_corta(m.get("fecha_nacimiento")) == K.FECHA_CENTINELA_PENDIENTE:
        return False
    if not _correlativo_ok(m.get("numero_correlativo")):
        return False
    if not (_txt(m.get("calle")) or _txt(m.get("domicilio"))) or comuna_a_ref(m.get("comuna"))[0] is None:
        return False
    tit = apoderados.get(m.get("id_apoderado_principal"))
    return bool(tit) and _adulto_completo(tit)


def _correlativo_ok(n):
    return n is not None and re.fullmatch(r"\d{1,4}", str(n)) is not None


def construir_tablas(lectura, datos_local, *, incluir_salud=False, relleno=False, solo_completos=False):
    """Devuelve (tablas, informe). `datos_local` = plano resuelto (datos_establecimiento.resolver)."""
    cont = Counter()
    tablas = {}
    ids = Ids()
    anio = lectura["anio"]
    apoderados = lectura["apoderados"]
    salud = lectura.get("salud", {})
    con_previa = lectura.get("con_previa", set())

    # una matrícula por alumno: la más reciente del año (el curso final si hubo cambio de curso)
    por_alumno = {}
    for m in sorted(lectura["matriculas"], key=lambda r: r["id_matricula"]):
        if m["id_estudiante"] in por_alumno:
            cont["matriculas_previas_del_anio_descartadas"] += 1
        por_alumno[m["id_estudiante"]] = m
    matriculas = list(por_alumno.values())

    if solo_completos:
        antes = len(matriculas)
        matriculas = [m for m in matriculas if _matricula_completa(m, apoderados)]
        cont["excluidas_por_diagnostico_solo_completos"] += antes - len(matriculas)

    cursos = {(m["cod_tipo_ensenanza"], m["cod_grado"], m["letra_curso"]) for m in matriculas}
    curso_a_org, id_colegio, omit = construir_jerarquia(tablas, ids, lectura["rbd"], lectura["nombre_colegio"], anio,
                                                         cursos, datos_local)
    cont.update(omit)

    # documentos de respaldo por alumno (ya descargados en base64 por documentos.cargar_contenidos); sin ellos no hay tablas
    docs_por_alumno = {}
    for d in lectura.get("documentos") or []:
        docs_por_alumno.setdefault(d["id_estudiante"], []).append(d)
    ids_document = {}  # id(doc) -> documentId (un Document por archivo aunque lo referencien varias filas)

    def id_document(d):
        if id(d) not in ids_document:
            ids_document[id(d)] = ids.sig("Document")
            _anexar(tablas, "Document", {"documentId": ids_document[id(d)], "fileScanBase64": d["base64"]})
        return ids_document[id(d)]

    adultos = {}  # clave de identidad -> PersonId (un adulto = una persona aunque tenga varios alumnos)

    def crear_adulto(a, tipo_loc, fecha_ingreso):
        ident = _identificadores_persona(a.get("rut_pasaporte"), a.get("documento_extranjero"), cont, "adulto")
        run = next((i for s, i in ident if s in (K.ID_RUN, K.ID_IPE)), None)
        doc = next((i for s, i in ident if s == K.ID_DOC_PAIS_ORIGEN), None)
        clave = run or (f"DOC:{doc}" if doc else f"APO:{a['id_apoderado']}")
        if clave in adultos:
            return adultos[clave]
        if not _txt(a.get("apellido_paterno")) or not _txt(a.get("nombres")):
            cont["adulto_sin_nombre_o_apellido"] += 1
            adultos[clave] = None
            return None
        pid = ids.sig("Person")
        adultos[clave] = pid
        n1, n2 = separar_nombres(a["nombres"])
        _anexar(tablas, "Person", {"PersonId": pid, "FirstName": _txt(n1, 35), "MiddleName": _txt(n2, 35),
                                   "LastName": _txt(a["apellido_paterno"], 35),
                                   "SecondLastName": _txt(a.get("apellido_materno"), 35)})
        for sistema, valor in ident:
            _anexar(tablas, "PersonIdentifier", {"PersonIdentifierId": ids.sig("PersonIdentifier"), "PersonId": pid,
                                                 "Identifier": valor, "RefPersonIdentificationSystemId": sistema})
        dire = _direccion(a.get("calle"), a.get("numero"), a.get("sector"), a.get("domicilio"), a.get("comuna"),
                          relleno, cont, "adulto")
        if dire:
            _anexar(tablas, "PersonAddress", {"PersonAddressId": ids.sig("PersonAddress"), "PersonId": pid,
                                              "RefPersonLocationTypeId": tipo_loc, **dire})
        tel = normalizar_telefono_e164(a.get("telefono"))
        if tel:
            _anexar(tablas, "PersonTelephone", {
                "PersonTelephoneId": ids.sig("PersonTelephone"), "PersonId": pid, "TelephoneNumber": tel,
                "PrimaryTelephoneNumberIndicator": 1,
                "RefPersonTelephoneNumberTypeId": K.TEL_PERSONA_MOVIL if tel.startswith("+569") else K.TEL_PERSONA_CASA})
        elif _txt(a.get("telefono")):
            cont["adulto_telefono_descartado"] += 1
        else:
            cont["adulto_sin_telefono"] += 1
        # Teléfono fijo (casa/oficina) como segundo número, no principal.
        fijo = normalizar_telefono_e164(a.get("telefono_fijo"))
        if fijo and fijo != tel:
            _anexar(tablas, "PersonTelephone", {
                "PersonTelephoneId": ids.sig("PersonTelephone"), "PersonId": pid, "TelephoneNumber": fijo,
                "PrimaryTelephoneNumberIndicator": 0 if tel else 1, "RefPersonTelephoneNumberTypeId": K.TEL_PERSONA_CASA})
        mail = _txt(a.get("correo_electronico"))
        if mail and validar_email(mail):
            _anexar(tablas, "PersonEmailAddress", {"PersonEmailAddressId": ids.sig("PersonEmailAddress"),
                                                   "PersonId": pid, "EmailAddress": mail, "RefEmailTypeId": K.EMAIL_PERSONAL})
        elif mail:
            cont["adulto_correo_invalido"] += 1
        else:
            cont["adulto_sin_correo"] += 1
        grado = nivel_educacional_a_grado(a.get("nivel_educacional"))
        if grado:
            _anexar(tablas, "PersonDegreeOrCertificate", {
                "PersonDegreeOrCertificateId": ids.sig("PersonDegreeOrCertificate"), "PersonId": pid,
                "DegreeOrCertificateTitleOrSubject": grado[1], "RefDegreeOrCertificateTypeId": grado[0]})
        _anexar(tablas, "OrganizationPersonRole", {
            "OrganizationPersonRoleId": ids.sig("OrganizationPersonRole"), "OrganizationId": id_colegio, "PersonId": pid,
            "RoleId": K.ROL_APODERADO, "EntryDate": fecha_ingreso, "ExitDate": None})
        return pid

    for m in sorted(matriculas, key=lambda r: r["id_matricula"]):
        org_curso = curso_a_org.get((m["cod_tipo_ensenanza"], m["cod_grado"], m["letra_curso"]))
        if org_curso is None:
            cont["matricula_omitida_curso_no_mapeable"] += 1
            continue
        if m.get("fecha_matricula") is None:
            cont["matricula_omitida_sin_fecha"] += 1
            continue
        if not _txt(m.get("apellido_paterno")) or not _txt(m.get("nombres")):
            cont["matricula_omitida_alumno_sin_nombre_o_apellido"] += 1
            continue
        pid = ids.sig("Person")
        n1, n2 = separar_nombres(m["nombres"])
        nac = fecha_corta(m.get("fecha_nacimiento"))
        if nac == K.FECHA_CENTINELA_PENDIENTE:
            nac = None
            cont["alumno_fecha_nacimiento_pendiente"] += 1
        elif nac is None:
            cont["alumno_sin_fecha_nacimiento"] += 1
        sexo = sexo_a_ref(m.get("sexo"))
        if sexo is None:
            cont["alumno_sexo_sin_resolver"] += 1
        _anexar(tablas, "Person", {
            "PersonId": pid, "FirstName": _txt(n1, 35), "MiddleName": _txt(n2, 35),
            "LastName": _txt(m["apellido_paterno"], 35), "SecondLastName": _txt(m.get("apellido_materno"), 35),
            "Birthdate": nac, "RefSexId": sexo, "RefTribalAffiliationId": pueblo_a_etnia_id(m.get("pueblo_originario"))})
        for sistema, valor in _identificadores_persona(m.get("run_ipe"), m.get("documento_extranjero"), cont, "alumno"):
            _anexar(tablas, "PersonIdentifier", {"PersonIdentifierId": ids.sig("PersonIdentifier"), "PersonId": pid,
                                                 "Identifier": valor, "RefPersonIdentificationSystemId": sistema})
        corr = m.get("numero_correlativo")
        if _correlativo_ok(corr):
            _anexar(tablas, "PersonIdentifier", {"PersonIdentifierId": ids.sig("PersonIdentifier"), "PersonId": pid,
                                                 "Identifier": str(int(corr)), "RefPersonIdentificationSystemId": K.ID_N_MATRICULA})
        else:
            cont["alumno_sin_correlativo_valido"] += 1
        dire = _direccion(m.get("calle"), m.get("numero"), m.get("sector"), m.get("domicilio"), m.get("comuna"),
                          relleno, cont, "alumno")
        if dire:
            _anexar(tablas, "PersonAddress", {"PersonAddressId": ids.sig("PersonAddress"), "PersonId": pid,
                                              "RefPersonLocationTypeId": K.LOC_PERSONA_ESTUDIANTE, **dire})
        for campo, tipo in (("correo_personal", K.EMAIL_PERSONAL), ("correo_institucional", K.EMAIL_INSTITUCIONAL_ALUMNO)):
            mail = _txt(m.get(campo))
            if mail and validar_email(mail):
                _anexar(tablas, "PersonEmailAddress", {"PersonEmailAddressId": ids.sig("PersonEmailAddress"),
                                                       "PersonId": pid, "EmailAddress": mail, "RefEmailTypeId": tipo})
            elif mail:
                cont["alumno_correo_invalido"] += 1
        pais = pais_a_ref(m.get("nacionalidad"), m.get("pais_origen"))
        if pais:
            _anexar(tablas, "PersonBirthplace", {"PersonId": pid, "City": _txt(m.get("ciudad_nacimiento"), 30),
                                                 "RefStateId": None, "RefCountryId": pais})
        else:
            cont["alumno_sin_pais_nacimiento"] += 1

        f_larga = fecha_larga_zona(m["fecha_matricula"])
        retirada = es_retirada(m.get("estado"), m.get("fecha_retiro"))
        if retirada and m.get("fecha_retiro") is None:
            cont["retiro_sin_fecha"] += 1
        id_opr = ids.sig("OrganizationPersonRole")
        _anexar(tablas, "OrganizationPersonRole", {
            "OrganizationPersonRoleId": id_opr, "OrganizationId": org_curso, "PersonId": pid, "RoleId": K.ROL_ESTUDIANTE,
            "EntryDate": f_larga, "ExitDate": fecha_larga_zona(m.get("fecha_retiro"))})
        if not retirada:
            _anexar(tablas, "K12StudentEnrollment", {
                "OrganizationPersonRoleId": id_opr, "RefEnrollmentStatusId": K.INSCRIPCION_VIGENTE,
                "FirstEntryDateIntoUSSchool": f_larga})

        def estado(tipo, ini, fin, doc=None, desc=None, archivo=None):
            _anexar(tablas, "PersonStatus", {
                "PersonStatusId": ids.sig("PersonStatus"), "PersonId": pid, "RefPersonStatusTypeId": tipo, "StatusValue": 1,
                "StatusStartDate": fecha_corta(ini), "StatusEndDate": fecha_corta(fin), "docNumber": doc, "Description": desc,
                "fileScanBase64": id_document(archivo) if archivo else None})

        elegidos, c_doc = D.planificar(docs_por_alumno.get(m["id_estudiante"], []))
        cont.update(c_doc)
        usados = set()  # destinos de documento efectivamente incrustados para este alumno

        est = estado_matricula_ede(m.get("tipo_matricula"), m["id_estudiante"] in con_previa)
        # el certificado de promoción/traslado respalda el alta: solo se cuelga del estado 27 (matrícula definitiva)
        arch_alta = elegidos.get(D.DESTINO_ALTA) if est == K.EST_MATRICULA_DEFINITIVA else None
        if arch_alta:
            usados.add(D.DESTINO_ALTA)
        estado(est, m["fecha_matricula"], m.get("fecha_retiro"), archivo=arch_alta)
        arch_baja = elegidos.get(D.DESTINO_BAJA) if retirada else None
        if retirada:
            if arch_baja:
                usados.add(D.DESTINO_BAJA)
            estado(K.EST_RETIRADO_DEFINITIVO, m.get("fecha_retiro"), m.get("fecha_retiro"), desc=_txt(m.get("motivo_retiro")),
                   archivo=arch_baja)
        if m.get("es_excedente"):
            num = re.sub(r"\D", "", str(m.get("numero_resolucion_excedente") or ""))
            arch_res = elegidos.get(D.DESTINO_RESOLUCION)
            if arch_res:
                usados.add(D.DESTINO_RESOLUCION)
            estado(K.EST_EXCEDENTE_SIN_SUBV, m.get("fecha_resolucion_excedente") or m["fecha_matricula"], None,
                   doc=int(num) if num and len(num) <= 9 else None,
                   desc=None if num and len(num) <= 9 else _txt(m.get("numero_resolucion_excedente")), archivo=arch_res)
            cont["alumno_excedente_sin_distincion_subvencion"] += 1
        arch_conv = elegidos.get(D.DESTINO_CONVALIDACION)
        if arch_conv:
            usados.add(D.DESTINO_CONVALIDACION)
            # fn28B exige docNumber (entero) y Description no vacíos: docNumber = id del documento en el RGM (o correlativo
            # de la matrícula si viene de una columna legacy sin id); Description = observación o texto fijo
            estado(K.EST_CONVALIDACION_ESTUDIOS, arch_conv.get("fecha_documento") or m["fecha_matricula"], None,
                   doc=arch_conv.get("id_documento") or m["id_matricula"],
                   desc=_txt(arch_conv.get("observacion"), 200) or "Convalidación de estudios", archivo=arch_conv)
        for destino in elegidos.keys() - usados:
            cont[f"documento_{destino}_no_incrustado_sin_estado_destino"] += 1
        if m.get("es_alumno_practica"):
            estado(K.EST_EN_PRACTICA, m["fecha_matricula"], m.get("fecha_retiro"))

        if incluir_salud and salud.get(m["id_estudiante"]):
            desc = _texto_salud(salud[m["id_estudiante"]])
            if desc:
                _anexar(tablas, "PersonHealth", {"PersonHealthId": ids.sig("PersonHealth"), "PersonId": pid,
                                                 "description": desc})

        # adultos: titular -> 31; padre/madre -> 8/19 (si no son el titular); suplente -> 23 (prioridad 2)
        id_tit = m.get("id_apoderado_principal")
        roles = [(id_tit, K.REL_APODERADO, K.LOC_PERSONA_APODERADO, 1)]
        for campo, rel, loc in (("id_padre", K.REL_PADRE, K.LOC_PERSONA_PADRE), ("id_madre", K.REL_MADRE, K.LOC_PERSONA_MADRE)):
            if m.get(campo) and m[campo] != id_tit:
                roles.append((m[campo], rel, loc, None))
        if m.get("id_apoderado_suplente") and m["id_apoderado_suplente"] != id_tit:
            roles.append((m["id_apoderado_suplente"], K.REL_OTRO, K.LOC_PERSONA_APODERADO, 2))
        tiene_31 = False
        pid_titular = None
        vistos = set()
        for id_ap, rel, loc, prioridad in roles:
            a = apoderados.get(id_ap) if id_ap else None
            if a is None:
                if rel == K.REL_APODERADO:
                    cont["alumno_sin_apoderado_titular"] += 1
                continue
            pa = crear_adulto(a, loc, f_larga)
            if pa is None or pa in vistos:
                continue  # un adulto aparece una sola vez por alumno (el titular, que va primero, manda)
            vistos.add(pa)
            _anexar(tablas, "PersonRelationship", {
                "PersonRelationshipId": ids.sig("PersonRelationship"), "PersonId": pa, "RelatedPersonId": pid,
                "RefPersonRelationshipId": rel, "CustodialRelationshipIndicator": 1 if rel == K.REL_APODERADO else None,
                "ContactPriorityNumber": prioridad,
                "LivesWithIndicator": _vive_con(m.get("vive_con"), _categoria_relacion(a.get("relacion_estudiante")),
                                                rel == K.REL_APODERADO),
                "PrimaryContactIndicator": 1 if rel == K.REL_APODERADO else 0})
            tiene_31 = tiene_31 or rel == K.REL_APODERADO
            if rel == K.REL_APODERADO:
                pid_titular = pa
        if not tiene_31:
            cont["alumno_sin_relacion_apoderado_31"] += 1
        if arch_baja:
            # fn2CB/fn1FC: el apoderado titular debe figurar en un incidente de entrega de documentos de retiro con fecha y
            # documento. Se usa la declaración de baja firmada (la que presenta el requirente) como ese documento.
            if pid_titular is None:
                cont["documento_baja_sin_apoderado_titular_para_incidente"] += 1
            else:
                id_inc = ids.sig("Incident")
                f_inc = fecha_larga_zona(arch_baja.get("fecha_documento") or m.get("fecha_retiro") or m["fecha_matricula"])
                _anexar(tablas, "Incident", {
                    "IncidentId": id_inc, "IncidentIdentifier": f"RETIRO-{id_inc}", "IncidentDate": f_inc,
                    "RefIncidentBehaviorId": K.INCIDENTE_ENTREGA_DOCS_RETIRO, "OrganizationId": id_colegio})
                _anexar(tablas, "IncidentPerson", {
                    "IncidentId": id_inc, "PersonId": pid_titular, "RefIncidentPersonRoleTypeId": K.INCIDENTE_ROL_ENTREVISTADO,
                    "RefIncidentPersonTypeId": K.INCIDENTE_PERSONA_APODERADO, "Date": f_inc,
                    "fileScanBase64": id_document(arch_baja)})
        cont["alumnos_exportados"] += 1

    if ids_document:
        cont["documentos_incrustados"] = len(ids_document)
    n_tutor = D.contar_tutor_sin_destino(matriculas, apoderados)
    if n_tutor:
        cont["documentos_tutor_sin_destino_ede"] = n_tutor  # el validador no tiene regla para él: no se incrusta
    informe = {
        "rbd": lectura["rbd"], "anio": anio,
        "filas_por_tabla": {t: len(f) for t, f in tablas.items()},
        "omitidos_por_motivo": dict(sorted(cont.items())),
    }
    return tablas, informe


def _anexar(tablas, tabla, fila):
    tablas.setdefault(tabla, []).append(fila)


def _texto_salud(s):
    """Texto compuesto de ficha_salud para PersonHealth.description (solo con --incluir-salud)."""
    etiquetas = (("sistema_salud", "Sistema de salud"), ("letra_fonasa", "Fonasa"), ("diagnostico_medico", "Diagnóstico"),
                 ("medicamento", "Medicamento"), ("alergias", "Alergias"), ("nee", "NEE"), ("nee_tipo", "Tipo NEE"))
    partes = [f"{et}: {_txt(s.get(k))}" for k, et in etiquetas if _txt(s.get(k))]
    return "; ".join(partes) or None
