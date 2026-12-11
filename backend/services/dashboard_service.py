# services/dashboard_service.py
import re
from fastapi import HTTPException
from database import get_db_connection
from alcance_cursos import condicion_alcance_matriculas
import adultos_sin_apoderado as adultos
import reglas_panel_proceso as rpp


def _cond_sin_apoderado_m() -> str:
    """Calidad del dato: en colegios de adultos sin apoderado la ausencia de apoderado no penaliza (steering 20)."""
    return ("m.id_establecimiento IN (SELECT id_establecimiento FROM establecimiento WHERE rbd IN "
            + adultos.sql_rbd_sin_apoderado() + ")")

# Comunas conocidas de la región (para detectar/normalizar en direcciones informales).
_COMUNAS_GEO = [
    "valparaiso", "viña del mar", "vina del mar", "quilpue", "quilpué",
    "villa alemana", "casablanca", "concon", "concón", "limache", "olmue", "olmué",
    "quillota", "san antonio", "placilla", "curauma", "laguna verde",
]

# Palabras de ruido típicas del formato chileno informal que confunden al geocodificador.
_RUIDO_GEO = [
    r"\bPOBL[-\. ]?SECTOR\b", r"\bPOBLACION\b", r"\bPOBLACIÓN\b",
    r"\bBLOCK\b", r"\bBLOQUE\b", r"\bDEPTO?\b", r"\bDEPARTAMENTO\b",
    r"\bCASA\b", r"\bPASAJE\b", r"\bPSJE\b", r"\bPJE\b",
    r"\bVILLA\b", r"\bCONDOMINIO\b", r"\bPARCELA\b", r"\bSITIO\b",
    r"\bSECTOR\b", r"\bLOTE\b", r"\bNRO\b", r"\bEDIFICIO\b", r"\bTORRE\b",
]


def limpiar_direccion_geo(calle, numero, sector, comuna) -> str:
    """Convierte una dirección en formato chileno informal (ej:
    'IMPARCIAL CASA 4 Cerro PLAYA ANCHA') en una query más geocodificable por
    Nominatim/OpenStreetMap: 'calle numero, comuna, Chile'.

    Clave aprendida (probado): quitar el 'Cerro X' de la query MEJORA la tasa de
    aciertos (OSM mapea mal los cerros de Valparaíso). Pasó de 3/12 a 8/12.
    """
    txt = (calle or "").strip()

    # Comuna: del campo, o detectada en el texto, o Valparaíso por defecto.
    com = (comuna or "").strip()
    if not com:
        for c in _COMUNAS_GEO:
            if c in txt.lower():
                com = c
                break
    if not com:
        com = "Valparaíso"

    # Número: del campo, o el primero que aparezca en el texto.
    num = (numero or "").strip()
    if not num:
        m = re.search(r"\b(\d{1,6})\b", txt)
        if m:
            num = m.group(1)

    # Nombre de calle: quitar 'Cerro ...', ruido, números y la comuna.
    calle_limpia = re.sub(r"CERRO\s+[A-ZÁÉÍÓÚÑ'\. ]+", "", txt, flags=re.IGNORECASE)
    # Quitar 'N°'/'Nº'/'º'/'°' sueltos (restos de la numeración).
    calle_limpia = re.sub(r"[°º]", " ", calle_limpia)
    calle_limpia = re.sub(r"\bN\b", " ", calle_limpia)
    for pat in _RUIDO_GEO:
        calle_limpia = re.sub(pat, " ", calle_limpia, flags=re.IGNORECASE)
    calle_limpia = re.sub(r"\d+", " ", calle_limpia)
    for c in _COMUNAS_GEO:
        calle_limpia = re.sub(re.escape(c), "", calle_limpia, flags=re.IGNORECASE)
    calle_limpia = re.sub(r"[.\-]", " ", calle_limpia)
    calle_limpia = re.sub(r"\s+", " ", calle_limpia).strip().title()

    partes = []
    if calle_limpia:
        partes.append(f"{calle_limpia} {num}".strip())
    partes.append(com)
    partes.append("Chile")
    return ", ".join(p for p in partes if p)


def _armar_renovacion(renov_raw: dict) -> dict:
    """KPIs del proceso de matricula (renovaciones y matriculas nuevas); ver reglas_panel_proceso."""
    return rpp.armar_renovacion(renov_raw)


