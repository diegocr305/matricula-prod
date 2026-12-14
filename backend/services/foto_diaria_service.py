"""Foto diaria del proceso de matricula por establecimiento (tabla proceso_foto_diaria).
Una fila por (fecha, anio, establecimiento) con los conteos del monitoreo; sirve para dibujar la curva de avance en el tiempo.
Solo conteos, sin datos personales. Reutiliza proyeccion_service.monitoreo_slep (no duplica SQL de matriculados, por confirmar,
proyectados ni nuevos SAE). `matriculados` = matriculados_proyeccion (regla unica, ver reglas_vista_ejecutiva).
Sin la tabla (migracion apply_foto_diaria_migration.py sin aplicar) nada falla: capturar devuelve {'disponible': False} y serie [].
Idempotente: capturar el mismo dia dos veces actualiza la misma fila (UPSERT)."""
import logging
from datetime import date, timedelta

import reglas_vista_ejecutiva as rve
from database import get_db_connection
from services.modulo_academico import existe_tabla

log = logging.getLogger("uvicorn.error")
TABLA = "proceso_foto_diaria"

SQL_UPSERT = """
INSERT INTO matriculas.proceso_foto_diaria
    (fecha, anio, id_establecimiento, proyectados, matriculados, por_confirmar, pendientes_firma, firmadas_cu, firmadas_papel,
     nuevos_sae_sin_matricular, capacidad, estado_proceso)
VALUES (%(fecha)s, %(anio)s, %(id_establecimiento)s, %(proyectados)s, %(matriculados)s, %(por_confirmar)s, %(pendientes_firma)s,
        %(firmadas_cu)s, %(firmadas_papel)s, %(nuevos_sae_sin_matricular)s, %(capacidad)s, %(estado_proceso)s)
ON CONFLICT (fecha, anio, id_establecimiento) DO UPDATE SET
    proyectados = EXCLUDED.proyectados, matriculados = EXCLUDED.matriculados, por_confirmar = EXCLUDED.por_confirmar,
    pendientes_firma = EXCLUDED.pendientes_firma, firmadas_cu = EXCLUDED.firmadas_cu, firmadas_papel = EXCLUDED.firmadas_papel,
    nuevos_sae_sin_matricular = EXCLUDED.nuevos_sae_sin_matricular, capacidad = EXCLUDED.capacidad,
    estado_proceso = EXCLUDED.estado_proceso, actualizado_en = now()"""

SQL_RECONSTRUIR = """
INSERT INTO matriculas.proceso_foto_diaria (fecha, anio, id_establecimiento, matriculados, firmadas_cu, firmadas_papel)
VALUES (%(fecha)s, %(anio)s, %(id_establecimiento)s, %(matriculados)s, %(firmadas_cu)s, %(firmadas_papel)s)
ON CONFLICT (fecha, anio, id_establecimiento) DO NOTHING"""

SQL_SERIE = """
SELECT fecha, COALESCE(SUM(matriculados), 0), COALESCE(SUM(firmadas_cu), 0), COALESCE(SUM(firmadas_papel), 0)
FROM matriculas.proceso_foto_diaria WHERE anio = %s GROUP BY fecha ORDER BY fecha"""

SQL_MATRICULAS_DIA = """
SELECT m.id_establecimiento, m.fecha_matricula::date, COUNT(*) FROM matriculas.matricula m
WHERE m.anio_escolar = %s AND m.estado <> 'Anulada' AND lower(COALESCE(m.estado_renovacion, '')) <> 'por renovar'
  AND m.fecha_matricula IS NOT NULL AND m.fecha_matricula <= CURRENT_DATE
GROUP BY 1, 2"""
SQL_FIRMAS_CU_DIA = """
SELECT m.id_establecimiento, f.fecha_firma::date, COUNT(DISTINCT m.id_matricula)
FROM matriculas.firma_matricula f JOIN matriculas.matricula m ON m.id_matricula = f.id_matricula
WHERE m.anio_escolar = %s AND m.estado <> 'Anulada' AND f.estado = 'firmado' AND f.fecha_firma IS NOT NULL
  AND f.fecha_firma::date <= CURRENT_DATE AND COALESCE(m.metodo_firma, '') <> 'manual_papel'
GROUP BY 1, 2"""
SQL_FIRMAS_PAPEL_DIA = """
SELECT m.id_establecimiento, m.firma_manual_en::date, COUNT(*) FROM matriculas.matricula m
WHERE m.anio_escolar = %s AND m.estado <> 'Anulada' AND m.firma_manual_en IS NOT NULL AND m.firma_manual_en::date <= CURRENT_DATE
GROUP BY 1, 2"""
SQL_INICIO_PROCESO = """
SELECT id_establecimiento, LEAST(activado_en, estructura_confirmada_en)::date, COALESCE(activado_en, estructura_confirmada_en)::date
FROM matriculas.proceso_anual WHERE anio = %s"""


def tabla_existe(cur) -> bool:
    return existe_tabla(cur, TABLA)


