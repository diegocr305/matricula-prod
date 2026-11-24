"""Cruce de fuentes (SIGE, planilla, RGM), medición de calidad y plan de acciones.

Reglas de consolidación acordadas con el dueño:
  * Identidad (nombres, apellidos, sexo, fecha de nacimiento): SIGE > planilla > RGM.
  * Domicilio, contacto, apoderados, fechas de matrícula: planilla > RGM > SIGE.
  * Curso: SIGE; si la planilla difiere, se manda a revisión humana (nunca se aplica solo).
  * Retiro: se aplica solo si SIGE y planilla coinciden; con una sola fuente queda pendiente.
  * Un dato vacío (o de relleno) nunca reemplaza uno existente.
  * Alumnos que faltan en una fuente: se crean solo con fecha de nacimiento. Nada se borra y
    nadie se retira por no aparecer en una nómina.
Este módulo NO escribe en la base: solo produce categorías, métricas y un plan.
"""
from collections import defaultdict

from reglas_estudiante import FECHA_NACIMIENTO_PENDIENTE

from .config import ESTADOS_ACTIVOS, EXCLUIR_CUERPOS
from .rut import es_ipe
from .textos import cursos_equivalentes, es_vacio, normalizar_nombre


def _nombre(r):
    return " ".join(x for x in (r.get("nombres"), r.get("apellido_paterno"), r.get("apellido_materno")) if x).strip()


def _nombre_clave(r):
    return normalizar_nombre(_nombre(r))


def _activo(rgm):
    return rgm.get("estado") in ESTADOS_ACTIVOS


# ------------------------------------------------------------------ clasificación
def clasificar(S, P, R, dup_sige=None):
    """Clasifica cada alumno según en qué fuentes está y en qué difieren. -> dict[cat] = [claves]."""
    dup_sige = dup_sige or {}
    hay_s, hay_p = bool(S), bool(P)
    excl = EXCLUIR_CUERPOS
    ks, kp, kr = set(S) - excl, set(P) - excl, set(R) - excl
    cat = defaultdict(list)

    for k in sorted((ks | kp) - kr):
        if k in ks and k in kp:
            cat["ALTA_CONFIRMADA"].append(k)
        elif k in ks:
            cat["ALTA_SOLO_SIGE"].append(k)
        else:
            cat["ALTA_SOLO_PLANILLA"].append(k)

    otros = (ks if hay_s else set()) | (kp if hay_p else set())
    for k in sorted(kr - otros):
        cat["SOLO_EN_RGM"].append(k)
    if hay_s and hay_p:
        for k in sorted((kr & kp) - ks):
            cat["FALTA_EN_SIGE_CON_PLANILLA"].append(k)
        for k in sorted((kr & ks) - kp):
            cat["FALTA_EN_PLANILLA_CON_SIGE"].append(k)

    marcados = set()
    for k in sorted(kr):
        r, s, p = R[k], S.get(k) if hay_s else None, P.get(k) if hay_p else None
        if not (s or p):
            continue
        activo = _activo(r)
        if activo:
            s_ret = bool(s and s["retirado"])
            p_ret = bool(p and p["retirado"])
            if s_ret and p_ret:
                cat["RETIRO_CONFIRMADO"].append(k); marcados.add(k)
            elif s_ret:
                cat["RETIRO_SOLO_SIGE"].append(k); marcados.add(k)
            elif p_ret:
                cat["RETIRO_SOLO_PLANILLA"].append(k); marcados.add(k)
        if activo and not (s and s["retirado"]) and not (p and p["retirado"]):
            cod_r = r.get("cod_ensenanza")
            tiene_s = s is not None
            tiene_p = bool(p and p.get("curso"))
            cod_s = s.get("cod_ensenanza") if s else None
            cod_p = p.get("tipo_ensenanza_cod") if p else None
            if tiene_s and tiene_p and not cursos_equivalentes(s["curso"], cod_s, p["curso"], cod_p):
                cat["CURSO_DISPUTA_SIGE_PLANILLA"].append(k); marcados.add(k)
            elif tiene_s and tiene_p and not cursos_equivalentes(s["curso"], cod_s, r["curso"], cod_r):
                cat["CURSO_CONSENSO_DISTINTO_RGM"].append(k); marcados.add(k)
            elif tiene_s and not tiene_p and not cursos_equivalentes(s["curso"], cod_s, r["curso"], cod_r):
                cat["CURSO_SIGE_DISTINTO_RGM"].append(k); marcados.add(k)
            elif tiene_p and not tiene_s and not cursos_equivalentes(p["curso"], cod_p, r["curso"], cod_r):
                cat["CURSO_PLANILLA_DISTINTO_RGM"].append(k); marcados.add(k)
        if s and s.get("cod_ensenanza") and r.get("cod_ensenanza") and s["cod_ensenanza"] != r["cod_ensenanza"]:
            cat["ENSENANZA_DISTINTA_SIGE_RGM"].append(k); marcados.add(k)

    for k in sorted(set(dup_sige) - excl):
        cat["DUPLICADO_EN_SIGE"].append(k)
    for src, nombre in ((S, "SIGE"), (P, "PLANILLA")):
        for k, reg in src.items():
            if reg.get("dv_valido") is False and k not in excl:
                cat["DV_INVALIDO"].append(f"{nombre}:{k}")
    cat["CUADRADO"] = [k for k in sorted(kr) if k not in marcados and (k in ks or k in kp)]
    return dict(cat)


