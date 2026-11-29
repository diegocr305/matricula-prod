# -*- coding: utf-8 -*-
"""Carga SIGE -> RGM con auditoría, simulación y reversa.  Diseño: .kiro/steering/19-modulo-carga-sige.md

Uso (desde backend/):
    python -m etl.cargar --rbd 14678                 # SIMULACIÓN: ejecuta todo en una transacción y la deshace
    python -m etl.cargar --rbd 14678 --apply         # aplica (commit)
    python -m etl.cargar --todos --apply             # cada colegio en su propia transacción
    python -m etl.cargar --revertir 12 --apply       # deshace la carga 12 (solo lo que nadie cambió después)

Cada carga queda en sige_carga y cada cambio en sige_carga_cambio (solo inserción). El dato crudo queda en
sige_importacion / sige_matricula_staging hasta el 31-12 del año siguiente.
"""
import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from psycopg2.extras import Json, execute_values

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "etl"

from catalogo_ensenanza import TIPOS_ENSENANZA  # noqa: E402
from services.correlativo_service import (  # noqa: E402
    correlativo_tras_cambio_curso, siguiente_correlativo_ede, usa_correlativo_ede,
)

from . import config  # noqa: E402
from .crudo import conservar_hasta, sha256_archivo  # noqa: E402
from .extraer_planilla import leer_planilla  # noqa: E402
from .extraer_rgm import id_establecimiento_de_rbd, leer_estudiantes_conocidos, leer_rgm  # noqa: E402
from .extraer_rgm_ficha import SALUD, leer_apoderados, leer_snapshot, leer_vigentes_otros_colegios  # noqa: E402
from .extraer_sige import leer_sige  # noqa: E402
from .informe import abrir_escritura  # noqa: E402
from .plan_carga import MOTIVO_DESVINCULADO, MOTIVO_TRASLADO, planificar  # noqa: E402
from .run import descubrir_archivos  # noqa: E402

CORREO_DEFECTO = "diego.cabrera@slepvalparaiso.cl"
COL_TIPOS = {
    "estado": "varchar", "fecha_retiro": "date", "motivo_retiro": "varchar", "curso": "varchar", "cod_tipo_ensenanza": "int",
    "cod_grado": "int", "letra_curso": "varchar", "nivel_ensenanza": "varchar", "fecha_ingreso_curso": "date",
    "numero_correlativo": "int", "domicilio": "varchar", "calle": "varchar", "numero": "varchar", "sector": "varchar",
    "comuna": "varchar", "correo_personal": "varchar", "nombre_social": "varchar", "identidad_genero": "varchar",
    "nacionalidad": "varchar", "pueblo_originario": "varchar", "nivel_educacional": "varchar", "fecha_nacimiento": "date", "sexo": "varchar",
    "id_apoderado_principal": "int", "id_apoderado_suplente": "int", "correo_institucional": "varchar", "rut_pasaporte": "varchar", "telefono": "varchar", "correo_electronico": "varchar",
    "sistema_salud": "varchar", "letra_fonasa": "varchar", "cesfam": "varchar", "centro_emergencia": "varchar", "alergias": "text",
    "diagnostico_medico": "varchar", "medico_tratante": "varchar", "medicamento": "text", "nee": "varchar", "nee_tipo": "varchar",
}
PK = {"matricula": "id_matricula", "estudiante": "id_estudiante", "apoderado": "id_apoderado", "ficha_salud": "id_ficha"}


def J(obj):
    return Json(obj, dumps=lambda o: json.dumps(o, default=str, ensure_ascii=False))


def grupo_nivel(cod):
    try:
        return TIPOS_ENSENANZA[int(cod)][1]
    except (KeyError, TypeError, ValueError):
        return f"cod-{cod}"


class Registro:
    """Acumula los cambios de una carga para escribirlos al final (sige_carga_cambio + auditoria_matricula)."""

    def __init__(self):
        self.cambios, self.auditoria = [], []

    def add(self, tabla, pk, accion, antes, despues):
        self.cambios.append((tabla, pk, accion, antes, despues))
        if tabla == "matricula":
            self.auditoria.append((pk, "UPDATE" if accion in ("UPDATE", "ANULAR") else accion, antes, despues))


