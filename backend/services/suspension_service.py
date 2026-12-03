# services/suspension_service.py
"""Suspension de clases en tramite (oficio enviado, REX pendiente) y seguimiento para SLEP (steering 23).
Estados: en_tramite -> autorizada (con REX) | rechazada. Solo se sale de en_tramite. en_tramite y autorizada
hacen el dia no lectivo (calendario_service.cargar_contexto); rechazada lo devuelve a lectivo. Las
recuperaciones son un registro informativo. Las reglas de plazo son puras (calendario_escolar)."""
import io
from datetime import date
from typing import Optional

from fastapi import HTTPException

import calendario_escolar as cal
from database import get_db_connection
from services import calendario_service
from services.alcance_calendario import validar_y_normalizar
from services.modulo_academico import exigir_tablas

T_SUSP = "calendario_suspension"
T_REC = "calendario_suspension_recuperacion"
ESTADOS = ("en_tramite", "autorizada", "rechazada")
ETIQUETAS_ESTADO = {"en_tramite": "En tramite", "autorizada": "Autorizada", "rechazada": "Rechazada"}


# ------------------------------------------------------------------ reglas puras
def validar_transicion(estado_actual: str, destino: str) -> None:
    """Solo en_tramite pasa a autorizada o rechazada. 409 en cualquier otro caso."""
    if estado_actual != "en_tramite" or destino not in ("autorizada", "rechazada"):
        raise HTTPException(
            status_code=409,
            detail=f"La suspension esta '{ETIQUETAS_ESTADO.get(estado_actual, estado_actual)}': "
                   "solo una suspension en tramite puede completarse con REX o rechazarse.",
        )


def _texto_obligatorio(valor, nombre: str) -> str:
    t = str(valor or "").strip()
    if not t:
        raise HTTPException(status_code=422, detail=f"{nombre} es obligatorio.")
    return t


def etiqueta_alcance(s: dict) -> str:
    """Texto del alcance: todo el colegio, o tipo/grado/letra indicados."""
    partes = []
    if s.get("cod_tipo_ensenanza") is not None:
        partes.append(f"ensenanza {s['cod_tipo_ensenanza']}")
    if s.get("cod_grado") is not None:
        partes.append(f"grado {s['cod_grado']}")
    if s.get("letra"):
        partes.append(f"letra {s['letra']}")
    return ", ".join(partes) if partes else "Todo el colegio"


def armar_seguimiento(suspensiones: list, hoy: date) -> list:
    """Agrupa por colegio. `suspensiones`: dicts de calendario_service.leer_suspensiones mas
    id_establecimiento, rbd y nombre. Secciones: sin_rex (en tramite, con dias transcurridos y marca de
    atrasada), rechazadas y recuperaciones_pendientes (autorizadas o en tramite sin ninguna recuperacion
    realizada; si no hay ninguna registrada se informa 'sin recuperacion registrada')."""
    colegios = {}
    for s in suspensiones:
        c = colegios.setdefault(s["id_establecimiento"], {
            "id_establecimiento": s["id_establecimiento"], "rbd": s.get("rbd"), "nombre": s.get("nombre"),
            "sin_rex": [], "rechazadas": [], "recuperaciones_pendientes": [],
            "conteos": {"en_tramite": 0, "autorizada": 0, "rechazada": 0, "atrasadas": 0, "sin_recuperacion": 0},
        })
        item = calendario_service.serializar_suspension(s, hoy)
        item["alcance"] = etiqueta_alcance(s)
        c["conteos"][s["estado"]] += 1
        if s["estado"] == "en_tramite":
            c["sin_rex"].append(item)
            if item["atrasada"]:
                c["conteos"]["atrasadas"] += 1
        elif s["estado"] == "rechazada":
            c["rechazadas"].append(item)
        if s["estado"] != "rechazada":
            realizadas = sum(1 for r in s["recuperaciones"] if r["realizada"])
            if realizadas == 0:
                registradas = len(s["recuperaciones"])
                c["recuperaciones_pendientes"].append({
                    **item, "recuperaciones_registradas": registradas,
                    "sin_recuperacion_registrada": registradas == 0,
                })
                if registradas == 0:
                    c["conteos"]["sin_recuperacion"] += 1
    return sorted(colegios.values(), key=lambda c: (c["nombre"] or "", c["id_establecimiento"]))