def detectar_ipe_run(S, P, R, categorias):
    """Pares (clave_en_RGM, clave_en_fuente) que parecen la misma persona con IPE en un lado y RUN
    en el otro: mismo nombre completo y fecha de nacimiento. Se resuelven con la regla IPE->RUN."""
    candidatos = {}
    solo_rgm = [k for k in categorias.get("SOLO_EN_RGM", []) if es_ipe(k)]
    altas = [k for c in ("ALTA_CONFIRMADA", "ALTA_SOLO_SIGE", "ALTA_SOLO_PLANILLA") for k in categorias.get(c, [])]
    if not solo_rgm or not altas:
        return {}
    indice = defaultdict(list)
    for k in altas:
        reg = S.get(k) or P.get(k)
        indice[(_nombre_clave(reg), reg.get("fecha_nacimiento"))].append(k)
    for k in solo_rgm:
        r = R[k]
        match = indice.get((_nombre_clave(r), r.get("fecha_nacimiento")))
        if match:
            candidatos[k] = match[0]
    return candidatos


# ------------------------------------------------------------------ calidad
def _primero(*valores):
    for v in valores:
        if not es_vacio(v):
            return v
    return None


# (campo, universo(r)->bool, ok_en_rgm(r)->bool, candidato(s, p)->valor|None, fuente_preferida)
CAMPOS_CALIDAD = [
    ("fecha_nacimiento", lambda r: True, lambda r: not es_vacio(r["fecha_nacimiento"]),
     lambda s, p: _primero(s and s["fecha_nacimiento"], p and p["fecha_nacimiento"]), "sige>planilla"),
    ("sexo", lambda r: True, lambda r: r.get("sexo") in ("Femenino", "Masculino"),
     lambda s, p: _primero(s and s["sexo"], p and p["sexo"]), "sige>planilla"),
    ("domicilio", lambda r: True, lambda r: not es_vacio(r["domicilio"]),
     lambda s, p: _primero(p and p["domicilio"], s and s["direccion"] and f"{s['direccion']} {s['comuna']}".strip()),
     "planilla>sige"),
    ("domicilio_estructurado", lambda r: True,
     lambda r: bool(r["calle"]) and bool(r["numero"]) and bool(r["comuna"]),
     lambda s, p: (p["calle"] and p["numero"] and p["comuna"] and f"{p['calle']} {p['numero']}, {p['comuna']}") if p else None,
     "planilla"),
    ("apoderado_titular", lambda r: True, lambda r: bool(r["apt_nombre"]) and bool(r["apt_rut"]),
     lambda s, p: (p["apt_nombre"] if p and p["apt_nombre"] and p["apt_rut"] else None), "planilla"),
    ("contacto_apoderado", lambda r: True, lambda r: bool(r["apt_telefono"]) or bool(r["apt_correo"]),
     lambda s, p: _primero(p and p["apt_telefono"], p and p["apt_correo"]), "planilla"),
    ("fecha_matricula", lambda r: True, lambda r: not es_vacio(r["fecha_matricula"]),
     lambda s, p: _primero(p and p["fecha_matricula"], s and s["fecha_ingreso_curso"]), "planilla>sige"),
    ("fecha_ingreso_curso", lambda r: True, lambda r: not es_vacio(r["fecha_ingreso_curso"]),
     lambda s, p: _primero(s and s["fecha_ingreso_curso"]), "sige"),
    ("motivo_retiro", lambda r: not _activo(r), lambda r: bool(r["motivo_retiro"]),
     lambda s, p: _primero(p and p["motivo_retiro"]), "planilla"),
]