def update_guardado(cur, tabla, items, extra_set=""):
    """UPDATE masivo con guarda: solo cambia la fila si TODAVÍA tiene los valores 'antes' (nadie la tocó).
    items: [(pk, antes{col: valor}, despues{col: valor}, etiqueta)] -> los que sí se aplicaron."""
    pk_col = PK[tabla]
    grupos = defaultdict(list)
    for it in items:
        grupos[tuple(sorted(it[2]))].append(it)
    aplicadas = []
    for cols, grupo in grupos.items():
        sets = ", ".join(f"{c} = v.n_{c}" for c in cols) + extra_set
        cond = " AND ".join(f"t.{c} IS NOT DISTINCT FROM v.o_{c}" for c in cols)
        nombres = ", ".join(["pk"] + [f"n_{c}" for c in cols] + [f"o_{c}" for c in cols])
        tpl = "(" + ", ".join(["%s::bigint"] + [f"%s::{COL_TIPOS[c]}" for c in cols] * 2) + ")"
        filas = [(pk, *[d[c] for c in cols], *[a.get(c) for c in cols]) for pk, a, d, _e in grupo]
        sql = (f"UPDATE matriculas.{tabla} AS t SET {sets} FROM (VALUES %s) AS v({nombres}) "
               f"WHERE t.{pk_col} = v.pk AND {cond} RETURNING t.{pk_col}")
        ok = {r[0] for r in execute_values(cur, sql, filas, template=tpl, fetch=True, page_size=500)}
        aplicadas += [it for it in grupo if it[0] in ok]
    return aplicadas


# ------------------------------------------------------------------ capa cruda
def aterrizar_crudo(cur, ctx, inf_sige, inf_plan, f_plan):
    """Guarda el dato ORIGINAL de cada archivo (idempotente por hash). -> [{archivo, hash, id_importacion, filas, reutilizado}]"""
    paquetes = []
    por_archivo = defaultdict(list)
    for f in inf_sige.get("filas_crudas", []):
        por_archivo[(f["archivo"], f["hash_archivo"])].append(f)
    for a in inf_sige.get("archivos", []):
        if a.get("usado"):
            paquetes.append((a["archivo"], a["hash"], "NOMINA_XLS_HTML", por_archivo.get((a["archivo"], a["hash"]), []),
                             {c: v["encabezado"] for c, v in a["columnas"].items()}))
    if f_plan and inf_plan.get("filas_crudas"):
        paquetes.append((Path(f_plan).name, sha256_archivo(f_plan), "PLANILLA_XLSX", inf_plan["filas_crudas"],
                         {c: v["encabezado"] for c, v in inf_plan["columnas"].items()}))
    salida = []
    for nombre, h, tipo, filas, estructura in paquetes:
        cur.execute("SELECT id_importacion FROM sige_importacion WHERE hash_archivo = %s AND estado <> 'RECHAZADA'", (h,))
        ya = cur.fetchone()
        if ya:
            salida.append({"archivo": nombre, "hash": h, "id_importacion": ya[0], "filas": len(filas), "reutilizado": True})
            continue
        cur.execute(
            """INSERT INTO sige_importacion (rbd, id_establecimiento, anio, tipo_fuente, nombre_archivo, hash_archivo, id_usuario,
                   cargado_por, conservar_hasta, estado, total_filas, filas_ok, version_parser, detalle_estructura)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'CARGADA',%s,%s,'etl-v1',%s) RETURNING id_importacion""",
            (ctx["rbd"], ctx["id_est"], ctx["anio"], tipo, nombre[:255], h, ctx["id_usuario"], ctx["correo"],
             conservar_hasta(ctx["anio"]), len(filas), len(filas), J(estructura)))
        id_imp = cur.fetchone()[0]
        filas_sql = []
        for i, f in enumerate(filas, start=1):
            n = f["norm"]
            datos = dict(f["datos"], _fila_origen=f["nro_fila"], **({"_hoja": f["hoja"]} if f.get("hoja") else {}))
            filas_sql.append((id_imp, i, J(datos), (n["run_raw"] or "")[:40] or None, (n["run_norm"] or "")[:20] or None,
                              (n["nombres"] or "")[:120] or None, (n["apellido_paterno"] or "")[:80] or None,
                              (n["apellido_materno"] or "")[:80] or None, n["sexo"], n["fecha_nacimiento"], n["rbd"], n["anio"],
                              n["cod_ensenanza"], n["cod_grado"], (n["curso"] or "")[:60] or None, n["letra_curso"],
                              n["fecha_incorporacion"], n["fecha_retiro"], (n["estado"] or "")[:30] or None, bool(n["run_norm"])))
        execute_values(
            cur, """INSERT INTO sige_matricula_staging (id_importacion, nro_fila, datos_json, run_ipe_raw, run_ipe_norm, nombres,
                    apellido_paterno, apellido_materno, sexo, fecha_nacimiento, rbd, anio_escolar, cod_tipo_ensenanza, cod_grado,
                    curso, letra_curso, fecha_incorporacion, fecha_retiro, estado_sige, valido) VALUES %s""",
            filas_sql, template="(%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s,%s::date,%s,%s::int,%s::int,%s::int,%s,%s,%s::date,%s::date,%s,%s)",
            page_size=1000)
        salida.append({"archivo": nombre, "hash": h, "id_importacion": id_imp, "filas": len(filas), "reutilizado": False})
    return salida