_CATEGORIAS_PROCESO = (
    ("matriculados", rpp.SQL_MATRICULADO),
    ("por_confirmar", rpp.SQL_POR_CONFIRMAR),
    ("pendiente_renovacion", rpp.SQL_PENDIENTE_RENOVACION),
    ("pendiente_nuevas", rpp.SQL_PENDIENTE_NUEVA),
    ("firmada_clave_unica", rpp.SQL_FIRMADA_CU),
    ("firmada_papel", rpp.SQL_FIRMADA_PAPEL),
)


def _conteos_proceso(cur, base_m: str, p_base: list, anio, extra: str = "", p_extra=None) -> dict:
    """Matriculados y categorias del proceso del año (o de todos los años si anio es None) con el filtro `base_m`
    (condiciones ' AND m....' ya calificadas). Un alumno cuenta una vez por colegio y por año seleccionado."""
    conteo = "COUNT(DISTINCT (m.id_estudiante, m.id_establecimiento))" if anio is not None else "COUNT(*)"
    cols = ", ".join(f"{conteo} FILTER (WHERE {cond})" for _, cond in _CATEGORIAS_PROCESO)
    donde = "1 = 1" + base_m + (" AND m.anio_escolar = %s" if anio is not None else "") + extra
    params = list(p_base) + ([anio] if anio is not None else []) + list(p_extra or [])
    cur.execute(f"SELECT {cols} FROM matricula m WHERE {donde}", tuple(params))
    fila = cur.fetchone() or ()
    return {nombre: int(fila[i] or 0) if i < len(fila) else 0 for i, (nombre, _) in enumerate(_CATEGORIAS_PROCESO)}


def _marcas_salida(cur, anio, base_m: str, p_base: list, extra_act: str = "", p_act=None, extra_prev: str = "", p_prev=None) -> dict:
    """Egresa / No renueva del año: marcas 'No renueva' de las matriculas del año y marcas 'Egresado' o 'No renueva' de las
    matriculas del año anterior (el alumno no tiene matricula vigente del año en ese colegio). Sin año: todas las marcas.
    Devuelve alumnos distintos: egresado, no_renueva y egresa_no_renueva (union)."""
    ren = "lower(COALESCE(m.estado_renovacion, ''))"
    if anio is None:
        sql = (f"SELECT m.id_estudiante, {ren} FROM matricula m WHERE m.estado <> 'Anulada' AND {ren} IN ('egresado', 'no renueva')"
               f"{base_m}")
        params = list(p_base)
    else:
        sql = (f"SELECT m.id_estudiante, {ren} FROM matricula m WHERE 1 = 1{base_m} AND m.anio_escolar = %s "
               f"AND m.estado IN ('Activa', 'Pendiente Retiro', 'Pendiente Firma') AND {ren} = 'no renueva'{extra_act} "
               f"UNION ALL SELECT m.id_estudiante, {ren} FROM matricula m WHERE 1 = 1{base_m} AND m.anio_escolar = %s "
               f"AND m.estado <> 'Anulada' AND {ren} IN ('egresado', 'no renueva'){extra_prev} AND NOT EXISTS ("
               "SELECT 1 FROM matricula m2 WHERE m2.id_estudiante = m.id_estudiante AND m2.id_establecimiento = m.id_establecimiento "
               "AND m2.anio_escolar = %s AND m2.estado IN ('Activa', 'Pendiente Retiro', 'Pendiente Firma') AND m2.fecha_retiro IS NULL "
               "AND lower(COALESCE(m2.estado_renovacion, '')) NOT IN ('no renueva', 'egresado'))")
        params = list(p_base) + [anio] + list(p_act or []) + list(p_base) + [anio - 1] + list(p_prev or []) + [anio]
    cur.execute(sql, tuple(params))
    egresados, no_renueva = set(), set()
    for id_est, marca in cur.fetchall():
        (egresados if marca == "egresado" else no_renueva).add(id_est)
    return {"egresado": len(egresados), "no_renueva": len(no_renueva - egresados),
            "egresa_no_renueva": len(egresados | no_renueva)}