def medir_calidad(S, P, R):
    """Completitud del RGM hoy vs. lo alcanzable al consolidar con SIGE y la planilla."""
    filas = []
    for campo, universo, ok_r, cand, fuente in CAMPOS_CALIDAD:
        n = ok = completable = 0
        for k, r in R.items():
            if k in EXCLUIR_CUERPOS or not universo(r):
                continue
            n += 1
            if ok_r(r):
                ok += 1
            elif cand(S.get(k), P.get(k)):
                completable += 1
        filas.append({
            "campo": campo, "universo": n, "ok_hoy": ok, "completable": completable,
            "ok_consolidado": ok + completable,
            "pct_hoy": round(100 * ok / n, 1) if n else None,
            "pct_consolidado": round(100 * (ok + completable) / n, 1) if n else None,
            "fuente": fuente,
        })
    con_datos = [f for f in filas if f["universo"]]
    resumen = {
        "pct_hoy": round(sum(f["pct_hoy"] for f in con_datos) / len(con_datos), 1) if con_datos else None,
        "pct_consolidado": round(sum(f["pct_consolidado"] for f in con_datos) / len(con_datos), 1) if con_datos else None,
    }
    return filas, resumen


# ------------------------------------------------------------------ plan de acciones
def _fmt(v):
    return "" if v is None else str(v)