# ------------------------------------------------------------------ ejecución del plan
def _folios(cur, id_est, anio):
    cur.execute("SELECT cod_tipo_ensenanza, curso, numero_correlativo FROM matriculas.matricula "
                "WHERE id_establecimiento = %s AND anio_escolar = %s", (id_est, anio))
    folios, maximos = set(), defaultdict(int)
    for cod, curso, n in cur.fetchall():
        folios.add((cod, curso, n))
        g = grupo_nivel(cod)
        maximos[g] = max(maximos[g], n or 0)
    return folios, maximos


def ejecutar(cur, ops, ctx):
    """Aplica el plan. -> (Registro, Counter de resultados). No hace commit."""
    reg, res = Registro(), Counter()
    por = defaultdict(list)
    for o in ops:
        por[o["op"]].append(o)
    ids_est = dict(ctx["conocidos"])
    ids_apod = {}

    nuevos = por["APODERADO_NUEVO"]
    if nuevos:
        filas = [(d["rut"], d["nombres"], d["apellido_paterno"], d["apellido_materno"], d["domicilio"], d["telefono"] or None,
                  d["correo_electronico"] or None, d.get("nivel_educacional")) for d in (o["datos"] for o in nuevos)]
        r = execute_values(cur, "INSERT INTO matriculas.apoderado (rut_pasaporte, nombres, apellido_paterno, apellido_materno, domicilio, "
                           "telefono, correo_electronico, nivel_educacional) VALUES %s ON CONFLICT (rut_pasaporte) DO NOTHING RETURNING id_apoderado, rut_pasaporte",
                           filas, fetch=True, page_size=500)
        creados = {rut: i for i, rut in r}
        for o in nuevos:
            if o["datos"]["rut"] in creados:
                ids_apod[o["clave_apod"]] = creados[o["datos"]["rut"]]
                reg.add("apoderado", ids_apod[o["clave_apod"]], "INSERT", None, {"rut_pasaporte": o["datos"]["rut"]})
                res["APODERADO_NUEVO"] += 1
        faltan = [o for o in nuevos if o["clave_apod"] not in ids_apod]
        if faltan:
            cur.execute("SELECT id_apoderado, rut_pasaporte FROM matriculas.apoderado WHERE rut_pasaporte = ANY(%s)",
                        ([o["datos"]["rut"] for o in faltan],))
            por_rut = {rut: i for i, rut in cur.fetchall()}
            for o in faltan:
                if o["datos"]["rut"] in por_rut:
                    ids_apod[o["clave_apod"]] = por_rut[o["datos"]["rut"]]
                    res["APODERADO_YA_EXISTIA"] += 1

    nuevos = por["ESTUDIANTE_NUEVO"]
    if nuevos:
        cols = ("run_ipe", "nombres", "apellido_paterno", "apellido_materno", "sexo", "fecha_nacimiento", "domicilio", "calle",
                "numero", "sector", "comuna", "correo_personal", "correo_institucional", "nombre_social", "identidad_genero",
                "nacionalidad", "pueblo_originario")
        filas = [tuple(o["datos"].get(c) for c in cols) for o in nuevos]
        r = execute_values(cur, f"INSERT INTO matriculas.estudiante ({', '.join(cols)}, fecha_actualizacion) VALUES %s "
                           "ON CONFLICT (run_ipe) DO NOTHING RETURNING id_estudiante, run_ipe",
                           filas, template="(%s,%s,%s,%s,%s,%s::date,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())", fetch=True, page_size=500)
        por_run = {run: i for i, run in r}
        for o in nuevos:
            run = o["datos"]["run_ipe"]
            if run in por_run:
                ids_est[o["clave"]] = por_run[run]
                reg.add("estudiante", por_run[run], "INSERT", None, {"run_ipe": run, "fecha_nacimiento": o["datos"]["fecha_nacimiento"]})
                res["ESTUDIANTE_NUEVO"] += 1
        faltan = [o for o in nuevos if o["clave"] not in ids_est]
        if faltan:
            cur.execute("SELECT id_estudiante, run_ipe FROM matriculas.estudiante WHERE run_ipe = ANY(%s)", ([o["datos"]["run_ipe"] for o in faltan],))
            por_run = {run: i for i, run in cur.fetchall()}
            for o in faltan:
                if o["datos"]["run_ipe"] in por_run:
                    ids_est[o["clave"]] = por_run[o["datos"]["run_ipe"]]
                    res["ESTUDIANTE_YA_EXISTIA"] += 1

    folios, maximos = _folios(cur, ctx["id_est"], ctx["anio"])
    filas, vistos = [], {}
    for o in sorted(por["MATRICULA_NUEVA"], key=lambda x: x["orden"]):
        d, ide = o["datos"], o["id_estudiante"] or ids_est.get(o["clave"])
        if ide is None:
            res["MATRICULA_SIN_ESTUDIANTE"] += 1
            continue
        if usa_correlativo_ede(ctx["anio"]):
            numero = siguiente_correlativo_ede(cur, ctx["id_est"], ctx["anio"], d["cod_tipo_ensenanza"])
        else:
            g = grupo_nivel(d["cod_tipo_ensenanza"])
            maximos[g] += 1
            numero = maximos[g]
        folios.add((d["cod_tipo_ensenanza"], d["curso"], numero))
        fila = (numero, ctx["anio"], ide, ctx["id_est"], d["fecha_matricula"], d["fecha_ingreso_curso"], d["nivel_ensenanza"],
                d["curso"], d["estado"], d["fecha_retiro"], d["motivo_retiro"], d["cod_tipo_ensenanza"], d["cod_grado"],
                d["letra_curso"], ctx["id_usuario"])
        filas.append(fila)
        vistos[ide] = (fila, d)
    if filas:
        r = execute_values(cur, "INSERT INTO matriculas.matricula (numero_correlativo, anio_escolar, id_estudiante, id_establecimiento, "
                           "fecha_matricula, fecha_ingreso_curso, nivel_ensenanza, curso, estado, fecha_retiro, motivo_retiro, "
                           "cod_tipo_ensenanza, cod_grado, letra_curso, id_usuario_ejecutor) VALUES %s RETURNING id_matricula, id_estudiante",
                           filas, template="(%s,%s,%s,%s,%s::date,%s::date,%s,%s,%s,%s::date,%s,%s::int,%s::int,%s,%s)",
                           fetch=True, page_size=500)
        for id_mat, ide in r:
            fila, d = vistos[ide]
            reg.add("matricula", id_mat, "INSERT", None, {"id_estudiante": ide, "numero_correlativo": fila[0], "curso": d["curso"],
                                                          "estado": d["estado"], "fecha_retiro": d["fecha_retiro"], "motivo_retiro": d["motivo_retiro"]})
            res["MATRICULA_NUEVA"] += 1

    # --- actualizaciones de matrícula (retiro / curso / completar)
    rgm_por_mat = {r["id_matricula"]: r for r in ctx["R"].values()}
    items = []
    for o in por["MATRICULA_RETIRO"] + por["MATRICULA_COMPLETAR"]:
        items.append((o["id_matricula"], dict(o["antes"]), dict(o["despues"]), o["op"]))
    for o in por["MATRICULA_CURSO"] + por["MATRICULA_REACTIVAR"]:
        a, d = dict(o["antes"]), dict(o["despues"])
        actual = rgm_por_mat[o["id_matricula"]].get("numero_correlativo")
        nuevo = actual
        cambio = (o["cod_antes"], a["curso"]) != (o["cod_nuevo"], d["curso"])
        if cambio and usa_correlativo_ede(ctx["anio"]):
            nuevo = correlativo_tras_cambio_curso(cur, ctx["id_est"], ctx["anio"], o["cod_antes"], o["cod_nuevo"], actual)
        elif cambio and (grupo_nivel(o["cod_antes"]) != grupo_nivel(o["cod_nuevo"]) or (o["cod_nuevo"], d["curso"], actual) in folios):
            g = grupo_nivel(o["cod_nuevo"])
            maximos[g] += 1
            nuevo = maximos[g]
        if nuevo != actual:
            a["numero_correlativo"], d["numero_correlativo"] = actual, nuevo
        folios.discard((o["cod_antes"], a["curso"], actual))
        folios.add((o["cod_nuevo"], d["curso"], nuevo))
        items.append((o["id_matricula"], a, d, o["op"]))
    aplicadas = update_guardado(cur, "matricula", items)
    for pk, a, d, etiqueta in aplicadas:
        reg.add("matricula", pk, "UPDATE", a, d)
        res[etiqueta] += 1
    res["OMITIDOS_POR_CAMBIO_CONCURRENTE"] += len(items) - len(aplicadas)

    # --- ficha del estudiante y apoderados
    for tabla, op, extra in (("estudiante", "ESTUDIANTE_COMPLETAR", ", fecha_actualizacion = now()"), ("apoderado", "APODERADO_COMPLETAR", "")):
        clave_id = "id_estudiante" if tabla == "estudiante" else "id_apoderado"
        its = [(o[clave_id], dict(o["antes"]), dict(o["despues"]), op) for o in por[op]]
        if its:
            aplicadas = update_guardado(cur, tabla, its, extra)
            for pk, a, d, etiqueta in aplicadas:
                reg.add(tabla, pk, "UPDATE", a, d)
                res[etiqueta] += 1
            res["OMITIDOS_POR_CAMBIO_CONCURRENTE"] += len(its) - len(aplicadas)
    its = []
    for o in por["APODERADO_VINCULAR"]:
        ide = o["id_estudiante"] or ids_est.get(o["clave"])
        ida = o.get("id_apoderado") or ids_apod.get(o.get("clave_apod"))
        if ide and ida:
            col = "id_apoderado_principal" if o["rol"] == "principal" else "id_apoderado_suplente"
            its.append((ide, {col: None}, {col: ida}, "APODERADO_VINCULAR"))
    if its:
        for pk, a, d, etiqueta in update_guardado(cur, "estudiante", its, ", fecha_actualizacion = now()"):
            reg.add("estudiante", pk, "UPDATE", a, d)
            res[etiqueta] += 1

    nuevas = [(ids_est.get(o["clave"]) if o["id_estudiante"] is None else o["id_estudiante"], o["datos"]) for o in por["FICHA_NUEVA"]]
    nuevas = [(i, d) for i, d in nuevas if i]
    if nuevas:
        r = execute_values(cur, f"INSERT INTO matriculas.ficha_salud (id_estudiante, {', '.join(SALUD)}, fecha_actualizacion) VALUES %s "
                           "ON CONFLICT (id_estudiante) DO NOTHING RETURNING id_ficha, id_estudiante",
                           [(i, *[d.get(c) for c in SALUD]) for i, d in nuevas], template="(" + ",".join(["%s"] * (len(SALUD) + 1)) + ",now())",
                           fetch=True, page_size=500)
        datos_por_est = dict(nuevas)
        for id_ficha, ide in r:
            reg.add("ficha_salud", id_ficha, "INSERT", None, dict(datos_por_est[ide], id_estudiante=ide))
            res["FICHA_NUEVA"] += 1
    its = [(o["id_ficha"], dict(o["antes"]), dict(o["despues"]), "FICHA_COMPLETAR") for o in por["FICHA_COMPLETAR"]]
    if its:
        for pk, a, d, etiqueta in update_guardado(cur, "ficha_salud", its, ", fecha_actualizacion = now()"):
            reg.add("ficha_salud", pk, "UPDATE", a, d)
            res[etiqueta] += 1
    return reg, res