# ------------------------------------------------------------------ escritura
def _exigir_establecimiento(cur, id_establecimiento: int) -> None:
    cur.execute("SELECT 1 FROM matriculas.establecimiento WHERE id_establecimiento = %s", (id_establecimiento,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="El establecimiento no existe.")


def registrar_suspension(id_establecimiento: int, datos: dict, id_usuario, hoy: Optional[date] = None) -> dict:
    """datos: anio, fecha, cod_tipo_ensenanza, cod_grado, letra, motivo, oficio_numero, oficio_fecha."""
    motivo = _texto_obligatorio(datos.get("motivo"), "El motivo")
    oficio = _texto_obligatorio(datos.get("oficio_numero"), "El numero de oficio o solicitud")
    plazos = cal.clasificar_suspension("en_tramite", datos["oficio_fecha"], hoy or date.today(), datos["fecha"])
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP)
        _exigir_establecimiento(cur, id_establecimiento)
        tipo, grado, letra = validar_y_normalizar(cur, id_establecimiento, datos)
        datos = {**datos, "cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra}
        cur.execute(
            """SELECT 1 FROM matriculas.calendario_suspension
               WHERE id_establecimiento = %s AND fecha = %s AND estado <> 'rechazada'
                 AND COALESCE(cod_tipo_ensenanza, -1) = COALESCE(%s, -1)
                 AND COALESCE(cod_grado, -1) = COALESCE(%s, -1) AND COALESCE(letra, '') = COALESCE(%s, '')""",
            (id_establecimiento, datos["fecha"], datos.get("cod_tipo_ensenanza"), datos.get("cod_grado"), letra),
        )
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Ya existe una suspension vigente para ese dia y alcance.")
        cur.execute(
            """INSERT INTO matriculas.calendario_suspension
                   (id_establecimiento, anio, fecha, cod_tipo_ensenanza, cod_grado, letra, motivo,
                    oficio_numero, oficio_fecha, creado_por, actualizado_por)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (id_establecimiento, datos["anio"], datos["fecha"], datos.get("cod_tipo_ensenanza"),
             datos.get("cod_grado"), letra, motivo, oficio, datos["oficio_fecha"], id_usuario, id_usuario),
        )
        nuevo = cur.fetchone()[0]
        conn.commit()
        return {"id": nuevo, "fuera_de_plazo_solicitud": plazos["fuera_de_plazo_solicitud"]}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def _estado_de(cur, id_suspension: int) -> str:
    cur.execute("SELECT estado FROM matriculas.calendario_suspension WHERE id = %s FOR UPDATE", (id_suspension,))
    f = cur.fetchone()
    if not f:
        raise HTTPException(status_code=404, detail="La suspension no existe.")
    return f[0]


def completar_con_rex(id_suspension: int, rex_numero: str, rex_fecha: Optional[date], id_usuario) -> dict:
    rex = _texto_obligatorio(rex_numero, "El numero de REX")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP)
        validar_transicion(_estado_de(cur, id_suspension), "autorizada")
        cur.execute(
            """UPDATE matriculas.calendario_suspension
               SET estado = 'autorizada', rex_numero = %s, rex_fecha = %s, resuelta_en = now(),
                   actualizado_por = %s, actualizado_en = now()
               WHERE id = %s""",
            (rex, rex_fecha, id_usuario, id_suspension),
        )
        conn.commit()
        return {"id": id_suspension, "estado": "autorizada"}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def rechazar(id_suspension: int, motivo_rechazo: str, id_usuario) -> dict:
    motivo = _texto_obligatorio(motivo_rechazo, "El motivo del rechazo")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP)
        validar_transicion(_estado_de(cur, id_suspension), "rechazada")
        cur.execute(
            """UPDATE matriculas.calendario_suspension
               SET estado = 'rechazada', motivo_rechazo = %s, resuelta_en = now(),
                   actualizado_por = %s, actualizado_en = now()
               WHERE id = %s""",
            (motivo, id_usuario, id_suspension),
        )
        conn.commit()
        return {"id": id_suspension, "estado": "rechazada"}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def eliminar_suspension(id_suspension: int) -> None:
    """Solo una suspension en tramite y sin recuperaciones (registro por error). El trigger audita."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP, T_REC)
        if _estado_de(cur, id_suspension) != "en_tramite":
            raise HTTPException(status_code=409, detail="Solo se puede eliminar una suspension en tramite.")
        cur.execute("SELECT 1 FROM matriculas.calendario_suspension_recuperacion WHERE id_suspension = %s LIMIT 1",
                    (id_suspension,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="La suspension tiene dias de recuperacion registrados.")
        cur.execute("DELETE FROM matriculas.calendario_suspension WHERE id = %s", (id_suspension,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def establecimiento_de_suspension(id_suspension: int) -> int:
    """Colegio duenio de la suspension (para validar el acceso antes de modificarla). 404 si no existe."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP)
        cur.execute("SELECT id_establecimiento FROM matriculas.calendario_suspension WHERE id = %s", (id_suspension,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="La suspension no existe.")
        return f[0]
    finally:
        cur.close()
        conn.close()


def establecimiento_de_recuperacion(id_recuperacion: int) -> int:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP, T_REC)
        cur.execute(
            "SELECT s.id_establecimiento FROM matriculas.calendario_suspension_recuperacion r "
            "JOIN matriculas.calendario_suspension s ON s.id = r.id_suspension WHERE r.id = %s",
            (id_recuperacion,),
        )
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="La recuperacion no existe.")
        return f[0]
    finally:
        cur.close()
        conn.close()


def agregar_recuperacion(id_suspension: int, fecha_recuperacion: date, observacion: Optional[str], id_usuario) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP, T_REC)
        if _estado_de(cur, id_suspension) == "rechazada":
            raise HTTPException(status_code=409, detail="Una suspension rechazada no admite dias de recuperacion.")
        cur.execute(
            "SELECT 1 FROM matriculas.calendario_suspension_recuperacion "
            "WHERE id_suspension = %s AND fecha_recuperacion = %s",
            (id_suspension, fecha_recuperacion),
        )
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Ese dia de recuperacion ya esta registrado.")
        cur.execute(
            """INSERT INTO matriculas.calendario_suspension_recuperacion
                   (id_suspension, fecha_recuperacion, observacion, creado_por)
               VALUES (%s, %s, %s, %s) RETURNING id""",
            (id_suspension, fecha_recuperacion, (observacion or "").strip() or None, id_usuario),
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


def marcar_recuperacion_realizada(id_recuperacion: int, realizada: bool) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP, T_REC)
        cur.execute(
            "UPDATE matriculas.calendario_suspension_recuperacion r SET realizada = %s FROM matriculas.calendario_suspension s "
            "WHERE r.id = %s AND s.id = r.id_suspension AND s.estado <> 'rechazada' RETURNING r.id",
            (bool(realizada), id_recuperacion),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=409, detail="La recuperacion no existe o su suspension fue rechazada.")
        conn.commit()
        return {"id": id_recuperacion, "realizada": bool(realizada)}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def eliminar_recuperacion(id_recuperacion: int) -> None:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP, T_REC)
        cur.execute(
            "DELETE FROM matriculas.calendario_suspension_recuperacion r USING matriculas.calendario_suspension s "
            "WHERE r.id = %s AND s.id = r.id_suspension AND s.estado <> 'rechazada' RETURNING r.id",
            (id_recuperacion,),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=409, detail="La recuperacion no existe o su suspension fue rechazada.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


# ------------------------------------------------------------------ lectura
def listar_suspensiones(id_establecimiento: int, anio: int) -> list:
    """Suspensiones del colegio y anio. Tolerante: sin migracion devuelve [] (la UI muestra el aviso en la escritura)."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        return [calendario_service.serializar_suspension(s) for s in
                calendario_service.leer_suspensiones(cur, id_establecimiento, anio)]
    finally:
        cur.close()
        conn.close()


def _filas_seguimiento(anio: int, establecimiento_id: Optional[int], estado: Optional[str]) -> list:
    if estado is not None and estado not in ESTADOS:
        raise HTTPException(status_code=422, detail="Estado invalido: use en_tramite, autorizada o rechazada.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_SUSP)
        cur.execute(
            """SELECT s.id_establecimiento, e.rbd, e.nombre FROM matriculas.calendario_suspension s
               JOIN matriculas.establecimiento e ON e.id_establecimiento = s.id_establecimiento
               WHERE s.anio = %s AND (%s::int IS NULL OR s.id_establecimiento = %s)
               GROUP BY s.id_establecimiento, e.rbd, e.nombre""",
            (anio, establecimiento_id, establecimiento_id),
        )
        colegios = {r[0]: {"rbd": r[1], "nombre": r[2]} for r in cur.fetchall()}
        filas = []
        for id_est, datos in colegios.items():
            for s in calendario_service.leer_suspensiones(cur, id_est, anio):
                if estado and s["estado"] != estado:
                    continue
                filas.append({**s, "id_establecimiento": id_est, **datos})
        return filas
    finally:
        cur.close()
        conn.close()


def seguimiento(anio: int, establecimiento_id: Optional[int] = None, estado: Optional[str] = None) -> dict:
    colegios = armar_seguimiento(_filas_seguimiento(anio, establecimiento_id, estado), date.today())
    totales = {k: sum(c["conteos"][k] for c in colegios)
               for k in ("en_tramite", "autorizada", "rechazada", "atrasadas", "sin_recuperacion")}
    return {"anio": anio, "colegios": colegios, "totales": totales}


def generar_excel_seguimiento(datos: dict, meta: dict):
    """Excel plano: una fila por suspension y seccion. meta: usuario, emitido. Devuelve (buffer, cantidad de filas)."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    columnas = ["Colegio", "RBD", "Seccion", "Fecha suspendida", "Alcance", "Motivo", "Oficio N",
                "Fecha oficio", "Estado", "Dias desde el oficio", "Atrasada", "REX", "Motivo del rechazo",
                "Recuperaciones registradas", "Recuperaciones realizadas"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Seguimiento suspensiones"
    ws.append([f"Seguimiento de suspensiones de clases {datos['anio']}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([f"Emitido: {meta.get('emitido', '')} por {meta.get('usuario', '')}"])
    ws.append([])
    fila_enc = ws.max_row + 1
    ws.append(columnas)
    relleno = PatternFill("solid", fgColor="25306B")
    for col in range(1, len(columnas) + 1):
        celda = ws.cell(row=fila_enc, column=col)
        celda.font = Font(bold=True, color="FFFFFF", size=10)
        celda.fill = relleno
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(col)].width = 20
    ws.freeze_panes = ws.cell(row=fila_enc + 1, column=1)
    cantidad = 0
    for c in datos["colegios"]:
        for seccion, clave in (("Sin REX", "sin_rex"), ("Rechazada", "rechazadas"),
                               ("Recuperacion pendiente", "recuperaciones_pendientes")):
            for s in c[clave]:
                recs = s["recuperaciones"]
                ws.append([
                    c["nombre"], c["rbd"], seccion, s["fecha"], s["alcance"], s["motivo"], s["oficio_numero"],
                    s["oficio_fecha"], ETIQUETAS_ESTADO.get(s["estado"], s["estado"]), s["dias_transcurridos"],
                    "Si" if s["atrasada"] else "No", s["rex_numero"] or "", s["motivo_rechazo"] or "",
                    len(recs), sum(1 for r in recs if r["realizada"]),
                ])
                cantidad += 1
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer, cantidad