def construir_plan(S, P, R, categorias, ipe_run, conocidos=None):
    """Lista de acciones propuestas (no se aplica nada). Cada acción indica su fuente y confianza.

    `conocidos` ({clave: id_estudiante}) permite distinguir un alumno realmente nuevo de uno que ya existe en el
    RGM (historial de años anteriores o llegada desde otro colegio): a ese solo se le crea la matrícula."""
    conocidos = conocidos or {}
    plan = []

    def accion(k, tipo, campo="", actual="", propuesto="", fuente="", confianza="", nota=""):
        reg = R.get(k) or S.get(k) or P.get(k) or {}
        plan.append({"clave": k, "nombre": _nombre(reg), "accion": tipo, "campo": campo,
                     "valor_actual": _fmt(actual), "valor_propuesto": _fmt(propuesto),
                     "fuente": fuente, "confianza": confianza, "nota": nota})

    # 1) completar datos faltantes del RGM con SIGE / planilla
    for k, r in R.items():
        if k in EXCLUIR_CUERPOS:
            continue
        s, p = S.get(k), P.get(k)
        if not (s or p):
            continue
        for campo, universo, ok_r, cand, fuente in CAMPOS_CALIDAD:
            if universo(r) and not ok_r(r):
                v = cand(s, p)
                if v:
                    accion(k, "COMPLETAR", campo, "", v, fuente, "alta")
        # diferencias reales de identidad: nunca se aplican solas
        ref = s or p
        for campo in ("nombres", "apellido_paterno", "apellido_materno"):
            a, b = r.get(campo), ref.get(campo)
            if a and b and normalizar_nombre(a) != normalizar_nombre(b):
                accion(k, "REVISAR_IDENTIDAD", campo, a, b, ref["origen"], "revisar",
                       "difiere más que mayúsculas/acentos")
        if s and s.get("fecha_nacimiento") and not es_vacio(r["fecha_nacimiento"]) and s["fecha_nacimiento"] != r["fecha_nacimiento"]:
            accion(k, "REVISAR_IDENTIDAD", "fecha_nacimiento", r["fecha_nacimiento"], s["fecha_nacimiento"], "sige", "revisar")
        if p and p.get("fecha_matricula") and not es_vacio(r["fecha_matricula"]) and p["fecha_matricula"] != r["fecha_matricula"]:
            accion(k, "INFO_FECHA_MATRICULA", "fecha_matricula", r["fecha_matricula"], p["fecha_matricula"], "planilla", "info")

    # 2) retiros
    for k in categorias.get("RETIRO_CONFIRMADO", []):
        s = S[k]
        accion(k, "APLICAR_RETIRO", "estado", R[k]["estado"], "Retirada", "sige+planilla", "alta",
               f"fecha SIGE {_fmt(s['fecha_retiro'])}")
    for k in categorias.get("RETIRO_SOLO_SIGE", []):
        accion(k, "PENDIENTE_RETIRO", "estado", R[k]["estado"], "Retirada", "sige", "esperar_colegio",
               f"fecha SIGE {_fmt(S[k]['fecha_retiro'])}; la planilla no lo refleja")
    for k in categorias.get("RETIRO_SOLO_PLANILLA", []):
        accion(k, "PENDIENTE_RETIRO", "estado", R[k]["estado"], "Retirada", "planilla", "esperar_colegio",
               "SIGE no lo refleja")

    # 3) cursos
    for k in categorias.get("CURSO_CONSENSO_DISTINTO_RGM", []):
        accion(k, "ACTUALIZAR_CURSO", "curso", R[k]["curso"], S[k]["curso"], "sige+planilla", "alta")
    for k in categorias.get("CURSO_DISPUTA_SIGE_PLANILLA", []):
        accion(k, "REVISAR_CURSO", "curso", R[k]["curso"], f"SIGE '{S[k]['curso']}' / planilla '{P[k]['curso']}'",
               "sige vs planilla", "decide_colegio")
    for k in categorias.get("CURSO_SIGE_DISTINTO_RGM", []):
        accion(k, "REVISAR_CURSO", "curso", R[k]["curso"], S[k]["curso"], "sige", "revisar", "sin planilla que confirme")
    for k in categorias.get("CURSO_PLANILLA_DISTINTO_RGM", []):
        accion(k, "REVISAR_CURSO", "curso", R[k]["curso"], P[k]["curso"], "planilla", "revisar", "sin SIGE que confirme")

    # 4) altas
    for cat, confianza in (("ALTA_CONFIRMADA", "alta"), ("ALTA_SOLO_SIGE", "revisar"), ("ALTA_SOLO_PLANILLA", "revisar")):
        for k in categorias.get(cat, []):
            s, p = S.get(k), P.get(k)
            fnac = _primero(s and s["fecha_nacimiento"], p and p["fecha_nacimiento"])
            if k in ipe_run.values():
                accion(k, "UNIFICAR_IDENTIDAD", "run_ipe", "", k, "sige/planilla", "revisar",
                       "posible mismo alumno que un IPE ya existente en el RGM")
                continue
            curso = _primero(s and s["curso"], p and p.get("curso"))
            fuente_alta = "sige+planilla" if cat == "ALTA_CONFIRMADA" else ("sige" if s else "planilla")
            if k in conocidos:
                accion(k, "CREAR_MATRICULA", "curso", "", curso, fuente_alta, confianza,
                       f"el alumno ya existe en el RGM (id {conocidos[k]}); solo falta su matrícula del año")
                continue
            if not fnac:
                accion(k, "CREAR_ALUMNO_FECHA_PENDIENTE", "fecha_nacimiento", "", FECHA_NACIMIENTO_PENDIENTE, fuente_alta,
                       "revisar", f"sin fecha de nacimiento en ninguna fuente: se crea con la fecha provisoria "
                       f"{FECHA_NACIMIENTO_PENDIENTE} y queda pendiente de completar (curso {curso})")
            else:
                accion(k, "CREAR_ALUMNO_Y_MATRICULA", "curso", "", curso,
                       "sige+planilla" if cat == "ALTA_CONFIRMADA" else ("sige" if s else "planilla"), confianza)
    for k_rgm, k_fuente in ipe_run.items():
        accion(k_rgm, "UNIFICAR_IDENTIDAD", "run_ipe", k_rgm, k_fuente, "regla IPE->RUN", "revisar",
               "mismo nombre y fecha de nacimiento")
    for k in categorias.get("SOLO_EN_RGM", []):
        accion(k, "REVISAR_SOLO_RGM", "", "", "", "rgm", "info", "no está en las otras fuentes; no se retira por ausencia")
    return plan