def reclasificar_traslados(cur, anio, reg):
    """Un 'Desvinculado del SLEP' cuyo alumno quedó vigente en otro colegio del SLEP pasa a 'Traslado' (carga en cualquier orden)."""
    cur.execute(
        """SELECT m.id_matricula FROM matriculas.matricula m
           WHERE m.anio_escolar = %s AND m.motivo_retiro = %s AND EXISTS (
             SELECT 1 FROM matriculas.matricula o WHERE o.id_estudiante = m.id_estudiante AND o.anio_escolar = m.anio_escolar
               AND o.id_establecimiento <> m.id_establecimiento AND o.estado IN ('Activa','Promovido','Repitente') AND o.fecha_retiro IS NULL)""",
        (anio, MOTIVO_DESVINCULADO))
    its = [(i, {"motivo_retiro": MOTIVO_DESVINCULADO}, {"motivo_retiro": MOTIVO_TRASLADO}, "RECLASIFICADO_TRASLADO") for (i,) in cur.fetchall()]
    n = 0
    for pk, a, d, _e in update_guardado(cur, "matricula", its):
        reg.add("matricula", pk, "UPDATE", a, d)
        n += 1
    return n


def escribir_registro(cur, id_carga, id_usuario, reg):
    if reg.cambios:
        execute_values(cur, "INSERT INTO sige_carga_cambio (id_carga, tabla, pk, accion, antes, despues) VALUES %s",
                       [(id_carga, t, pk, a, J(an), J(de)) for t, pk, a, an, de in reg.cambios],
                       template="(%s,%s,%s,%s,%s::jsonb,%s::jsonb)", page_size=1000)
    if reg.auditoria:
        execute_values(cur, "INSERT INTO matriculas.auditoria_matricula (id_matricula, accion, id_usuario, datos_anteriores, datos_nuevos) VALUES %s",
                       [(pk, a, id_usuario, J(an), J(de)) for pk, a, an, de in reg.auditoria],
                       template="(%s,%s,%s,%s::jsonb,%s::jsonb)", page_size=1000)