def obtener_estadisticas_dashboard_db(establecimiento_id: int = None, anio: int = None, nivel: str = None):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # 1. Filtros para la data específica del año (Tarjetas y Acordeón)
        filtros_sql = ""
        parametros = []
        
        # 2. Filtros para el historial global (Solo colegio, ignora el año seleccionado)
        filtro_global = ""
        param_global = []
        
        if establecimiento_id is not None:
            filtros_sql += " AND id_establecimiento = %s"
            filtro_global += " AND id_establecimiento = %s"
            parametros.append(establecimiento_id)
            param_global.append(establecimiento_id)
            
        if anio is not None:
            filtros_sql += " AND anio_escolar = %s"
            parametros.append(anio)
        # Filtro opcional por nivel (parvularia, basica, media, adultos, especial)
        from catalogo_ensenanza import codigos_grupo_nivel
        codigos_nivel = codigos_grupo_nivel(nivel)
        if codigos_nivel:
            lista = ",".join(str(int(c)) for c in codigos_nivel)
            filtros_sql += f" AND cod_tipo_ensenanza IN ({lista})"
            filtro_global += f" AND cod_tipo_ensenanza IN ({lista})"
        fc_m = f" AND m.cod_tipo_ensenanza IN ({lista})" if codigos_nivel else ""

        # Obtener todos los años disponibles SIN filtrar por el año actual
        cur.execute(f"SELECT DISTINCT anio_escolar FROM matricula WHERE anio_escolar IS NOT NULL {filtro_global} ORDER BY anio_escolar DESC", tuple(param_global))
        anios_disponibles = [row[0] for row in cur.fetchall()]

        # --- DATA DEL AÑO SELECCIONADO ---

        # ACTIVOS:
        # - Con año seleccionado: COUNT(DISTINCT id_estudiante) → un alumno con
        #   matrícula en 2 colegios del SLEP en el MISMO año cuenta 1 vez.
        # - Histórico (sin año): COUNT(*) de filas → suma las matrículas de todos
        #   los años, para que la tarjeta cuadre con las barras del gráfico anual.
        conteo_activos = "COUNT(DISTINCT id_estudiante)" if anio is not None else "COUNT(*)"
        # Filtros calificados (alias m) para las consultas del proceso de matricula.
        base_m = ""
        p_base: list = []
        if establecimiento_id is not None:
            base_m += " AND m.id_establecimiento = %s"
            p_base.append(establecimiento_id)
        if codigos_nivel:
            base_m += f" AND m.cod_tipo_ensenanza IN ({lista})"
        # MATRICULADOS (steering 23): excluye pre-matriculas por confirmar, pendientes de firma, 'No renueva' y anuladas.
        proceso = _conteos_proceso(cur, base_m, p_base, anio)
        total_activos = proceso["matriculados"]

        # RETIROS NETOS: Alumnos con estado Retirado/Inactiva que NO tienen
        # ninguna matrícula Activa/Promovido/Repitente en el mismo establecimiento y año.
        # Se excluye 'Anulada' porque representa errores administrativos, no deserciones reales.
        if establecimiento_id is not None and anio is not None:
            cur.execute(f"""
                SELECT COUNT(DISTINCT m.id_estudiante)
                FROM matricula m
                WHERE m.estado IN ('Retirado', 'Retirada', 'Inactiva') {fc_m}
                  AND m.id_establecimiento = %s
                  AND m.anio_escolar = %s
                  AND m.id_estudiante NOT IN (
                      SELECT m2.id_estudiante
                      FROM matricula m2
                      WHERE m2.id_establecimiento = %s
                        AND m2.anio_escolar = %s
                        AND m2.estado IN ('Activa', 'Promovido', 'Repitente')
                  )
            """, (establecimiento_id, anio, establecimiento_id, anio))
        elif establecimiento_id is not None:
            # Sin filtro de año (histórico): cuenta retiros netos POR AÑO
            # (DISTINCT id_estudiante, anio) para que la tarjeta cuadre con la suma
            # de retiros de las barras del gráfico anual.
            cur.execute(f"""
                SELECT COUNT(DISTINCT (m.id_estudiante, m.anio_escolar))
                FROM matricula m
                WHERE m.estado IN ('Retirado', 'Retirada', 'Inactiva') {fc_m}
                  AND m.id_establecimiento = %s
                  AND m.id_estudiante NOT IN (
                      SELECT m2.id_estudiante
                      FROM matricula m2
                      WHERE m2.id_establecimiento = m.id_establecimiento
                        AND m2.anio_escolar = m.anio_escolar
                        AND m2.estado IN ('Activa', 'Promovido', 'Repitente')
                  )
            """, (establecimiento_id,))
        elif anio is not None:
            # Sin filtro de establecimiento: compara globalmente en el mismo año
            cur.execute(f"""
                SELECT COUNT(DISTINCT m.id_estudiante)
                FROM matricula m
                WHERE m.estado IN ('Retirado', 'Retirada', 'Inactiva') {fc_m}
                  AND m.anio_escolar = %s
                  AND m.id_estudiante NOT IN (
                      SELECT m2.id_estudiante
                      FROM matricula m2
                      WHERE m2.anio_escolar = %s
                        AND m2.estado IN ('Activa', 'Promovido', 'Repitente')
                  )
            """, (anio, anio))
        else:
            # Sin filtros (histórico global): retiros netos POR AÑO
            # (DISTINCT id_estudiante, anio) para cuadrar con la suma del gráfico anual.
            cur.execute(f"""
                SELECT COUNT(DISTINCT (m.id_estudiante, m.anio_escolar))
                FROM matricula m
                WHERE m.estado IN ('Retirado', 'Retirada', 'Inactiva') {fc_m}
                  AND m.id_estudiante NOT IN (
                      SELECT m2.id_estudiante
                      FROM matricula m2
                      WHERE m2.id_establecimiento = m.id_establecimiento
                        AND m2.anio_escolar = m.anio_escolar
                        AND m2.estado IN ('Activa', 'Promovido', 'Repitente')
                  )
            """)
        total_inactivos = cur.fetchone()[0]

        # Desglose por nivel y curso: usa el MISMO criterio de conteo que la tarjeta
        # de activos (COUNT(*) en histórico, DISTINCT con año) para que los desgloses
        # sumen el mismo total.
        cur.execute(f"SELECT nivel_ensenanza, {conteo_activos} FROM matricula m WHERE {rpp.SQL_MATRICULADO} {filtros_sql} GROUP BY nivel_ensenanza ORDER BY nivel_ensenanza", tuple(parametros))
        por_nivel = [{"nombre": row[0] or "Sin Nivel", "cantidad": row[1]} for row in cur.fetchall()]

        # Desglose de cursos para ACTIVOS
        cur.execute(f"SELECT curso, {conteo_activos} FROM matricula m WHERE {rpp.SQL_MATRICULADO} {filtros_sql} GROUP BY curso ORDER BY curso", tuple(parametros))
        por_curso = [{"nombre": row[0] or "Sin Curso", "cantidad": row[1]} for row in cur.fetchall()]

        # Desglose de cursos para RETIROS NETOS
        # Solo cuenta alumnos Retirado/Inactiva que NO tienen otra matricula Activa en el mismo colegio/año
        cur.execute(f"""
            SELECT m.curso, COUNT(DISTINCT m.id_estudiante)
            FROM matricula m
            WHERE m.estado IN ('Retirado', 'Retirada', 'Inactiva')
              {filtros_sql}
              AND m.id_estudiante NOT IN (
                  SELECT m2.id_estudiante
                  FROM matricula m2
                  WHERE m2.id_establecimiento = m.id_establecimiento
                    AND m2.anio_escolar = m.anio_escolar
                    AND m2.estado IN ('Activa', 'Promovido', 'Repitente')
              )
            GROUP BY m.curso
            ORDER BY m.curso
        """, tuple(parametros))
        por_curso_retiros = [{"nombre": row[0] or "Sin Curso", "cantidad": row[1]} for row in cur.fetchall()]

        # --- CONSTRUCCION DEL HISTORICO REAL DESDE 2022 ---
        # Traemos id_estudiante para poder calcular retiros netos en Python
        cur.execute(f"""
            SELECT anio_escolar, id_estudiante, estado, curso, id_establecimiento, lower(COALESCE(estado_renovacion, ''))
            FROM matricula
            WHERE anio_escolar >= 2022 {filtro_global}
        """, tuple(param_global))
        
        filas_historial = cur.fetchall()

        # Construimos un indice auxiliar: alumnos activos por (establecimiento, anio)
        # para descartar falsos positivos en el loop del historico
        activos_por_colegio_anio: dict = {}
        for anio_h, id_est_h, estado_h, curso_h, id_est_2, _ren_h in filas_historial:
            if estado_h in ('Activa', 'Promovido', 'Repitente'):
                key = (id_est_2, anio_h)
                activos_por_colegio_anio.setdefault(key, set()).add(id_est_h)

        historico_dict: dict = {}
        # Conjuntos para evitar doble conteo de retiros unicos por anio
        retiros_contados: dict = {}  # anio -> set(id_estudiante)

        for anio_h, id_est_h, estado_h, curso_h, id_est_2, ren_h in filas_historial:
            if anio_h not in historico_dict:
                historico_dict[anio_h] = {"anio": anio_h, "activos": 0, "retiros": 0, "cursos": {}, "cursos_retiros": {}}
            if anio_h not in retiros_contados:
                retiros_contados[anio_h] = set()

            # Limpiamos y agrupamos el nombre del curso (Ej: "1 basico A" -> "1 Basico")
            curso_str = str(curso_h).strip() if curso_h else ""
            if curso_str:
                match = re.match(r"^(.*?)\s+[A-Za-z]$", curso_str)
                nombre_base = match.group(1).strip().capitalize() if match else curso_str.capitalize()
            else:
                nombre_base = "Sin Curso"

            if estado_h in ('Activa', 'Promovido', 'Repitente') and ren_h not in ('por renovar', 'pendiente firma', 'no renueva'):
                historico_dict[anio_h]["activos"] += 1
                if curso_str:
                    historico_dict[anio_h]["cursos"][nombre_base] = historico_dict[anio_h]["cursos"].get(nombre_base, 0) + 1
            elif estado_h in ('Retirado', 'Retirada', 'Inactiva'):
                # Solo cuenta como retiro neto si el alumno NO esta activo en este colegio/anio
                key_activos = (id_est_2, anio_h)
                alumno_activo_en_este_anio = id_est_h in activos_por_colegio_anio.get(key_activos, set())
                
                if not alumno_activo_en_este_anio and id_est_h not in retiros_contados[anio_h]:
                    retiros_contados[anio_h].add(id_est_h)
                    historico_dict[anio_h]["retiros"] += 1
                    if curso_str:
                        historico_dict[anio_h]["cursos_retiros"][nombre_base] = historico_dict[anio_h]["cursos_retiros"].get(nombre_base, 0) + 1

        # Ordenar el historial de menor a mayor anio para el grafico
        historico_real = sorted(list(historico_dict.values()), key=lambda x: x["anio"])

        # --- KPIs DEL PROCESO DE MATRICULA (renovaciones y matriculas nuevas) ---
        # Cubre renovaciones (Por confirmar, Pendiente firma, Firmada) Y matriculas nuevas en 'Pendiente Firma'; el egreso y
        # 'No renueva' incluye las marcas de la matricula del año anterior. En años sin proceso el bloque queda inactivo.
        renovacion = _armar_renovacion({**proceso, **_marcas_salida(cur, anio, base_m, p_base)})
        # --- CALIDAD DEL DATO ---
        # % de estudiantes (de los activos del filtro) con apoderado principal cargado.
        cur.execute(f"""
            SELECT
                COUNT(*) AS total,
                COUNT(*) FILTER (WHERE e.id_apoderado_principal IS NOT NULL OR {_cond_sin_apoderado_m()}) AS con_apoderado
            FROM matricula m
            JOIN estudiante e ON e.id_estudiante = m.id_estudiante
            WHERE m.estado IN ('Activa', 'Pendiente Retiro') {filtros_sql.replace('id_establecimiento', 'm.id_establecimiento').replace('anio_escolar', 'm.anio_escolar').replace('cod_tipo_ensenanza', 'm.cod_tipo_ensenanza')}
        """, tuple(parametros))
        cal = cur.fetchone()
        total_cal = cal[0] or 0
        con_apod = cal[1] or 0
        calidad_dato = {
            "total": total_cal,
            "con_apoderado": con_apod,
            "sin_apoderado": total_cal - con_apod,
            "pct_con_apoderado": round((con_apod / total_cal) * 100, 1) if total_cal > 0 else 0.0,
        }

        # Última carga SIGE completada (fecha de actualización de los datos)
        ultima_actualizacion = None
        try:
            cur.execute("SELECT MAX(fecha_fin) FROM sige_carga WHERE estado = 'COMPLETADA' AND revierte_a IS NULL")
            fila_fecha = cur.fetchone()
            ultima_actualizacion = fila_fecha[0].isoformat() if fila_fecha and fila_fecha[0] else None
        except Exception:
            conn.rollback()
        return {
            "ultima_actualizacion": ultima_actualizacion,
            "anios_disponibles": anios_disponibles,
            "total_activos": total_activos,
            "matriculados": proceso["matriculados"],
            "prematriculas_por_confirmar": proceso["por_confirmar"],
            "total_inactivos": total_inactivos,
            "por_nivel": por_nivel,
            "por_curso": por_curso,
            "por_curso_retiros": por_curso_retiros,
            "historico": historico_real,
            "renovacion": renovacion,
            "calidad_dato": calidad_dato
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="Error al generar estadisticas: " + str(e))
    finally:
        cur.close()
        conn.close()


