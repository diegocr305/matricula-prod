# services/sige_ws/asistencia_envio.py
"""Armado del envío de asistencia a SIGE desde `asistencia_diaria` (steering 21 y 22).
Reglas: solo el mes en curso (SIGE rechaza meses rezagados), solo días lectivos, solo días tomados
(`asistencia_diaria_curso`, id_bloque 0). Los alumnos sin RUN utilizable (IPE) se omiten y se cuentan: nunca se
envían con un RUN inventado. Las funciones puras se prueban sin BD; la capa de BD es delgada."""
from collections import OrderedDict
from datetime import date
from typing import Optional

from services import asistencia_diaria_service as ads
from services.modulo_academico import exigir_tablas
from services.sige_ws.errores import EnvioNoPermitido, FechaFueraDeMesEnCurso
from services.sige_ws.xml_builders import partir_run

TABLAS = ("curso", "asistencia_diaria", "asistencia_diaria_curso")


# ---------------------------------------------------------------- reglas puras
def validar_fecha_mes_en_curso(fecha: date, hoy: Optional[date] = None) -> None:
    """SIGE solo recibe asistencia del año y mes en curso (Especificaciones, pág. 18)."""
    hoy = hoy or date.today()
    if (fecha.year, fecha.month) != (hoy.year, hoy.month):
        raise FechaFueraDeMesEnCurso(
            f"SIGE solo acepta asistencia del mes en curso ({hoy.month:02d}/{hoy.year}); "
            f"la fecha {fecha.isoformat()} queda fuera."
        )


def clasificar_alumnos(alumnos: list, estados: dict) -> dict:
    """alumnos: [{id_estudiante, run, nombre}]; estados: {id_estudiante: 'P'|'A'}.
    Devuelve presentes/ausentes como [(numero, dv)], los omitidos sin RUN y cuántos no tienen registro."""
    presentes, ausentes, omitidos, sin_registro = [], [], [], 0
    for a in alumnos:
        estado = estados.get(a["id_estudiante"])
        if estado not in ("P", "A"):
            sin_registro += 1
            continue
        run = partir_run(a.get("run"))
        if run is None:
            omitidos.append({"id_estudiante": a["id_estudiante"], "nombre": a.get("nombre") or "", "motivo": "sin RUN (IPE o RUN inválido)"})
            continue
        (presentes if estado == "P" else ausentes).append(run)
    return {"presentes": presentes, "ausentes": ausentes, "omitidos_sin_run": omitidos, "sin_registro": sin_registro}


def agrupar_por_grado(items: list) -> list:
    """Agrupa cursos ya preparados por (rbd, anio, tipo, grado) con todas sus letras, el grano que define SIGE.
    item: {id_curso, id_establecimiento, rbd, anio, cod_tipo_ensenanza, cod_grado, letra, presentes, ausentes,
           omitidos_sin_run, sin_registro}."""
    grupos: "OrderedDict[tuple, dict]" = OrderedDict()
    for it in sorted(items, key=lambda i: (i["cod_tipo_ensenanza"], i["cod_grado"], i["letra"])):
        clave = (it["rbd"], it["anio"], it["cod_tipo_ensenanza"], it["cod_grado"])
        g = grupos.setdefault(clave, {
            "id_establecimiento": it["id_establecimiento"], "rbd": it["rbd"], "anio": it["anio"],
            "cod_tipo_ensenanza": it["cod_tipo_ensenanza"], "cod_grado": it["cod_grado"],
            "cursos": [], "id_cursos": [], "omitidos_sin_run": [], "sin_registro": 0,
        })
        g["cursos"].append({"letra": it["letra"], "presentes": it["presentes"], "ausentes": it["ausentes"]})
        g["id_cursos"].append(it["id_curso"])
        g["omitidos_sin_run"].extend(it["omitidos_sin_run"])
        g["sin_registro"] += it["sin_registro"]
    return list(grupos.values())