# ------------------------------------------------------------------ orquestación
def _usuario(cur, correo):
    cur.execute("SELECT id_usuario FROM matriculas.usuario WHERE lower(email_institucional) = lower(%s) AND activo", (correo,))
    fila = cur.fetchone()
    if not fila:
        raise SystemExit(f"El usuario {correo} no existe o está inactivo en matriculas.usuario")
    return fila[0]


def indice_vigentes_sige(base: Path, anio: int):
    """{clave: {rbd}} de alumnos vigentes en SIGE en TODOS los colegios de la carpeta (detecta traslados entre colegios)."""
    cross = {}
    for d in sorted(p for p in base.iterdir() if p.is_dir() and p.name.isdigit()):
        f_sige, _p, _a = descubrir_archivos(d)
        if not f_sige:
            continue
        S, _dup, _inf = leer_sige(f_sige)
        for k, s in S.items():
            if not s["retirado"]:
                cross.setdefault(k, set()).add(d.name)
    return cross


def escribir_lista_revisar(destino: Path, revisar):
    destino.mkdir(parents=True, exist_ok=True)
    with abrir_escritura(destino / "lista_revisar.csv", encoding="utf-8-sig", newline="") as fh:
        import csv
        w = csv.writer(fh)
        w.writerow(["tipo", "rut_cuerpo", "nombre", "curso", "detalle"])
        for x in sorted(revisar, key=lambda x: (x["tipo"], x["nombre"])):
            w.writerow([x["tipo"], x["clave"], x["nombre"], x["curso"], x["detalle"]])