def obtener_calidad_dato_por_establecimiento_db(establecimiento_id: int = None, anio: int = None):
    """Semaforo de calidad del dato: por establecimiento, % de alumnos activos con
    direccion geolocalizable (domicilio con numero) y % con apoderado principal cargado.
    - SLEP (establecimiento_id None): devuelve todos los colegios (ranking).
    - Colegio: solo el suyo.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # Si no se pasa anio, usar el mas reciente disponible.
        if anio is None:
            cur.execute("SELECT MAX(anio_escolar) FROM matricula")
            row = cur.fetchone()
            anio = row[0] if row and row[0] else None

        filtros = "m.anio_escolar = %s AND m.estado = 'Activa'"
        params = [anio]
        if establecimiento_id is not None:
            filtros += " AND m.id_establecimiento = %s"
            params.append(establecimiento_id)

        cur.execute(f"""
            SELECT est.id_establecimiento, est.rbd, est.nombre,
                   COUNT(*) AS total,
                   COUNT(*) FILTER (
                       WHERE e.domicilio IS NOT NULL
                         AND length(trim(e.domicilio)) > 8
                         AND e.domicilio ~ '[0-9]'
                   ) AS con_direccion,
                   COUNT(*) FILTER (WHERE e.id_apoderado_principal IS NOT NULL OR est.rbd IN {adultos.sql_rbd_sin_apoderado()}) AS con_apoderado
            FROM matricula m
            JOIN estudiante e ON e.id_estudiante = m.id_estudiante
            JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento
            WHERE {filtros}
            GROUP BY est.id_establecimiento, est.rbd, est.nombre
            HAVING COUNT(*) >= 20
            ORDER BY
                (COUNT(*) FILTER (WHERE e.domicilio IS NOT NULL AND length(trim(e.domicilio)) > 8 AND e.domicilio ~ '[0-9]'))::float
                / COUNT(*) DESC
        """, tuple(params))

        items = []
        for r in cur.fetchall():
            idp, rbd, nombre, total, con_dir, con_apod = r
            items.append({
                "id_establecimiento": idp,
                "rbd": rbd,
                "nombre": nombre,
                "total": total,
                "con_direccion": con_dir,
                "con_apoderado": con_apod,
                "pct_direccion": round(con_dir / total * 100, 1) if total else 0.0,
                "pct_apoderado": round(con_apod / total * 100, 1) if total else 0.0,
            })

        return {"anio": anio, "establecimientos": items}
    except Exception as e:
        raise HTTPException(status_code=500, detail="Error al calcular calidad del dato: " + str(e))
    finally:
        cur.close()
        conn.close()


def obtener_panel_reducido_db(establecimiento_id: int, alcance, anio: int = None):
    """Panel REDUCIDO (Matriculador / Docente_Jefe): avance de renovación y semáforo de calidad
    del dato POR CURSO, siempre dentro de un establecimiento y de los cursos del alcance.
    `alcance`: None = todo el establecimiento; frozenset = solo esos cursos (vacío = nada, fail-closed).
    Nunca devuelve datos de otro colegio ni de cursos fuera del alcance."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # Años con matrícula en el colegio (dentro del alcance) y año por defecto: el más reciente
        # con proceso de renovación; si no hay, el más reciente.
        cond_todos, p_todos = condicion_alcance_matriculas(cur, alcance, establecimiento_id, None)
        where_base = "m.id_establecimiento = %s" + (f" AND {cond_todos}" if cond_todos else "")
        cur.execute(
            f"SELECT m.anio_escolar, BOOL_OR(m.estado_renovacion IS NOT NULL) FROM matricula m "
            f"WHERE {where_base} GROUP BY m.anio_escolar ORDER BY m.anio_escolar",
            tuple([establecimiento_id] + p_todos),
        )
        filas = cur.fetchall()
        anios = [r[0] for r in filas]
        if anio is None and filas:
            con_renov = [r[0] for r in filas if r[1]]
            anio = max(con_renov) if con_renov else max(anios)

        vacio_renov = _armar_renovacion({})
        if anio is None or anio not in anios:
            return {"anio": anio, "anios_disponibles": anios, "renovacion": vacio_renov, "calidad_por_curso": []}

        cond, p_cond = condicion_alcance_matriculas(cur, alcance, establecimiento_id, anio)
        where = "m.id_establecimiento = %s AND m.anio_escolar = %s" + (f" AND {cond}" if cond else "")
        params = [establecimiento_id, anio] + p_cond

        conteos = _conteos_proceso(cur, " AND m.id_establecimiento = %s", [establecimiento_id], anio,
                                   f" AND {cond}" if cond else "", p_cond)
        cond_prev, p_prev = condicion_alcance_matriculas(cur, alcance, establecimiento_id, anio - 1)
        marcas = _marcas_salida(cur, anio, " AND m.id_establecimiento = %s", [establecimiento_id],
                                f" AND {cond}" if cond else "", p_cond, f" AND {cond_prev}" if cond_prev else "", p_prev)
        renovacion = _armar_renovacion({**conteos, **marcas})
        cur.execute(f"""
            SELECT m.curso,
                   COUNT(*) AS total,
                   COUNT(*) FILTER (
                       WHERE e.domicilio IS NOT NULL
                         AND length(trim(e.domicilio)) > 8
                         AND e.domicilio ~ '[0-9]'
                   ) AS con_direccion,
                   COUNT(*) FILTER (WHERE e.id_apoderado_principal IS NOT NULL OR {_cond_sin_apoderado_m()}) AS con_apoderado
            FROM matricula m
            JOIN estudiante e ON e.id_estudiante = m.id_estudiante
            WHERE m.estado IN ('Activa', 'Pendiente Firma') AND m.curso IS NOT NULL AND {where}
            GROUP BY m.curso
            ORDER BY m.curso
        """, tuple(params))
        cursos = []
        for curso, total, con_dir, con_apod in cur.fetchall():
            cursos.append({
                "curso": curso,
                "total": total,
                "con_direccion": con_dir,
                "con_apoderado": con_apod,
                "pct_direccion": round(con_dir / total * 100, 1) if total else 0.0,
                "pct_apoderado": round(con_apod / total * 100, 1) if total else 0.0,
            })
        return {"anio": anio, "anios_disponibles": anios, "renovacion": renovacion, "calidad_por_curso": cursos,
                "matriculados": conteos["matriculados"], "prematriculas_por_confirmar": conteos["por_confirmar"]}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="Error al generar el panel reducido: " + str(e))
    finally:
        cur.close()
        conn.close()