def resumen_grupo(g: dict) -> dict:
    """Resumen sin RUN de los alumnos (para respuesta y bitácora)."""
    return {
        "rbd": g["rbd"], "cod_tipo_ensenanza": g["cod_tipo_ensenanza"], "cod_grado": g["cod_grado"],
        "letras": [c["letra"] for c in g["cursos"]], "id_cursos": g["id_cursos"],
        "presentes": sum(len(c["presentes"]) for c in g["cursos"]),
        "ausentes": sum(len(c["ausentes"]) for c in g["cursos"]),
        "omitidos_sin_run": len(g["omitidos_sin_run"]), "sin_registro": g["sin_registro"],
    }


# ---------------------------------------------------------------- capa de BD
def _rbd(cur, id_establecimiento: int) -> str:
    cur.execute("SELECT rbd FROM matriculas.establecimiento WHERE id_establecimiento = %s", (id_establecimiento,))
    f = cur.fetchone()
    if not f or not str(f[0] or "").strip():
        raise EnvioNoPermitido("El establecimiento no tiene RBD registrado.")
    return str(f[0]).strip()


def preparar_curso(cur, curso: dict, fecha: date, hoy: Optional[date] = None) -> dict:
    """Verifica y arma los datos de un curso para una fecha. Lanza FechaFueraDeMesEnCurso o EnvioNoPermitido."""
    validar_fecha_mes_en_curso(fecha, hoy)
    etiqueta = curso.get("curso_etiqueta") or f"curso {curso['id_curso']}"
    if curso["anio"] != fecha.year:
        raise EnvioNoPermitido(f"{etiqueta}: el curso es del año escolar {curso['anio']}, no del {fecha.year}.")
    if not (curso.get("letra") or "").strip():
        raise EnvioNoPermitido(f"{etiqueta}: el curso no tiene letra y SIGE la exige.")
    exigir_tablas(cur, *TABLAS)
    ctx = ads._contexto(cur, curso)
    motivo = ads._motivo(ctx, curso, fecha)
    if motivo is not None:
        raise EnvioNoPermitido(f"{etiqueta}: {fecha.isoformat()} es un día no lectivo ({motivo}); no se envía.")
    cur.execute(
        "SELECT 1 FROM matriculas.asistencia_diaria_curso WHERE id_curso = %s AND fecha = %s AND id_bloque = 0",
        (curso["id_curso"], fecha),
    )
    if cur.fetchone() is None:
        raise EnvioNoPermitido(f"{etiqueta}: la asistencia del {fecha.isoformat()} no fue tomada.")
    cur.execute(
        "SELECT id_estudiante, estado FROM matriculas.asistencia_diaria WHERE id_curso = %s AND fecha = %s AND id_bloque = 0",
        (curso["id_curso"], fecha),
    )
    estados = {r[0]: r[1] for r in cur.fetchall()}
    alumnos = ads.alumnos_del_curso_en_fecha(cur, curso, fecha)
    clasif = clasificar_alumnos(alumnos, estados)
    if not clasif["presentes"] and not clasif["ausentes"]:
        raise EnvioNoPermitido(f"{etiqueta}: no hay alumnos con RUN y asistencia registrada para enviar.")
    return {
        "id_curso": curso["id_curso"], "id_establecimiento": curso["id_establecimiento"],
        "rbd": _rbd(cur, curso["id_establecimiento"]), "anio": curso["anio"],
        "cod_tipo_ensenanza": curso["cod_tipo_ensenanza"], "cod_grado": curso["cod_grado"],
        "letra": curso["letra"].strip().upper(), "curso": etiqueta, **clasif,
    }


def preparar_cursos(cur, cursos: list, fecha: date, hoy: Optional[date] = None) -> tuple:
    """(items listos, rechazados[{id_curso, curso, motivo}]). Un rechazo no impide enviar los demás cursos."""
    items, rechazados = [], []
    for c in cursos:
        try:
            items.append(preparar_curso(cur, c, fecha, hoy))
        except (EnvioNoPermitido, FechaFueraDeMesEnCurso) as e:
            if isinstance(e, FechaFueraDeMesEnCurso):
                raise
            rechazados.append({"id_curso": c["id_curso"], "curso": c.get("curso_etiqueta"), "motivo": str(e)})
    return items, rechazados
