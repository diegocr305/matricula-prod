# services/calendario_service.py
"""Calendario escolar del colegio: calendario regional + régimen + modificaciones con REX (steering 21).
Las reglas de día lectivo son puras y viven en calendario_escolar.py; aquí solo se leen/escriben las tablas."""
from datetime import date, timedelta
from typing import Optional

from fastapi import HTTPException

import calendario_escolar as cal
from database import get_db_connection
from services.modulo_academico import exigir_tablas

REGION_DEFECTO = "valparaiso"
TABLAS = ("calendario_periodo", "calendario_dia_especial", "colegio_regimen", "calendario_modificacion")

REGIMEN_POR_DEFECTO = {
    "configurado": False, "regimen": "semestral", "con_jec": True, "epja": False,
    "receso_invierno_trimestral": False, "rex_numero": None,
}


def _iso(d) -> Optional[str]:
    return d.isoformat() if d else None


def leer_regimen(cur, id_establecimiento: int, anio: int) -> dict:
    cur.execute(
        "SELECT regimen, con_jec, epja, receso_invierno_trimestral, rex_numero "
        "FROM matriculas.colegio_regimen WHERE id_establecimiento = %s AND anio = %s",
        (id_establecimiento, anio),
    )
    f = cur.fetchone()
    if not f:
        return dict(REGIMEN_POR_DEFECTO)
    return {"configurado": True, "regimen": f[0], "con_jec": bool(f[1]), "epja": bool(f[2]),
            "receso_invierno_trimestral": bool(f[3]), "rex_numero": f[4]}


def leer_datos_regionales(cur, anio: int, region: str = REGION_DEFECTO):
    cur.execute(
        "SELECT hito, fecha_inicio, fecha_fin, regimen, con_jec, descripcion "
        "FROM matriculas.calendario_periodo WHERE anio = %s AND region = %s ORDER BY fecha_inicio",
        (anio, region),
    )
    periodos = [
        {"hito": r[0], "fecha_inicio": r[1], "fecha_fin": r[2], "regimen": r[3], "con_jec": r[4], "descripcion": r[5]}
        for r in cur.fetchall()
    ]
    cur.execute(
        "SELECT fecha, tipo, regimen, con_jec, cod_grado_desde, cod_grado_hasta, descripcion "
        "FROM matriculas.calendario_dia_especial WHERE anio = %s AND region = %s ORDER BY fecha",
        (anio, region),
    )
    especiales = [
        {"fecha": r[0], "tipo": r[1], "regimen": r[2], "con_jec": r[3],
         "cod_grado_desde": r[4], "cod_grado_hasta": r[5], "descripcion": r[6]}
        for r in cur.fetchall()
    ]
    return periodos, especiales


def leer_modificaciones(cur, id_establecimiento: int, anio: int) -> list:
    cur.execute(
        "SELECT id, fecha, cod_tipo_ensenanza, cod_grado, letra, trabajado, motivo, rex_numero, rex_fecha "
        "FROM matriculas.calendario_modificacion WHERE id_establecimiento = %s AND anio = %s "
        "ORDER BY fecha, id",
        (id_establecimiento, anio),
    )
    return [
        {"id": r[0], "fecha": r[1], "cod_tipo_ensenanza": r[2], "cod_grado": r[3], "letra": r[4],
         "trabajado": r[5], "motivo": r[6], "rex_numero": r[7], "rex_fecha": r[8]}
        for r in cur.fetchall()
    ]


def cargar_contexto(cur, id_establecimiento: int, anio: int, region: str = REGION_DEFECTO) -> dict:
    """Todo lo necesario para decidir si un día es lectivo en un colegio (lo reutiliza la asistencia diaria)."""
    exigir_tablas(cur, *TABLAS)
    reg = leer_regimen(cur, id_establecimiento, anio)
    periodos, especiales = leer_datos_regionales(cur, anio, region)
    return {
        "regimen": reg, "periodos": periodos, "dias_especiales": especiales,
        "modificaciones": leer_modificaciones(cur, id_establecimiento, anio),
    }


def motivo_no_lectivo_en(ctx: dict, fecha: date, cod_tipo_ensenanza=None, cod_grado=None, letra=None) -> Optional[str]:
    """Motivo por el que `fecha` no es lectivo para el colegio (y curso, si se indica), o None si lo es."""
    r = ctx["regimen"]
    return cal.motivo_no_lectivo(
        fecha, r["regimen"], r["con_jec"], ctx["periodos"], ctx["dias_especiales"], ctx["modificaciones"],
        cod_grado, epja=r["epja"], receso_trimestral=bool(r["receso_invierno_trimestral"]),
        cod_tipo_ensenanza=cod_tipo_ensenanza, letra=letra,
    )