def obtener_puntos_geo_db(establecimiento_id: int = None, anio: int = None):
    """Devuelve los alumnos que YA tienen coordenadas guardadas (latitud/longitud),
    para que el mapa del Panel las LEA directo (sin geocodificar al vuelo).

    Las coordenadas las calcula por detrás el worker `geocodificar_pendientes.py`
    (cola 1/seg contra OpenStreetMap). Aquí solo se leen: es instantáneo y no
    depende de OSM ni de su límite de uso. Anonimiza: iniciales + curso + comuna.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if anio is None:
            cur.execute("SELECT MAX(anio_escolar) FROM matricula")
            row = cur.fetchone()
            anio = row[0] if row and row[0] else None

        filtros = ["m.anio_escolar = %s", "m.estado = 'Activa'",
                   "e.latitud IS NOT NULL", "e.longitud IS NOT NULL"]
        params = [anio]
        if establecimiento_id is not None:
            filtros.append("m.id_establecimiento = %s")
            params.append(establecimiento_id)

        cur.execute(f"""
            SELECT DISTINCT est.nombre, est.rbd,
                   e.nombres, e.apellido_paterno, m.curso, e.comuna,
                   e.latitud, e.longitud
            FROM matricula m
            JOIN estudiante e ON e.id_estudiante = m.id_estudiante
            JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento
            WHERE {' AND '.join(filtros)}
        """, tuple(params))
        filas = cur.fetchall()

        nombre_colegio = filas[0][0] if filas else ""
        rbd = filas[0][1] if filas else ""
        puntos = []
        for r in filas:
            nombres, ap_pat, curso, comuna, lat, lon = r[2:]
            try:
                lat_f = float(lat)
                lon_f = float(lon)
            except (TypeError, ValueError):
                continue
            puntos.append({
                "etiqueta": f"{(nombres or '?')[:1]}.{(ap_pat or '?')[:1]}.",
                "curso": curso,
                "comuna": comuna,
                "lat": lat_f,
                "lon": lon_f,
            })

        # Cuántos faltan por geocodificar (para mostrar cobertura en el panel).
        cur.execute(f"""
            SELECT COUNT(*) FROM matricula m JOIN estudiante e ON e.id_estudiante = m.id_estudiante
            WHERE m.anio_escolar = %s AND m.estado = 'Activa'
              {'AND m.id_establecimiento = %s' if establecimiento_id is not None else ''}
              AND e.domicilio ~ '[0-9]' AND e.comuna IS NOT NULL AND trim(e.comuna) <> ''
        """, tuple(params[:1] + ([establecimiento_id] if establecimiento_id is not None else [])))
        total_geocodificable = cur.fetchone()[0]

        return {
            "anio": anio,
            "id_establecimiento": establecimiento_id,
            "nombre_colegio": nombre_colegio,
            "rbd": rbd,
            "con_coordenadas": len(puntos),
            "total_geocodificable": total_geocodificable,
            "puntos": puntos,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="Error al obtener puntos geo: " + str(e))
    finally:
        cur.close()
        conn.close()


def obtener_muestra_geo_db(establecimiento_id: int = None, limite: int = 15):
    """Muestra de direcciones reales (anonimizadas) de un colegio para el mapa de ejemplo.
    No expone el nombre completo del menor: devuelve iniciales + curso + direccion.
    Si no se pasa establecimiento, elige el de mayor % de direccion geolocalizable.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT MAX(anio_escolar) FROM matricula")
        row = cur.fetchone()
        anio = row[0] if row and row[0] else None

        # Elegir colegio con mayor tasa de direccion util si no viene dado.
        if establecimiento_id is None:
            cur.execute("""
                SELECT m.id_establecimiento
                FROM matricula m JOIN estudiante e ON e.id_estudiante = m.id_estudiante
                WHERE m.anio_escolar = %s AND m.estado = 'Activa'
                GROUP BY m.id_establecimiento
                HAVING COUNT(*) >= 50
                ORDER BY (COUNT(*) FILTER (WHERE e.domicilio ~ '[0-9]'))::float / COUNT(*) DESC
                LIMIT 1
            """, (anio,))
            row = cur.fetchone()
            establecimiento_id = row[0] if row else None

        cur.execute("""
            SELECT est.nombre, est.rbd,
                   e.nombres, e.apellido_paterno, m.curso,
                   e.calle, e.numero, e.sector, e.comuna, e.domicilio
            FROM matricula m
            JOIN estudiante e ON e.id_estudiante = m.id_estudiante
            JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento
            WHERE m.anio_escolar = %s AND m.estado = 'Activa'
              AND m.id_establecimiento = %s
              AND e.domicilio IS NOT NULL AND e.domicilio ~ '[0-9]'
              AND (e.comuna IS NOT NULL AND trim(e.comuna) <> '')
            ORDER BY random()
            LIMIT %s
        """, (anio, establecimiento_id, limite))

        filas = cur.fetchall()
        nombre_colegio = filas[0][0] if filas else ""
        rbd = filas[0][1] if filas else ""
        muestra = []
        for r in filas:
            nombres, ap_pat, curso, calle, numero, sector, comuna, domicilio = r[2:]
            iniciales = f"{(nombres or '?')[:1]}.{(ap_pat or '?')[:1]}."
            # Direccion limpia para geocodificar (quita ruido y 'Cerro X' -> mejor tasa en OSM).
            dir_geo = limpiar_direccion_geo(calle or domicilio, numero, sector, comuna)
            muestra.append({
                "etiqueta": iniciales,
                "curso": curso,
                "comuna": comuna,
                "direccion_geo": dir_geo,
            })

        return {
            "anio": anio,
            "id_establecimiento": establecimiento_id,
            "nombre_colegio": nombre_colegio,
            "rbd": rbd,
            "muestra": muestra,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="Error al obtener muestra geo: " + str(e))
    finally:
        cur.close()
        conn.close()