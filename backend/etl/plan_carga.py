# -*- coding: utf-8 -*-
"""Plan de carga: qué hay que escribir en el RGM a partir de SIGE (fuente oficial) y la planilla (solo ficha).

LÓGICA PURA: no toca la base. Recibe las fuentes ya leídas y devuelve (ops, revisar, stats).
Reglas: ver .kiro/steering/19-modulo-carga-sige.md
"""
import datetime as dt
from collections import Counter

from reglas_estudiante import FECHA_NACIMIENTO_PENDIENTE
from services.utils import determinar_nivel_backend, normalizar_texto_curso

from . import ficha as fch
from .config import EXCLUIR_CUERPOS
from .rut import dv_rut, es_ipe
from .textos import cursos_equivalentes, es_vacio, normalizar_nombre
from catalogos_ede import (normalizar_identidad_genero, normalizar_nacionalidad, normalizar_nivel_educacional,
                           normalizar_pueblo)


def datos_identidad(p, s=None) -> dict:
    """Campos de la Circular que trae la planilla (texto libre normalizado a catálogo). Solo los reconocidos.
    El nombre social NO se carga automático: en las planillas suele venir un apodo o el nombre de uso, y es un
    dato sensible (Ley 21.120); se registra solo a mano en la ficha."""
    p = p or {}
    d = {
        "identidad_genero": normalizar_identidad_genero(p.get("identidad_genero")),
        "nacionalidad": normalizar_nacionalidad(p.get("nacionalidad")),
        "pueblo_originario": normalizar_pueblo(p.get("pueblo_originario")),
    }
    return {k: v for k, v in d.items() if v}

MOTIVO_TRASLADO = "Traslado a otro establecimiento"
MOTIVO_DESVINCULADO = "Desvinculado del SLEP"
ESTADO_ACTIVO = "Activa"
ESTADO_RETIRO = "Retirada"
ESTADOS_RETIRADOS = {"Inactiva", "Inactivo", "Retirada", "Retirado"}
PROTEGIDOS = {"1520"}          # colegios ya consolidados a mano: solo se agrega lo que falta
SEXOS_VALIDOS = ("Femenino", "Masculino", "F", "M")   # 1520 los guarda como F/M: no se tocan


def _retirada(r) -> bool:
    return r.get("estado") in ESTADOS_RETIRADOS


def _nombre(*regs) -> str:
    for r in regs:
        if r:
            n = " ".join(x for x in (r.get("nombres"), r.get("apellido_paterno"), r.get("apellido_materno")) if x).strip()
            if n:
                return n
    return ""


def _run_ipe(clave, s) -> str:
    return clave if es_ipe(clave) else f"{clave}-{s.get('dv') or dv_rut(clave)}"


def _grado(s):
    g = str(s.get("cod_grado") or "")
    return int(g) if g.isdigit() else None


def _letra(s):
    if s.get("letra_curso"):
        return s["letra_curso"]
    t = (s.get("curso") or "").split()
    return t[-1] if t and len(t[-1]) == 1 and t[-1].isalpha() else None


def _motivo(clave, rbd, cross) -> str:
    return MOTIVO_TRASLADO if (cross.get(clave, set()) - {rbd}) else MOTIVO_DESVINCULADO


def _datos_matricula(s, p, anio, motivo=None):
    curso = normalizar_texto_curso(s["curso"]) if s.get("curso") else "Sin Asignar"
    ret = s.get("retirado")
    return {
        "curso": curso, "cod_tipo_ensenanza": s.get("cod_ensenanza"), "cod_grado": _grado(s), "letra_curso": _letra(s),
        "nivel_ensenanza": determinar_nivel_backend(curso, s.get("cod_ensenanza")),
        "fecha_matricula": (p or {}).get("fecha_matricula") or s.get("fecha_ingreso_curso") or dt.date(anio, 3, 1),
        "fecha_ingreso_curso": s.get("fecha_ingreso_curso"),
        "estado": ESTADO_RETIRO if ret else ESTADO_ACTIVO,
        "fecha_retiro": s.get("fecha_retiro") if ret else None, "motivo_retiro": motivo if ret else None,
    }