def fila_desde_monitoreo(fila: dict, fecha, anio: int) -> dict:
    """Fila de la foto desde una fila del monitoreo (regla unica: matriculados = matriculados_proyeccion)."""
    return {"fecha": fecha, "anio": int(anio), "id_establecimiento": fila["id_establecimiento"],
            "proyectados": int(fila.get("proyectados") or 0),
            "matriculados": int(fila.get("matriculados_proyeccion") or 0),
            "por_confirmar": int(fila.get("por_confirmar") or 0),
            "pendientes_firma": int(fila.get("pendientes_firma") or 0),
            "firmadas_cu": int(fila.get("firmadas_clave_unica") or 0),
            "firmadas_papel": int(fila.get("firmadas_papel") or 0),
            "nuevos_sae_sin_matricular": int(fila.get("nuevos_sae_pendientes") or 0),
            "capacidad": fila.get("capacidad_total"),
            "estado_proceso": fila.get("estado"),
            # No se guarda (SQL_UPSERT no lo usa): solo permite totalizar por grupo sin cambiar el esquema de la tabla.
            "requiere_proceso": bool(fila.get("requiere_proceso")),
            # Tampoco se guarda: cifras de todos los niveles y subgrupo, solo para el desglose en memoria (misma regla que la vista).
            "_todos": rve.todos_los_niveles(fila)}
def totales_fotos_por_grupo(filas: list) -> dict:
    """Totales de la foto por grupo con la misma regla que la Vista ejecutiva: `sae`, `subgrupos` (clave -> totales, solo los
    que tienen colegios; cuentan todos los niveles), `no_requiere` (suma de los subgrupos) y `total_slep` = sae + no_requiere.
    La curva diaria guardada (`serie`) usa matriculados_proyeccion de todos los colegios (base del Panel)."""
    def tot(lista):
        return totales_fotos([{**f, "proyectados": f["_todos"]["proyectados"], "matriculados": f["_todos"]["matriculados_proyeccion"]}
                              if f.get("_todos") else f for f in lista])
    sae = [f for f in filas if f.get("requiere_proceso")]
    no = [f for f in filas if not f.get("requiere_proceso")]
    subgrupos = {}
    for clave, _ in rve.SUBGRUPOS:
        g = [f for f in no if (f.get("_todos") or {}).get("subgrupo") == clave]
        if g:
            subgrupos[clave] = {**tot(g), "colegios_total": len(g)}
    t_sae, t_no = totales_fotos(sae), tot(no)
    return {"sae": t_sae, "subgrupos": subgrupos, "no_requiere": t_no, "total_slep": {k: t_sae[k] + t_no[k] for k in t_sae}}
def totales_fotos(filas: list) -> dict:
    claves = ("proyectados", "matriculados", "por_confirmar", "pendientes_firma", "firmadas_cu", "firmadas_papel",
              "nuevos_sae_sin_matricular")
    return {k: sum(f[k] for f in filas) for k in claves}


def filas_de_hoy(anio: int, fecha=None) -> list:
    """Calcula las filas de la foto (sin escribir) con el monitoreo fresco."""
    from services import proyeccion_service
    fecha = fecha or date.today()
    datos = proyeccion_service.monitoreo_slep(anio, usar_cache=False)
    return [fila_desde_monitoreo(f, fecha, anio) for f in datos["colegios"]]


def capturar(anio: int, fecha=None, cur=None) -> dict:
    """UPSERT de la foto del dia. Con `cur` el llamador maneja la transaccion; sin el, abre conexion y confirma."""
    propia = cur is None
    conn = None
    if propia:
        conn = get_db_connection()
        cur = conn.cursor()
    try:
        if not tabla_existe(cur):
            return {"disponible": False}
        filas = filas_de_hoy(anio, fecha)
        for f in filas:
            cur.execute(SQL_UPSERT, f)
        if propia:
            conn.commit()
        return {"disponible": True, "filas": len(filas), "totales": totales_fotos(filas)}
    except Exception:
        if propia:
            conn.rollback()
        raise
    finally:
        if propia:
            cur.close()
            conn.close()