def procesar_colegio(rbd, anio, base, correo, aplicar, cross_sige=None, salida=None, con_crudo=True, conn_externa=None):
    from database import get_db_connection
    inicio = time.time()
    f_sige, f_plan, avisos = descubrir_archivos(base / str(rbd))
    if not f_sige:
        raise SystemExit(f"RBD {rbd}: no hay nómina SIGE (.xls); SIGE es obligatorio")
    S, dup, inf_s = leer_sige(f_sige, con_crudo=con_crudo)
    if not S:
        raise SystemExit(f"RBD {rbd}: SIGE no utilizable: {inf_s.get('motivo')}")
    P, inf_p = leer_planilla(f_plan, con_crudo=con_crudo) if f_plan else ({}, {"utilizable": False, "columnas": {}})

    conn = conn_externa or get_db_connection()          # conn_externa: pruebas, el que llama decide commit/rollback
    cur = conn.cursor()
    try:
        cur.execute("SET LOCAL statement_timeout = 0")
        id_est, nombre_est = id_establecimiento_de_rbd(cur, rbd)
        if id_est is None:
            raise SystemExit(f"RBD {rbd} no existe en matriculas.establecimiento")
        id_usuario = _usuario(cur, correo)
        R = leer_rgm(cur, id_est, anio)
        conocidos = leer_estudiantes_conocidos(cur)
        snap = leer_snapshot(cur, conocidos, set(S) | set(R))
        cross = {k: set(v) for k, v in leer_vigentes_otros_colegios(cur, anio).items()}
        for k, v in (cross_sige or {}).items():
            cross.setdefault(k, set()).update(v)
        ops, revisar, stats = planificar(S, P, R, conocidos, snap, leer_apoderados(cur), cross, rbd, anio, dup=dup)

        ctx = {"rbd": str(rbd), "id_est": id_est, "anio": anio, "id_usuario": id_usuario, "correo": correo, "conocidos": conocidos, "R": R}
        cur.execute("INSERT INTO sige_carga (rbd, id_establecimiento, anio, id_usuario, correo, protegido) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id_carga",
                    (str(rbd), id_est, anio, id_usuario, correo, stats["protegido"]))
        id_carga = cur.fetchone()[0]
        crudo = aterrizar_crudo(cur, ctx, inf_s, inf_p, f_plan) if con_crudo else []
        reg, res = ejecutar(cur, ops, ctx)
        res["RECLASIFICADO_TRASLADO"] += reclasificar_traslados(cur, anio, reg)
        escribir_registro(cur, id_carga, id_usuario, reg)
        resumen = {"plan": stats, "aplicado": dict(res), "cambios_registrados": len(reg.cambios), "archivos_crudos": crudo,
                   "segundos": round(time.time() - inicio, 1)}
        cur.execute("UPDATE sige_carga SET estado = 'COMPLETADA', fecha_fin = now(), resumen = %s::jsonb, archivos = %s::jsonb WHERE id_carga = %s",
                    (J(resumen), J(crudo), id_carga))
        if crudo:
            cur.execute("UPDATE sige_importacion SET estado = 'APLICADA' WHERE id_importacion = ANY(%s)", ([c["id_importacion"] for c in crudo],))
        if conn_externa is None:
            conn.commit() if aplicar else conn.rollback()
    except BaseException:
        if conn_externa is None:
            conn.rollback()
        raise
    finally:
        cur.close()
        if conn_externa is None:
            conn.close()
    if salida:
        escribir_lista_revisar(salida / str(anio) / str(rbd), revisar)
    info = {"alumnos_sige": len(S), "alumnos_planilla": len(P), "en_rgm": len(R), "retirados_sige": sum(1 for s in S.values() if s["retirado"]),
            "planilla_utilizable": bool(inf_p.get("utilizable")), "desalineados": inf_p.get("desalineados", []),
            "hojas_planilla": [h["hoja"] for h in inf_p.get("hojas", []) if h.get("alumnos_nuevos")],
            "archivos_sige": [{"archivo": a["archivo"], "filas": a["filas"], "codigos": a["codigos"], "usado": a["usado"]} for a in inf_s.get("archivos", [])]}
    return {"rbd": rbd, "nombre": nombre_est, "id_carga": id_carga if (aplicar or conn_externa is not None) else None, "aplicado": aplicar, "stats": stats,
            "res": dict(res), "cambios": len(reg.cambios), "crudo": crudo, "avisos": avisos + inf_s.get("avisos", []), "info": info,
            "seg": round(time.time() - inicio, 1)}