def obtener_calendario(id_establecimiento: int, anio: int, cod_tipo_ensenanza=None, cod_grado=None, letra=None) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        ctx = cargar_contexto(cur, id_establecimiento, anio)
        if not ctx["periodos"] and not ctx["dias_especiales"]:
            raise HTTPException(
                status_code=404,
                detail=f"No hay calendario regional cargado para {anio}. Falta correr produccion/11_cargar_calendario_{anio}.py.",
            )
        dias, por_mes = [], {m: 0 for m in range(1, 13)}
        descripciones = {}
        for d in ctx["dias_especiales"]:
            descripciones.setdefault(d["fecha"], d.get("descripcion"))
        f = date(anio, 1, 1)
        while f.year == anio:
            motivo = motivo_no_lectivo_en(ctx, f, cod_tipo_ensenanza, cod_grado, letra)
            if motivo is None:
                por_mes[f.month] += 1
            tipo = motivo
            if motivo is None:
                especial = [d["tipo"] for d in ctx["dias_especiales"] if d["fecha"] == f]
                tipo = "cambio_actividad_con_asistencia" if "cambio_actividad_con_asistencia" in especial else None
            if motivo is not None or tipo is not None:
                dias.append({
                    "fecha": f.isoformat(), "lectivo": motivo is None, "tipo": tipo,
                    "etiqueta": cal.ETIQUETAS_TIPO.get(tipo or "", ""), "descripcion": descripciones.get(f),
                })
            f += timedelta(days=1)
        inicio = next((p["fecha_inicio"] for p in ctx["periodos"] if p["hito"] == "inicio_clases"), None)
        return {
            "anio": anio, "id_establecimiento": id_establecimiento, "regimen": ctx["regimen"],
            "hitos": [
                {"hito": p["hito"], "fecha_inicio": _iso(p["fecha_inicio"]), "fecha_fin": _iso(p["fecha_fin"]),
                 "regimen": p["regimen"], "con_jec": p["con_jec"], "descripcion": p["descripcion"]}
                for p in ctx["periodos"]
            ],
            "inicio_clases": _iso(inicio),
            "dias_no_lectivos_o_especiales": dias,
            "dias_trabajados_por_mes": {str(m): n for m, n in por_mes.items()},
            "dias_trabajados_total": sum(por_mes.values()),
            "modificaciones": [
                {**m, "fecha": _iso(m["fecha"]), "rex_fecha": _iso(m["rex_fecha"])} for m in ctx["modificaciones"]
            ],
        }
    finally:
        cur.close()
        conn.close()


def obtener_regimen(id_establecimiento: int, anio: int) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "colegio_regimen")
        return {"anio": anio, "id_establecimiento": id_establecimiento, **leer_regimen(cur, id_establecimiento, anio)}
    finally:
        cur.close()
        conn.close()


def _exigir_establecimiento(cur, id_establecimiento: int) -> None:
    cur.execute("SELECT 1 FROM matriculas.establecimiento WHERE id_establecimiento = %s", (id_establecimiento,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="El establecimiento no existe.")


def guardar_regimen(id_establecimiento: int, anio: int, regimen: str, con_jec: bool, epja: bool,
                    receso_invierno_trimestral: bool, rex_numero: Optional[str], id_usuario) -> dict:
    if regimen not in cal.REGIMENES:
        raise HTTPException(status_code=422, detail="El régimen debe ser 'semestral' o 'trimestral'.")
    receso = bool(receso_invierno_trimestral) and regimen == "trimestral"
    rex = (rex_numero or "").strip() or None
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "colegio_regimen")
        _exigir_establecimiento(cur, id_establecimiento)
        cur.execute(
            """INSERT INTO matriculas.colegio_regimen
                   (id_establecimiento, anio, regimen, con_jec, epja, receso_invierno_trimestral, rex_numero,
                    actualizado_por, actualizado_en)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now())
               ON CONFLICT (id_establecimiento, anio) DO UPDATE SET
                   regimen = EXCLUDED.regimen, con_jec = EXCLUDED.con_jec, epja = EXCLUDED.epja,
                   receso_invierno_trimestral = EXCLUDED.receso_invierno_trimestral,
                   rex_numero = EXCLUDED.rex_numero, actualizado_por = EXCLUDED.actualizado_por,
                   actualizado_en = now()""",
            (id_establecimiento, anio, regimen, bool(con_jec), bool(epja), receso, rex, id_usuario),
        )
        conn.commit()
        return {"anio": anio, "id_establecimiento": id_establecimiento, **leer_regimen(cur, id_establecimiento, anio)}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def agregar_modificacion(id_establecimiento: int, datos: dict, id_usuario) -> dict:
    """datos: anio, fecha (date), cod_tipo_ensenanza, cod_grado, letra, trabajado, motivo, rex_numero, rex_fecha."""
    rex = str(datos.get("rex_numero") or "").strip()
    if not rex:
        raise HTTPException(status_code=422, detail="Toda modificación del calendario exige el número de REX u oficio que la autoriza.")
    if datos["fecha"].year != datos["anio"]:
        raise HTTPException(status_code=422, detail="La fecha no pertenece al año indicado.")
    letra = (str(datos.get("letra") or "").strip().upper() or None)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "calendario_modificacion")
        _exigir_establecimiento(cur, id_establecimiento)
        cur.execute(
            """INSERT INTO matriculas.calendario_modificacion
                   (id_establecimiento, anio, fecha, cod_tipo_ensenanza, cod_grado, letra, trabajado, motivo,
                    rex_numero, rex_fecha, creado_por)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (id_establecimiento, datos["anio"], datos["fecha"], datos.get("cod_tipo_ensenanza"),
             datos.get("cod_grado"), letra, bool(datos["trabajado"]), (datos.get("motivo") or None), rex,
             datos.get("rex_fecha"), id_usuario),
        )
        nuevo = cur.fetchone()[0]
        conn.commit()
        return {"id": nuevo}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def establecimiento_de_modificacion(id_modificacion: int) -> int:
    """Colegio dueño de la modificación (para validar el acceso antes de borrarla). 404 si no existe."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "calendario_modificacion")
        cur.execute("SELECT id_establecimiento FROM matriculas.calendario_modificacion WHERE id = %s", (id_modificacion,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="La modificación no existe.")
        return f[0]
    finally:
        cur.close()
        conn.close()


def eliminar_modificacion(id_modificacion: int) -> None:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "calendario_modificacion")
        cur.execute("DELETE FROM matriculas.calendario_modificacion WHERE id = %s", (id_modificacion,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