def _apoderado_planilla(p, pref, k=None):
    """Apoderado de la planilla. Sin RUT usable: identificador provisorio PEND-<alumno>-T/S (el colegio lo confirma después)."""
    if not p or not fch.nombre_valido(p.get(f"{pref}_nombre")):
        return None
    nombre = p.get(f"{pref}_nombre")
    r = fch.rut_apoderado(p.get(f"{pref}_rut"))
    pendiente = r is None
    if pendiente:
        if not k:
            return None
        rut = fch.rut_pendiente(k, "principal" if pref == "apt" else "suplente")
        r = {"rut": rut, "clave": rut, "provisorio": False}
    nom, pat, mat = fch.separar_nombre(nombre)
    return {"rut": r["rut"], "clave": r["clave"], "pendiente": pendiente, "provisorio": r.get("provisorio", False), "nombres": nom, "apellido_paterno": pat, "apellido_materno": mat,
            "telefono": fch.telefono(p.get(f"{pref}_telefono")), "correo_electronico": fch.correo(p.get(f"{pref}_correo")),
            "nivel_educacional": normalizar_nivel_educacional(p.get(f"{pref}_nivel_educ"))}


def _completar_apoderado(ops, ex, ap, hechos):
    """Completa teléfono/correo de un apoderado existente SOLO si están vacíos (una vez por apoderado)."""
    if ex["id"] in hechos:
        return
    antes, despues = {}, {}
    if ap["telefono"] and fch.texto_vacio(ex.get("telefono")):
        antes["telefono"], despues["telefono"] = ex.get("telefono"), ap["telefono"]
    if ap["correo_electronico"] and fch.texto_vacio(ex.get("correo_electronico")):
        antes["correo_electronico"], despues["correo_electronico"] = ex.get("correo_electronico"), ap["correo_electronico"]
    if ap.get("nivel_educacional") and fch.texto_vacio(ex.get("nivel_educacional")):
        antes["nivel_educacional"], despues["nivel_educacional"] = ex.get("nivel_educacional"), ap["nivel_educacional"]
    if despues:
        hechos.add(ex["id"])
        ops.append({"op": "APODERADO_COMPLETAR", "id_apoderado": ex["id"], "antes": antes, "despues": despues})