# ------------------------------------------------------------------ reversa
def revertir(id_carga, correo, aplicar, conn_externa=None):
    from database import get_db_connection
    conn = conn_externa or get_db_connection()
    cur = conn.cursor()
    try:
        id_usuario = _usuario(cur, correo)
        cur.execute("SELECT estado, rbd, id_establecimiento, anio FROM sige_carga WHERE id_carga = %s", (id_carga,))
        fila = cur.fetchone()
        if not fila or fila[0] != "COMPLETADA":
            raise SystemExit(f"La carga {id_carga} no existe o no está COMPLETADA (estado: {fila[0] if fila else '-'})")
        _estado, rbd, id_est, anio = fila
        cur.execute("INSERT INTO sige_carga (rbd, id_establecimiento, anio, id_usuario, correo, revierte_a) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id_carga",
                    (rbd, id_est, anio, id_usuario, correo, id_carga))
        id_nueva = cur.fetchone()[0]
        cur.execute("SELECT tabla, pk, accion, antes, despues FROM sige_carga_cambio WHERE id_carga = %s ORDER BY id_cambio DESC", (id_carga,))
        cambios = cur.fetchall()
        reg, res = Registro(), Counter()
        por_tabla = defaultdict(list)
        for tabla, pk, accion, antes, despues in cambios:
            if accion == "UPDATE":
                por_tabla[tabla].append((pk, dict(despues), dict(antes), "REVERTIDO"))      # esperado=despues, nuevo=antes
            elif accion == "INSERT" and tabla == "matricula":
                por_tabla["_anular"].append(pk)
            elif accion == "INSERT" and tabla == "ficha_salud":
                por_tabla["_borrar_ficha"].append(pk)
            elif accion == "INSERT":
                res[f"{tabla.upper()}_CREADO_SE_CONSERVA"] += 1
        for tabla in ("matricula", "estudiante", "apoderado", "ficha_salud"):
            if por_tabla[tabla]:
                extra = ", fecha_actualizacion = now()" if tabla in ("estudiante", "ficha_salud") else ""
                aplicadas = update_guardado(cur, tabla, por_tabla[tabla], extra)
                for pk, esperado, restaurado, _e in aplicadas:
                    reg.add(tabla, pk, "UPDATE", esperado, restaurado)
                res[f"{tabla.upper()}_RESTAURADO"] += len(aplicadas)
                res[f"{tabla.upper()}_NO_RESTAURADO_CAMBIO_POSTERIOR"] += len(por_tabla[tabla]) - len(aplicadas)
        if por_tabla["_anular"]:
            cur.execute("UPDATE matriculas.matricula SET estado = 'Anulada' WHERE id_matricula = ANY(%s) AND estado <> 'Anulada' RETURNING id_matricula",
                        (por_tabla["_anular"],))
            for (pk,) in cur.fetchall():
                reg.add("matricula", pk, "ANULAR", {"estado": "(creada por la carga)"}, {"estado": "Anulada"})
                res["MATRICULA_ANULADA"] += 1
        if por_tabla["_borrar_ficha"]:
            cur.execute("DELETE FROM matriculas.ficha_salud WHERE id_ficha = ANY(%s) RETURNING id_ficha", (por_tabla["_borrar_ficha"],))
            for (pk,) in cur.fetchall():
                reg.add("ficha_salud", pk, "DELETE", {"creada_por_carga": id_carga}, None)
                res["FICHA_ELIMINADA"] += 1
        escribir_registro(cur, id_nueva, id_usuario, reg)
        cur.execute("UPDATE sige_carga SET estado = 'COMPLETADA', fecha_fin = now(), resumen = %s::jsonb WHERE id_carga = %s", (J(dict(res)), id_nueva))
        cur.execute("UPDATE sige_carga SET estado = 'REVERTIDA' WHERE id_carga = %s", (id_carga,))
        if conn_externa is None:
            conn.commit() if aplicar else conn.rollback()
    except BaseException:
        if conn_externa is None:
            conn.rollback()
        raise
    finally:
        cur.close()
        if conn_externa is None:
            conn.close()
    return dict(res)