def serie(anio: int) -> list:
    """Curva diaria sumada de todos los colegios: [{fecha, matriculados, firmadas, firmadas_cu, firmadas_papel}]. [] sin tabla."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not tabla_existe(cur):
            return []
        cur.execute(SQL_SERIE, (int(anio),))
        return [{"fecha": r[0].isoformat() if hasattr(r[0], "isoformat") else str(r[0]), "matriculados": int(r[1]),
                 "firmadas": int(r[2]) + int(r[3]), "firmadas_cu": int(r[2]), "firmadas_papel": int(r[3])}
                for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def acumular_dias(inicio: date, hasta: date, matriculas: dict, firmas_cu: dict, firmas_papel: dict) -> list:
    """Funcion pura. Los dicts son {fecha: cantidad del dia}; devuelve [(fecha, matriculados, cu, papel)] ACUMULADOS por dia."""
    salida = []
    # lo ocurrido antes de `inicio` se suma al primer dia
    mat = sum(v for d, v in matriculas.items() if d < inicio)
    cu = sum(v for d, v in firmas_cu.items() if d < inicio)
    pa = sum(v for d, v in firmas_papel.items() if d < inicio)
    d = inicio
    while d <= hasta:
        mat += matriculas.get(d, 0)
        cu += firmas_cu.get(d, 0)
        pa += firmas_papel.get(d, 0)
        salida.append((d, mat, cu, pa))
        d += timedelta(days=1)
    return salida


def _por_colegio(cur, sql, anio) -> dict:
    cur.execute(sql, (int(anio),))
    res = {}
    for id_est, dia, n in cur.fetchall():
        res.setdefault(id_est, {})[dia] = res.setdefault(id_est, {}).get(dia, 0) + int(n)
    return res


def filas_reconstruidas(cur, anio: int, hoy=None) -> list:
    """Calcula (sin escribir) las filas de la reconstruccion. Ver `reconstruir` para la advertencia de aproximacion."""
    hoy = hoy or date.today()
    mat = _por_colegio(cur, SQL_MATRICULAS_DIA, anio)
    cu = _por_colegio(cur, SQL_FIRMAS_CU_DIA, anio)
    papel = _por_colegio(cur, SQL_FIRMAS_PAPEL_DIA, anio)
    cur.execute(SQL_INICIO_PROCESO, (int(anio),))
    inicio_proceso = {r[0]: r[1] for r in cur.fetchall() if r[1]}
    filas = []
    for id_est in sorted(set(mat) | set(cu) | set(papel)):
        m, c, p = mat.get(id_est, {}), cu.get(id_est, {}), papel.get(id_est, {})
        primera = min(m) if m else None
        candidatos = [d for d in (inicio_proceso.get(id_est), primera) if d]
        if not candidatos:
            continue
        inicio = min(candidatos)
        for dia, a, b, c2 in acumular_dias(inicio, hoy, m, c, p):
            filas.append({"fecha": dia, "anio": int(anio), "id_establecimiento": id_est,
                          "matriculados": a, "firmadas_cu": b, "firmadas_papel": c2})
    return filas


def reconstruir(cur, anio: int, hoy=None) -> dict:
    """Rellena el pasado con una curva APROXIMADA: cuenta por dia y colegio, acumulado, las matriculas (fecha_matricula, no
    anuladas, fuera de 'por renovar') y las firmas (firma_matricula.fecha_firma para Clave Unica; matricula.firma_manual_en
    para papel). NO considera retiros ni anulaciones posteriores ni cambios de estado, asi que puede diferir de lo que
    habria mostrado una foto real. Solo escribe fecha, anio, colegio, matriculados, firmadas_cu y firmadas_papel, con
    ON CONFLICT DO NOTHING: nunca pisa una foto real. Devuelve conteos."""
    if not tabla_existe(cur):
        return {"disponible": False}
    filas = filas_reconstruidas(cur, anio, hoy)
    for f in filas:
        cur.execute(SQL_RECONSTRUIR, f)
    fechas = [f["fecha"] for f in filas]
    return {"disponible": True, "filas": len(filas), "dias": len(set(fechas)),
            "desde": min(fechas).isoformat() if fechas else None, "hasta": max(fechas).isoformat() if fechas else None}


def barrer() -> None:
    """Barrido horario: foto del dia del ano de admision vigente. Idempotente; no hace nada si falta la tabla."""
    from reglas_vista_ejecutiva import anio_admision_vigente
    from services.matricula_service import info_anios_matricula
    anio = anio_admision_vigente(info_anios_matricula())
    r = capturar(anio)
    if r.get("disponible"):
        log.info("[FOTO_DIARIA] %s colegios, ano %s", r["filas"], anio)


SQL_PREVIAS = """
SELECT DISTINCT ON (id_establecimiento) id_establecimiento, proyectados, matriculados
FROM matriculas.proceso_foto_diaria WHERE anio = %s AND fecha BETWEEN %s AND %s
ORDER BY id_establecimiento, fecha DESC"""


def fotos_previas(cur, anio: int, hoy=None, dias: int = 7, tolerancia: int = 3) -> dict:
    """Foto de hace `dias` dias por colegio ({id_establecimiento: {proyectados, matriculados}}) para la variacion semanal de los
    informes. Toma la mas reciente entre hoy-(dias+tolerancia) y hoy-dias. Solo lectura; {} si no hay tabla, no hay historial o
    la consulta falla (el informe omite la flecha y nunca se detiene)."""
    hoy = hoy or date.today()
    try:
        if not tabla_existe(cur):
            return {}
        cur.execute("SAVEPOINT fotos_previas")
        try:
            cur.execute(SQL_PREVIAS, (int(anio), hoy - timedelta(days=dias + tolerancia), hoy - timedelta(days=dias)))
            return {int(r[0]): {"proyectados": int(r[1] or 0), "matriculados": int(r[2] or 0)} for r in cur.fetchall()}
        except Exception:
            cur.execute("ROLLBACK TO SAVEPOINT fotos_previas")
            return {}
    except Exception:
        return {}