def planificar(S, P, R, conocidos, snap, apod_idx, cross, rbd, anio, protegido=None, dup=None):
    """-> (ops, revisar, stats).

    S/P/R: alumnos por cuerpo de RUT (SIGE vigente, planilla, RGM del colegio y año).
    conocidos: {clave: id_estudiante} de todo el RGM.   snap: {clave: foto de la ficha actual} (solo existentes).
    apod_idx: {clave_apoderado: {id, telefono, correo}}.  cross: {clave: {rbd...}} de alumnos vigentes en otros colegios.
    """
    protegido = (str(rbd) in PROTEGIDOS) if protegido is None else protegido
    ops, revisar = [], []
    apod_nuevos, hechos, confirmados = {}, set(), set()
    dup = dup or {}

    def rev(tipo, k, detalle, *regs):
        reg = next((r for r in regs if r), {})
        revisar.append({"tipo": tipo, "clave": k, "nombre": _nombre(*regs), "curso": reg.get("curso", ""), "detalle": detalle})

    def apoderados_y_ficha(k, s, p, sn, id_est, dom_actual):
        for rol, pref in (("principal", "apt"), ("suplente", "aps")):
            ap = _apoderado_planilla(p, pref, k)
            if not ap:
                continue
            if rol == "suplente":
                tit = _apoderado_planilla(p, "apt", k)
                if tit and tit["clave"] == ap["clave"]:
                    continue
            actual = (sn or {}).get(rol)
            if actual is None:
                ex = None if ap["pendiente"] else apod_idx.get(ap["clave"])
                if ex:
                    ops.append({"op": "APODERADO_VINCULAR", "clave": k, "id_estudiante": id_est, "rol": rol, "id_apoderado": ex["id"]})
                    _completar_apoderado(ops, ex, ap, hechos)
                else:
                    if ap["clave"] not in apod_nuevos:
                        apod_nuevos[ap["clave"]] = dict(ap, domicilio=dom_actual or "Sin registro")
                        ops.append({"op": "APODERADO_NUEVO", "clave_apod": ap["clave"], "datos": apod_nuevos[ap["clave"]]})
                        if ap["pendiente"]:
                            rev("APODERADO_RUT_PENDIENTE", k, f"{rol}: {ap['nombres']} {ap['apellido_paterno']} sin RUT en la planilla; "
                                f"se creó con el identificador provisorio {ap['rut']}: el colegio debe confirmarlo", s, p)
                        elif ap["provisorio"]:
                            rev("RUT_PROVISORIO", k, f"{rol}: {ap['nombres']} {ap['apellido_paterno']} con número {ap['rut']} que no es RUN: "
                                "se guardó como provisorio (IPA); confirmar", s, p)
                    ops.append({"op": "APODERADO_VINCULAR", "clave": k, "id_estudiante": id_est, "rol": rol, "clave_apod": ap["clave"]})
            elif ap["pendiente"]:
                continue                     # la planilla no trae RUT: no hay nada que comparar con el apoderado guardado
            elif actual.get("pendiente"):    # el RGM tiene un identificador provisorio y ahora la planilla trae el RUT real
                if ap["clave"] in apod_idx or ap["rut"] in confirmados:
                    rev("APODERADO_DISTINTO", k, f"{rol}: el RUT {ap['rut']} ya pertenece a otro apoderado; se deja el provisorio", s, p)
                else:
                    confirmados.add(ap["rut"])
                    ops.append({"op": "APODERADO_COMPLETAR", "id_apoderado": actual["id"],
                                "antes": {"rut_pasaporte": actual["rut"]}, "despues": {"rut_pasaporte": ap["rut"]}})
            elif actual["clave"] == ap["clave"]:
                _completar_apoderado(ops, actual, ap, hechos)
            else:
                rev("APODERADO_DISTINTO", k, f"{rol}: el RGM tiene otro apoderado que la planilla ({ap['nombres']} {ap['apellido_paterno']})", s, p)
        sal = fch.salud(p) if p else {}
        if sal:
            if not (sn or {}).get("salud"):
                ops.append({"op": "FICHA_NUEVA", "clave": k, "id_estudiante": id_est, "datos": sal})
            else:
                ya = sn["salud"]
                nuevo = {c: v for c, v in sal.items() if fch.texto_vacio(ya.get(c))}
                if nuevo:
                    ops.append({"op": "FICHA_COMPLETAR", "id_ficha": ya["id_ficha"], "id_estudiante": id_est,
                                "antes": {c: ya.get(c) for c in nuevo}, "despues": nuevo})

    def estudiante_completar(k, s, p, sn, id_est):
        antes, despues = {}, {}

        def llenar(col, valor, vacio):
            if valor and vacio(sn.get(col)):
                antes[col], despues[col] = sn.get(col), valor
        # El domicilio se guarda TAL CUAL viene (no está estructurado; se depura después en la matrícula): no se compara
        # ni se pisa uno existente; las columnas calle/número/sector/comuna se llenan desde la planilla si están vacías.
        for col in ("calle", "numero", "sector", "comuna"):
            llenar(col, (p or {}).get(col), fch.texto_vacio)
        dom = fch.domicilio(*[(p or {}).get(c) for c in ("calle", "numero", "sector", "comuna")]) if p else ""
        if not dom and s.get("direccion"):
            dom = f"{s['direccion']} {s.get('comuna') or ''}".strip()
        llenar("domicilio", dom, fch.texto_vacio)
        mail = fch.correo((p or {}).get("correo_estudiante"))
        if mail:
            llenar("correo_institucional" if fch.es_institucional(mail) else "correo_personal", mail, fch.texto_vacio)
        fnac = next((f for f in (s.get("fecha_nacimiento"), (p or {}).get("fecha_nacimiento")) if f and not es_vacio(f)), None)
        llenar("fecha_nacimiento", fnac, es_vacio)
        sexo = s.get("sexo") or (p or {}).get("sexo")
        llenar("sexo", sexo, lambda v: v not in SEXOS_VALIDOS)
        for col, valor in datos_identidad(p, s).items():
            llenar(col, valor, fch.texto_vacio)
        if despues:
            ops.append({"op": "ESTUDIANTE_COMPLETAR", "clave": k, "id_estudiante": id_est, "antes": antes, "despues": despues})
        for campo in ("nombres", "apellido_paterno", "apellido_materno"):
            a, b = sn.get(campo), s.get(campo)
            if a and b and normalizar_nombre(a) != normalizar_nombre(b):
                rev("IDENTIDAD_DISTINTA", k, f"{campo}: RGM '{a}' / SIGE '{b}'", s)
        f_sige, f_rgm = s.get("fecha_nacimiento"), sn.get("fecha_nacimiento")
        if f_sige and f_rgm and not es_vacio(f_sige) and not es_vacio(f_rgm) and f_sige != f_rgm:
            rev("IDENTIDAD_DISTINTA", k, f"fecha_nacimiento: RGM {f_rgm} / SIGE {f_sige}", s)
        return despues.get("domicilio") or sn.get("domicilio")

    # ------------------------------------------------------------------ SIGE manda
    for k, s in S.items():
        if k in EXCLUIR_CUERPOS:
            continue
        p, r = P.get(k), R.get(k)
        motivo = _motivo(k, rbd, cross) if s.get("retirado") else None
        otros = cross.get(k, set()) - {str(rbd)}
        if otros and not s.get("retirado"):
            rev("VIGENTE_EN_OTRO_COLEGIO", k, f"también vigente en RBD {', '.join(sorted(otros))}", s)
        id_est = conocidos.get(k)
        sn = snap.get(k)

        if r is None:
            dm = _datos_matricula(s, p, anio, motivo)
            if id_est is None:
                fnac = next((f for f in (s.get("fecha_nacimiento"), (p or {}).get("fecha_nacimiento")) if f and not es_vacio(f)), None)
                if fnac is None:
                    rev("SIN_FECHA_NACIMIENTO", k, "se crea con fecha provisoria 1900-01-01: completar", s, p)
                dom = fch.domicilio(*[(p or {}).get(c) for c in ("calle", "numero", "sector", "comuna")]) if p else ""
                if not dom:
                    dom = f"{s.get('direccion') or ''} {s.get('comuna') or ''}".strip()
                datos = {
                    "run_ipe": _run_ipe(k, s), "nombres": s.get("nombres") or "Sin Nombre",
                    "apellido_paterno": s.get("apellido_paterno") or "Sin Apellido", "apellido_materno": s.get("apellido_materno") or None,
                    "sexo": s.get("sexo") or (p or {}).get("sexo") or "No Informado",
                    "fecha_nacimiento": fnac or FECHA_NACIMIENTO_PENDIENTE, "domicilio": dom or "Sin registro",
                    "calle": (p or {}).get("calle") or None, "numero": (p or {}).get("numero") or None,
                    "sector": (p or {}).get("sector") or None, "comuna": (p or {}).get("comuna") or s.get("comuna") or None,
                    "correo_personal": None, "correo_institucional": None,
                    **datos_identidad(p, s),
                }
                mail = fch.correo((p or {}).get("correo_estudiante"))
                if mail:
                    datos["correo_institucional" if fch.es_institucional(mail) else "correo_personal"] = mail
                ops.append({"op": "ESTUDIANTE_NUEVO", "clave": k, "datos": datos})
                ops.append({"op": "MATRICULA_NUEVA", "clave": k, "id_estudiante": None, "datos": dm,
                            "orden": (str(dm["fecha_matricula"]), s.get("apellido_paterno") or "", s.get("nombres") or "")})
                apoderados_y_ficha(k, s, p, None, None, datos["domicilio"])
            else:
                ops.append({"op": "MATRICULA_NUEVA", "clave": k, "id_estudiante": id_est, "datos": dm,
                            "orden": (str(dm["fecha_matricula"]), s.get("apellido_paterno") or "", s.get("nombres") or "")})
                if sn:
                    dom = estudiante_completar(k, s, p, sn, id_est)
                    apoderados_y_ficha(k, s, p, sn, id_est, dom)
            continue

        # ---- el alumno ya está en el RGM de este colegio y año
        if sn:
            dom = estudiante_completar(k, s, p, sn, id_est)
            apoderados_y_ficha(k, s, p, sn, id_est, dom)
        ret_sige, ret_rgm = bool(s.get("retirado")), _retirada(r)
        if ret_sige and not ret_rgm:
            if protegido:
                rev("PROTEGIDO_RETIRO", k, f"SIGE lo retiró el {s.get('fecha_retiro')}; el colegio está protegido, no se aplica", s, r)
            else:
                ops.append({"op": "MATRICULA_RETIRO", "clave": k, "id_matricula": r["id_matricula"],
                            "antes": {"estado": r["estado"], "fecha_retiro": r["fecha_retiro"], "motivo_retiro": r["motivo_retiro"] or None},
                            "despues": {"estado": ESTADO_RETIRO, "fecha_retiro": s["fecha_retiro"], "motivo_retiro": motivo}})
        elif ret_sige and ret_rgm and (not r["motivo_retiro"] or not r["fecha_retiro"]):
            antes, despues = {}, {}
            if not r["motivo_retiro"]:
                antes["motivo_retiro"], despues["motivo_retiro"] = r["motivo_retiro"] or None, motivo
            if not r["fecha_retiro"] and s.get("fecha_retiro"):
                antes["fecha_retiro"], despues["fecha_retiro"] = None, s["fecha_retiro"]
            if despues and not protegido:
                ops.append({"op": "MATRICULA_COMPLETAR", "clave": k, "id_matricula": r["id_matricula"], "antes": antes, "despues": despues})
        elif ret_rgm and not ret_sige:
            if protegido:
                rev("REACTIVACION", k, f"SIGE lo tiene vigente y el RGM lo tiene {r['estado']}; el colegio está protegido, no se aplica", s, r)
            else:
                dm = _datos_matricula(s, p, anio)
                campos = ("curso", "cod_tipo_ensenanza", "cod_grado", "letra_curso", "nivel_ensenanza", "fecha_ingreso_curso")
                antes = {"estado": r["estado"], "fecha_retiro": r["fecha_retiro"], "motivo_retiro": r["motivo_retiro"] or None,
                         "curso": r["curso"], "cod_tipo_ensenanza": r.get("cod_ensenanza"), "cod_grado": r.get("cod_grado"),
                         "letra_curso": r.get("letra_curso"), "nivel_ensenanza": r.get("nivel_ensenanza"),
                         "fecha_ingreso_curso": r.get("fecha_ingreso_curso")}
                despues = {"estado": "Activa", "fecha_retiro": None, "motivo_retiro": None, **{c: dm[c] for c in campos}}
                ops.append({"op": "MATRICULA_REACTIVAR", "clave": k, "id_matricula": r["id_matricula"], "antes": antes, "despues": despues,
                            "cod_nuevo": dm["cod_tipo_ensenanza"], "cod_antes": r.get("cod_ensenanza")})
        if not ret_sige and not ret_rgm:
            dist = (not cursos_equivalentes(s.get("curso"), s.get("cod_ensenanza"), r["curso"], r.get("cod_ensenanza"))
                    or (s.get("cod_ensenanza") and r.get("cod_ensenanza") and s["cod_ensenanza"] != r["cod_ensenanza"]))
            if dist:
                if protegido:
                    rev("PROTEGIDO_CURSO", k, f"SIGE '{s.get('curso')}' / RGM '{r['curso']}'; el colegio está protegido, no se aplica", s, r)
                else:
                    dm = _datos_matricula(s, p, anio)
                    campos = ("curso", "cod_tipo_ensenanza", "cod_grado", "letra_curso", "nivel_ensenanza", "fecha_ingreso_curso")
                    ops.append({"op": "MATRICULA_CURSO", "clave": k, "id_matricula": r["id_matricula"],
                                "antes": {"curso": r["curso"], "cod_tipo_ensenanza": r.get("cod_ensenanza"), "cod_grado": r.get("cod_grado"),
                                          "letra_curso": r.get("letra_curso"), "nivel_ensenanza": r.get("nivel_ensenanza"),
                                          "fecha_ingreso_curso": r.get("fecha_ingreso_curso")},
                                "despues": {c: dm[c] for c in campos}, "cod_nuevo": dm["cod_tipo_ensenanza"], "cod_antes": r.get("cod_ensenanza")})
        if r.get("fecha_ingreso_curso") is None and s.get("fecha_ingreso_curso") and not protegido:
            ops.append({"op": "MATRICULA_COMPLETAR", "clave": k, "id_matricula": r["id_matricula"],
                        "antes": {"fecha_ingreso_curso": None}, "despues": {"fecha_ingreso_curso": s["fecha_ingreso_curso"]}})

    # ------------------------------------------------------------------ listas aparte
    for k, p in P.items():
        if k not in S and k not in EXCLUIR_CUERPOS:
            rev("SOLO_PLANILLA", k, "está en la planilla del colegio y no en SIGE: regularizar en SIGE" + (" (retirado)" if p.get("retirado") else ""), p)
    for k, r in R.items():
        if k not in S and k not in EXCLUIR_CUERPOS and not _retirada(r):
            pl = P.get(k)
            if pl and pl.get("retirado") and pl.get("fecha_retiro") and not protegido:
                # SIGE no lo tiene y la planilla del colegio lo declara retirado: se retira con esa fecha
                ops.append({"op": "MATRICULA_RETIRO", "clave": k, "id_matricula": r["id_matricula"],
                            "antes": {"estado": r["estado"], "fecha_retiro": r["fecha_retiro"], "motivo_retiro": r["motivo_retiro"] or None},
                            "despues": {"estado": ESTADO_RETIRO, "fecha_retiro": pl["fecha_retiro"],
                                        "motivo_retiro": (pl.get("motivo_retiro") or "").strip() or "No declarado por ahora, revisar SIGE"}})
            else:
                rev("SOLO_RGM", k, f"vigente en el RGM y ausente en SIGE ({r['estado']}); no se retira por ausencia", r)

    stats = {"ops": dict(Counter(o["op"] for o in ops)), "revisar": dict(Counter(x["tipo"] for x in revisar)), "protegido": protegido}
    return ops, revisar, stats