def _imprimir(r):
    modo = "APLICADA" if r["aplicado"] else "SIMULACIÓN (nada se guardó)"
    print(f"\n=== RBD {r['rbd']} · {r['nombre']} · {modo} · {r['seg']}s")
    for a in r["avisos"]:
        print(f"  AVISO: {a}")
    print("  Plan :", ", ".join(f"{k}={v}" for k, v in sorted(r["stats"]["ops"].items())) or "(sin cambios)")
    print("  Hecho:", ", ".join(f"{k}={v}" for k, v in sorted(r["res"].items())) or "(nada)")
    print("  Para revisar:", ", ".join(f"{k}={v}" for k, v in sorted(r["stats"]["revisar"].items())) or "(nada)")
    if r["stats"]["protegido"]:
        print("  Colegio PROTEGIDO: no se aplican retiros ni cambios de curso sobre alumnos existentes")
    print(f"  Cambios registrados: {r['cambios']} · carga #{r['id_carga']}" if r["aplicado"] else f"  Cambios que se registrarían: {r['cambios']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Carga SIGE -> RGM (simulación por defecto)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--rbd")
    g.add_argument("--todos", action="store_true")
    g.add_argument("--revertir", type=int, metavar="ID_CARGA")
    ap.add_argument("--anio", type=int, default=2026)
    ap.add_argument("--base")
    ap.add_argument("--correo", default=CORREO_DEFECTO)
    ap.add_argument("--apply", action="store_true", help="aplica de verdad (sin esto es una simulación)")
    ap.add_argument("--sin-crudo", action="store_true")
    ap.add_argument("--sin-cruce", action="store_true", help="no leer los demás colegios para distinguir traslados")
    a = ap.parse_args(argv)
    if a.revertir:
        print(revertir(a.revertir, a.correo, a.apply))
        return
    base = Path(a.base) if a.base else config.carpeta_entrada(a.anio)
    rbds = [a.rbd] if a.rbd else sorted((d.name for d in base.iterdir() if d.is_dir() and d.name.isdigit()), key=lambda x: (len(x), x))
    cross = None if a.sin_cruce else indice_vigentes_sige(base, a.anio)
    for rbd in rbds:
        try:
            _imprimir(procesar_colegio(rbd, a.anio, base, a.correo, a.apply, cross, config.SALIDA_DEFECTO, not a.sin_crudo))
        except SystemExit as e:
            print(f"\n=== RBD {rbd}: NO PROCESADO: {e}")
        except Exception as e:
            print(f"\n=== RBD {rbd}: ERROR: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
