# services/proyeccion_service.py
"""Proyeccion de demanda contra cupos, alertas y monitoreo SLEP del proceso anual (steering 28).
demanda = continuidad (matriculas vigentes del anio destino por grado, sin 'No renueva', 'Egresado' ni anuladas)
        + nuevos SAE del grado que aun no tienen matricula del anio (sin doble conteo).
oferta  = suma de cupos ofrecidos de la estructura del anio. Solo conteos: nada de RUN ni nombres."""
import io
import time
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
import reglas_oferta
import reglas_promocion as rp
import reglas_proceso_anual as rpa
import reglas_proyeccion as rpy
import reglas_panel_proceso as rpp
import reglas_cuadro_proyeccion as rcp
import roles
from database import get_db_connection
from filtros_curso import sql_clave
from services import proceso_anual_service as pas
from services import aviso_service, sae_service
from services.modulo_academico import existe_tabla
_EXCLUIDOS = ", ".join(str(t) for t in sorted(rp.TIPOS_EXCLUIDOS))
_SQL_ES_CONFIRMADO = "(lower(COALESCE(m.estado_renovacion, '')) = 'pendiente firma' OR m.estado = 'Pendiente Firma')"
_SQL_ES_FIRMADO = "(lower(COALESCE(m.estado_renovacion, '')) = 'firmada')"
def _etiqueta_grado(tipo: int, grado: int) -> str:
    nivel = rp.nivel_de_tipo(tipo)
    if tipo in rp.TIPOS_MEDIA:
        return f"{grado}° medio" + ("" if tipo == 310 else " técnico-profesional")
    if tipo in rp.TIPOS_BASICA:
        return f"{grado}° básico"
    if tipo in rp.TIPOS_PARVULARIA and grado in rp.ETIQUETA_PARVULARIA:
        return {4: "Pre-kínder (NT1)", 5: "Kínder (NT2)"}.get(grado, rp.ETIQUETA_PARVULARIA[grado])
    return f"{nivel or 'Tipo ' + str(tipo)} (grado {grado})"
def _conteos_por_grado(cur, id_est: int, anio: int) -> dict:
    cur.execute(
        f"SELECT m.cod_tipo_ensenanza, m.cod_grado, COUNT(*) FILTER (WHERE {pas.SQL_ES_VIGENTE}), "
        f"COUNT(*) FILTER (WHERE {reglas_oferta.SQL_ES_MATRICULADO}), COUNT(*) FILTER (WHERE {_SQL_ES_CONFIRMADO}), "
        f"COUNT(*) FILTER (WHERE {_SQL_ES_FIRMADO}) FROM matriculas.matricula m "
        f"WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND m.estado <> 'Anulada' "
        f"AND m.cod_tipo_ensenanza IS NOT NULL AND m.cod_tipo_ensenanza NOT IN ({_EXCLUIDOS}) "
        "GROUP BY m.cod_tipo_ensenanza, m.cod_grado", (id_est, anio))
    return {(f[0], f[1]): {"continuidad": f[2], "matriculados": f[3], "confirmados": f[4], "firmados": f[5]} for f in cur.fetchall()}
def _nuevos_sae_por_grado(cur, id_est: int, anio: int) -> dict:
    cur.execute(
        "SELECT r.cod_tipo_ensenanza, r.cod_grado, COUNT(*) FROM matriculas.sae_resultado r "
        "WHERE r.anio = %s AND r.id_establecimiento = %s AND r.estado_sae = 'nuevo' AND NOT EXISTS ("
        "SELECT 1 FROM matriculas.matricula m JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante "
        "WHERE m.id_establecimiento = r.id_establecimiento AND m.anio_escolar = r.anio AND m.estado <> 'Anulada' "
        "AND (regexp_replace(upper(e.run_ipe), '[^0-9K]', '', 'g') = regexp_replace(upper(r.run), '[^0-9K]', '', 'g') "
        "OR (regexp_replace(upper(r.run), '[^0-9K]', '', 'g') ~ '^100[0-9]{6,}$' "
        "AND left(regexp_replace(upper(e.run_ipe), '[^0-9K]', '', 'g'), -1) = regexp_replace(upper(r.run), '[^0-9K]', '', 'g')))) "
        "GROUP BY r.cod_tipo_ensenanza, r.cod_grado", (anio, id_est))
    return {(f[0], f[1]): f[2] for f in cur.fetchall()}
def _pares_estructura(cur, id_est: int, anio: int, estructura: list) -> list:
    """(tipo, grado) de los cursos del anio para la equivalencia de media: la estructura confirmada o en borrador
    (oferta_educativa); si no hay estructura, la tabla curso del anio."""
    if estructura:
        return [(o["cod_tipo_ensenanza"], o["cod_grado"]) for o in estructura]
    try:
        if not existe_tabla(cur, "curso"):
            return []
        cur.execute("SAVEPOINT pares_curso")
        try:
            cur.execute("SELECT DISTINCT cod_tipo_ensenanza, cod_grado FROM matriculas.curso WHERE id_establecimiento = %s AND anio = %s",
                        (id_est, anio))
            return [(f[0], f[1]) for f in cur.fetchall()]
        except Exception:
            cur.execute("ROLLBACK TO SAVEPOINT pares_curso")
            return []
    except Exception:
        return []
def _conteos_por_curso(cur, id_est: int, anio: int) -> dict:
    cur.execute(
        f"SELECT o.cod_tipo_ensenanza, o.cod_grado, o.letra, COUNT(m.id_matricula) FILTER (WHERE {reglas_oferta.SQL_ES_MATRICULADO}), "
        f"COUNT(m.id_matricula) FILTER (WHERE {reglas_oferta.SQL_ES_EN_PROCESO}) FROM matriculas.oferta_educativa o "
        "LEFT JOIN matriculas.matricula m ON m.id_establecimiento = o.id_establecimiento AND m.anio_escolar = o.anio "
        f"AND {sql_clave('m.curso')} = {sql_clave('o.curso_etiqueta')} WHERE o.id_establecimiento = %s AND o.anio = %s "
        "GROUP BY o.cod_tipo_ensenanza, o.cod_grado, o.letra", (id_est, anio))
    return {(f[0], f[1], f[2] or ""): (f[3], f[4]) for f in cur.fetchall()}
def _prematricula_en_curso_no_confirmado(cur, id_est: int, anio: int) -> int:
    cur.execute(
        f"SELECT COUNT(*) FROM matriculas.matricula m WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND {pas.SQL_ES_VIGENTE} "
        f"AND m.cod_tipo_ensenanza NOT IN ({_EXCLUIDOS}) AND NOT EXISTS (SELECT 1 FROM matriculas.oferta_educativa o "
        "WHERE o.id_establecimiento = m.id_establecimiento AND o.anio = m.anio_escolar "
        f"AND {sql_clave('o.curso_etiqueta')} = {sql_clave('m.curso')})", (id_est, anio))
    return int(cur.fetchone()[0] or 0)
def _modificaciones_tras_activar(cur, id_est: int, anio: int) -> int:
    if not existe_tabla(cur, pas.T_EVENTO):
        return 0
    cur.execute("SELECT COUNT(*) FROM matriculas.proceso_anual_evento WHERE id_establecimiento = %s AND anio = %s "
                "AND tipo = 'estructura_modificada'", (id_est, anio))
    return int(cur.fetchone()[0] or 0)
_ORDEN_ESTADO = {rpy.SIN_OFERTA: 0, rpy.DEFICIT: 1, rpy.HOLGURA_EXCESIVA: 2, rpy.SIN_DEMANDA: 3, rpy.EQUILIBRADO: 4}
def proyeccion_cur(cur, id_est: int, anio: int, calc=None) -> dict:
    calc = calc or pas.calcular_estado(cur, id_est, anio)
    estructura = calc["estructura"]
    por_grado = _conteos_por_grado(cur, id_est, anio)
    nuevos = _nuevos_sae_por_grado(cur, id_est, anio) if calc["lista_sae"] else {}
    por_curso = _conteos_por_curso(cur, id_est, anio) if estructura else {}
    # Educacion especial: alimenta oferta y cupos pero queda fuera de la proyeccion (steering 28, decision 5).
    # Equivalencia de media: la demanda 310 de un grado sin cursos 310 pero con cursos TP se cuenta en el grupo TP; los tipos TP
    # de un mismo grado forman un solo grupo (reglas_proyeccion.construir_grupos_media).
    grupos = rpy.construir_grupos_media(_pares_estructura(cur, id_est, anio, estructura))
    demanda_cruda = [{"cod_tipo_ensenanza": t, "cod_grado": g, "continuidad": por_grado.get((t, g), {}).get("continuidad", 0),
                      "nuevos_sae": nuevos.get((t, g), 0)} for t, g in sorted(set(por_grado) | set(nuevos))
                     if not rp.es_especial(t) and (por_grado.get((t, g), {}).get("continuidad", 0) or nuevos.get((t, g), 0))]
    por_grado = rpy.agrupar_conteos(por_grado, grupos)
    nuevos = rpy.agrupar_conteos(nuevos, grupos)
    claves = {c for c in set(por_grado) | set(nuevos) | {rpy.grupo_de(grupos, o["cod_tipo_ensenanza"], o["cod_grado"]) for o in estructura}
              if not rp.es_especial(c[0])}
    grados = []
    for tipo, grado in sorted(claves):
        cursos = [o for o in estructura if rpy.grupo_de(grupos, o["cod_tipo_ensenanza"], o["cod_grado"]) == (tipo, grado)]
        c = por_grado.get((tipo, grado), {})
        p = rpy.proyectar_grado(c.get("continuidad", 0), nuevos.get((tipo, grado), 0), [reglas_oferta.limite_cupos(o["capacidad_autorizada"], o["cupos_ofrecidos"]) or 0 for o in cursos])
        p.update({
            "cod_tipo_ensenanza": tipo, "cod_grado": grado, "etiqueta": _etiqueta_grado(tipo, grado),
            "avance": rpy.avance(c.get("matriculados", 0), c.get("confirmados", 0), c.get("firmados", 0), p["demanda"]),
            "cursos": [{"letra": o["letra"], "etiqueta": o["curso_etiqueta"], "capacidad": o["capacidad_autorizada"],
                        "cupos": reglas_oferta.limite_cupos(o["capacidad_autorizada"], o["cupos_ofrecidos"]), "matriculados": por_curso.get((o["cod_tipo_ensenanza"], o["cod_grado"], o["letra"]), (0, 0))[0],
                        "en_proceso": por_curso.get((o["cod_tipo_ensenanza"], o["cod_grado"], o["letra"]), (0, 0))[1]} for o in cursos],
        })
        grados.append(p)
    fila = calc["fila"] or {}
    sae = sae_service._resumen_colegio_cur(cur, anio, id_est) if calc["lista_sae"] else None
    conteos_sae = (sae or {}).get("conteos", {})
    alertas = rpy.construir_alertas(
        estado_proceso=fila.get("estado") or rpa.NO_INICIADO, sae_aplicable=calc["sae_aplicable"], lista_sae=calc["lista_sae"],
        sae_no_aplica=calc["no_aplica"], estructura_confirmada=bool(fila.get("estructura_confirmada_en")), grados=grados,
        cursos=[{"etiqueta": o["curso_etiqueta"], "capacidad": o["capacidad_autorizada"],
                  "cupos": reglas_oferta.limite_cupos(o["capacidad_autorizada"], o["cupos_ofrecidos"])} for o in estructura],
        pasos_pendientes=rpa.faltantes(calc["checklist"]),
        prematricula_fuera_lista=conteos_sae.get("prematriculas_fuera_de_lista") if sae else None,
        continua_sin_prematricula=conteos_sae.get("continua_sin_prematricula") if sae else None,
        prematricula_curso_no_confirmado=_prematricula_en_curso_no_confirmado(cur, id_est, anio) if estructura else 0,
        modificaciones_tras_activar=_modificaciones_tras_activar(cur, id_est, anio) if fila.get("estado") == rpa.ACTIVO else 0)
    total = rpy.proyectar_grado(sum(g["continuidad"] for g in grados), sum(g["nuevos_sae"] for g in grados),
                                sum(g["oferta"] for g in grados))
    av = rpy.avance(sum(g["avance"]["matriculados"] for g in grados), sum(g["avance"]["confirmados"] for g in grados),
                    sum(g["avance"]["firmados"] for g in grados), total["demanda"])
    return {"anio": anio, "id_establecimiento": id_est, "estado": fila.get("estado") or rpa.NO_INICIADO,
            "sae": {"aplicable": calc["sae_aplicable"], "lista_cargada": calc["lista_sae"], "no_aplica": calc["no_aplica"]},
            "grados": grados, "demanda_cruda": demanda_cruda, "totales": {"demanda": total["demanda"], "oferta": total["oferta"], "diferencia": total["diferencia"],
                                          "continuidad": total["continuidad"], "nuevos_sae": total["nuevos_sae"], "avance": av},
            "alertas": alertas, "alertas_por_nivel": rpy.contar_por_nivel(alertas)}
def alertas_cur(cur, id_est: int, anio: int, calc=None) -> list:
    return proyeccion_cur(cur, id_est, anio, calc)["alertas"]
def _exigir_colegio_sin_alcance(usuario: dict) -> None:
    if usuario.get("alcance_cursos") is not None:
        raise HTTPException(status_code=403, detail="Su perfil esta limitado a sus cursos y no puede ver la proyeccion del colegio.")
def proyeccion_colegio(usuario: dict, anio: int, id_est: int) -> dict:
    _exigir_colegio_sin_alcance(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, "oferta_educativa"):
            raise HTTPException(status_code=503, detail="Proyeccion no disponible: falta aplicar la migracion apply_oferta_educativa_migration.py.")
        return proyeccion_cur(cur, id_est, anio)
    finally:
        cur.close()
        conn.close()
def alertas_colegio(usuario: dict, anio: int, id_est: int) -> dict:
    p = proyeccion_colegio(usuario, anio, id_est)
    return {"anio": anio, "id_establecimiento": id_est, "alertas": p["alertas"], "por_nivel": p["alertas_por_nivel"]}
# ------------------------------------------------------------------ nuevos SAE por matricular (Admision Escolar)
def _nuevos_sae_filas(cur, id_est: int, anio: int) -> list:
    """Alumnos 'nuevo' de la lista vigente sin matricula del anio no anulada en el colegio (la misma definicion de
    _nuevos_sae_por_grado). Sin contactos: solo RUN, nombre y grado."""
    cur.execute(
        "SELECT r.run, r.nombre, r.cod_tipo_ensenanza, r.cod_grado, r.grado_texto FROM matriculas.sae_resultado r "
        "WHERE r.anio = %s AND r.id_establecimiento = %s AND r.estado_sae = 'nuevo' AND NOT EXISTS ("
        "SELECT 1 FROM matriculas.matricula m JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante "
        "WHERE m.id_establecimiento = r.id_establecimiento AND m.anio_escolar = r.anio AND m.estado <> 'Anulada' "
        "AND (regexp_replace(upper(e.run_ipe), '[^0-9K]', '', 'g') = regexp_replace(upper(r.run), '[^0-9K]', '', 'g') "
        "OR (regexp_replace(upper(r.run), '[^0-9K]', '', 'g') ~ '^100[0-9]{6,}$' "
        "AND left(regexp_replace(upper(e.run_ipe), '[^0-9K]', '', 'g'), -1) = regexp_replace(upper(r.run), '[^0-9K]', '', 'g')))) "
        "ORDER BY r.cod_tipo_ensenanza, r.cod_grado, r.nombre", (anio, id_est))
    return [{"run": f[0], "nombre": f[1], "cod_tipo_ensenanza": f[2], "cod_grado": f[3], "grado_texto": f[4]} for f in cur.fetchall()]
def nuevos_sae_por_matricular_cur(cur, id_est: int, anio: int, tipo=None, grado=None, con_lista: bool = True) -> dict:
    """Nuevos SAE sin matricular del colegio. Con tipo y grado (el curso filtrado) devuelve solo los de ese grado, aplicando la
    equivalencia 310/TP de la proyeccion (steering 28). `total` y `por_grado` son del colegio completo; `items` solo si con_lista."""
    if sae_service.obtener_lista_vigente(cur, anio, id_est) is None:
        return {"anio": anio, "id_establecimiento": id_est, "lista_no_cargada": True, "total": 0, "total_grado": None,
                "por_grado": [], "items": []}
    grupos = rpy.construir_grupos_media(_pares_estructura(cur, id_est, anio, pas._estructura(cur, id_est, anio)))
    filas = [f for f in _nuevos_sae_filas(cur, id_est, anio) if f["cod_tipo_ensenanza"] is not None and not rp.es_especial(f["cod_tipo_ensenanza"])]
    for f in filas:
        f["grupo_tipo"], f["grupo_grado"] = rpy.grupo_de(grupos, f["cod_tipo_ensenanza"], f["cod_grado"])
    por_grado = {}
    for f in filas:
        k = (f["grupo_tipo"], f["grupo_grado"])
        por_grado[k] = por_grado.get(k, 0) + 1
    seleccion = filas
    total_grado = None
    if tipo is not None and grado is not None:
        destino = rpy.grupo_de(grupos, int(tipo), int(grado))
        seleccion = [f for f in filas if (f["grupo_tipo"], f["grupo_grado"]) == destino]
        total_grado = len(seleccion)
    return {"anio": anio, "id_establecimiento": id_est, "lista_no_cargada": False, "total": len(filas), "total_grado": total_grado,
            "por_grado": [{"cod_tipo_ensenanza": t, "cod_grado": g, "etiqueta": _etiqueta_grado(t, g), "cantidad": n}
                          for (t, g), n in sorted(por_grado.items())],
            "items": seleccion if con_lista else []}
def nuevos_sae_por_matricular(usuario: dict, anio: int, id_est: int, tipo=None, grado=None) -> dict:
    """Perfiles con resumen SAE ven el conteo; solo quien puede ver los nuevos pendientes recibe la lista nominal.
    Perfiles acotados por curso: 403 (misma regla que el resumen SAE)."""
    rol = usuario.get("rol")
    if not roles.puede_ver_resumen_sae(rol):
        raise HTTPException(status_code=403, detail="Su perfil no puede ver la lista SAE.")
    _exigir_colegio_sin_alcance(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        return nuevos_sae_por_matricular_cur(cur, id_est, anio, tipo, grado, roles.puede_ver_nuevos_sae_pendientes(rol))
    finally:
        cur.close()
        conn.close()
# ------------------------------------------------------------------ cuadro «Proyeccion» del Panel de Control
def _conteos_panel_por_grado(cur, id_est: int, anio: int) -> dict:
    """Matriculados, por confirmar y pendientes de firma por (tipo, grado), con las mismas definiciones del Panel de Control
    (reglas_panel_proceso) y sin adultos ni especial (igual que la proyeccion). Alumnos distintos."""
    cur.execute(
        f"SELECT m.cod_tipo_ensenanza, m.cod_grado, COUNT(DISTINCT m.id_estudiante) FILTER (WHERE {rpp.SQL_MATRICULADO}), "
        f"COUNT(DISTINCT m.id_estudiante) FILTER (WHERE {rpp.SQL_POR_CONFIRMAR}), "
        f"COUNT(DISTINCT m.id_estudiante) FILTER (WHERE {rpp.SQL_PENDIENTE}) FROM matriculas.matricula m "
        "WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND m.estado <> 'Anulada' "
        f"AND m.cod_tipo_ensenanza IS NOT NULL AND m.cod_tipo_ensenanza NOT IN ({_EXCLUIDOS}) "
        "GROUP BY m.cod_tipo_ensenanza, m.cod_grado", (id_est, anio))
    return {(f[0], f[1]): {"matriculados": f[2], "por_confirmar": f[3], "pendientes_firma": f[4]} for f in cur.fetchall()}
def cuadro_cur(cur, id_est: int, anio: int, calc=None, p=None, codigos=None) -> dict:
    """Cuadro de un colegio: proyectados (la misma demanda de proyeccion_cur, con la equivalencia 310/TP), matriculados, por
    confirmar, nuevos SAE sin matricular, pendientes de firma, capacidad, vacantes y los dos porcentajes, mas el desglose por nivel.
    codigos: tipos de ensenanza del filtro de nivel del Panel (None = todos). Trae `_filas` para la vista SLEP."""
    calc = calc or pas.calcular_estado(cur, id_est, anio)
    p = p or proyeccion_cur(cur, id_est, anio, calc)
    estructura = calc["estructura"]
    grupos = rpy.construir_grupos_media(_pares_estructura(cur, id_est, anio, estructura))
    panel = rpy.agrupar_conteos(_conteos_panel_por_grado(cur, id_est, anio), grupos)
    filas = []
    for g in p["grados"]:
        tipo = g["cod_tipo_ensenanza"]
        if tipo in rp.TIPOS_EXCLUIDOS or (codigos and tipo not in codigos):
            continue
        c = panel.get((tipo, g["cod_grado"]), {})
        filas.append(rcp.fila_nivel(
            rp.nivel_de_tipo(tipo) or f"Tipo {tipo}", capacidad=sum((cu.get("capacidad") or 0) for cu in g["cursos"]),
            proyectados=g["demanda"], matriculados=c.get("matriculados", 0), por_confirmar=c.get("por_confirmar", 0),
            pendientes_firma=c.get("pendientes_firma", 0), nuevos_pendientes=g["nuevos_sae"]))
    sae = rcp.SAE_CARGADA if calc["lista_sae"] else (rcp.SAE_NO_APLICA if (calc["no_aplica"] or not calc["sae_aplicable"]) else rcp.SAE_PENDIENTE)
    cuadro = rcp.armar_cuadro(filas, sae_estado=sae, sae_aplicable=calc["sae_aplicable"], tiene_estructura=bool(estructura))
    cuadro.update({"anio": anio, "id_establecimiento": id_est, "estado": p["estado"], "_filas": filas})
    return cuadro
def _totales_panel_colegio(cur, id_est: int, anio: int) -> dict:
    """Matriculados, por confirmar y pendientes de firma del colegio en TODOS sus niveles (incluye especial y adultos), alumnos
    distintos y con las mismas definiciones del monitoreo (`_resumen_proceso_por_colegio`), por eso coinciden con la Vista ejecutiva."""
    cur.execute(
        f"SELECT COUNT(DISTINCT m.id_estudiante) FILTER (WHERE {rpp.SQL_MATRICULADO}), "
        f"COUNT(DISTINCT m.id_estudiante) FILTER (WHERE {rpp.SQL_POR_CONFIRMAR}), "
        f"COUNT(DISTINCT m.id_estudiante) FILTER (WHERE {rpp.SQL_PENDIENTE}) FROM matriculas.matricula m "
        "WHERE m.id_establecimiento = %s AND m.anio_escolar = %s", (id_est, anio))
    f = cur.fetchone() or (0, 0, 0)
    return {"matriculados": int(f[0] or 0), "por_confirmar": int(f[1] or 0), "pendientes_firma": int(f[2] or 0)}
def _conteos_panel_por_curso_oferta(cur, id_est: int, anio: int) -> list:
    """Una fila por curso de oferta_educativa del anio (cualquier tipo de ensenanza) con su capacidad y sus conteos del Panel."""
    cur.execute(
        "SELECT o.cod_tipo_ensenanza, o.cod_grado, o.letra, o.curso_etiqueta, o.capacidad_autorizada, "
        f"COUNT(DISTINCT m.id_estudiante) FILTER (WHERE {rpp.SQL_MATRICULADO}), "
        f"COUNT(DISTINCT m.id_estudiante) FILTER (WHERE {rpp.SQL_POR_CONFIRMAR}) FROM matriculas.oferta_educativa o "
        "LEFT JOIN matriculas.matricula m ON m.id_establecimiento = o.id_establecimiento AND m.anio_escolar = o.anio "
        f"AND {sql_clave('m.curso')} = {sql_clave('o.curso_etiqueta')} WHERE o.id_establecimiento = %s AND o.anio = %s "
        "GROUP BY o.cod_tipo_ensenanza, o.cod_grado, o.letra, o.curso_etiqueta, o.capacidad_autorizada "
        "ORDER BY o.cod_tipo_ensenanza, o.cod_grado, o.letra", (id_est, anio))
    return [{"curso": f[3] or f"{f[1]}° {f[2] or ''}".strip(), "capacidad": f[4], "matriculados": f[5], "por_confirmar": f[6]}
            for f in cur.fetchall()]
def cuadro_establecimiento_cur(cur, id_est: int, anio: int) -> dict:
    """Cuadro «Matricula {anio} del establecimiento» para un colegio que no participa del SAE: todos sus niveles."""
    cursos = _conteos_panel_por_curso_oferta(cur, id_est, anio)
    hay_oferta = bool(cursos)
    totales = _totales_panel_colegio(cur, id_est, anio)
    fuera = totales["matriculados"] - sum(c["matriculados"] for c in cursos)
    fuera_pc = totales["por_confirmar"] - sum(c["por_confirmar"] for c in cursos)
    if fuera > 0 or fuera_pc > 0:
        cursos.append({"curso": "Sin curso en la estructura", "capacidad": 0, "matriculados": max(fuera, 0), "por_confirmar": max(fuera_pc, 0)})
    cuadro = rcp.armar_cuadro_establecimiento(cursos, totales, sin_estructura=not hay_oferta)
    cuadro.update({"anio": anio, "id_establecimiento": id_est})
    return cuadro
def _no_requiere_proceso(cur, id_est: int, anio: int) -> bool:
    return not rpa.requiere_proceso(pas._tipos_impartidos(cur, id_est, anio))
def cuadro_colegio(usuario: dict, anio: int, id_est: int, codigos=None) -> dict:
    _exigir_colegio_sin_alcance(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, "oferta_educativa"):
            raise HTTPException(status_code=503, detail="Proyeccion no disponible: falta aplicar la migracion apply_oferta_educativa_migration.py.")
        if _no_requiere_proceso(cur, id_est, anio):
            return cuadro_establecimiento_cur(cur, id_est, anio)
        c = cuadro_cur(cur, id_est, anio, codigos=codigos)
        c.pop("_filas")
        return c
    finally:
        cur.close()
        conn.close()
_CACHE_CUADRO: dict = {}
def _cuadros_de_colegios(ids: list, anio: int, codigos) -> list:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        return [cuadro_cur(cur, i, anio, codigos=codigos) for i in ids]
    finally:
        cur.close()
        conn.close()
def cuadro_slep(usuario: dict, anio: int, codigos=None, usar_cache: bool = True) -> dict:
    """Vista agregada de todos los establecimientos (solo nivel central y TI). Mismo calculo por hilos y cache de 90 s del monitoreo."""
    _exigir_colegio_sin_alcance(usuario)
    clave = (int(anio), tuple(sorted(codigos or ())))
    guardado = _CACHE_CUADRO.get(clave)
    if usar_cache and guardado and (time.monotonic() - guardado[0]) < _TTL_MONITOREO_S:
        return guardado[1]
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, "oferta_educativa"):
            raise HTTPException(status_code=503, detail="Proyeccion no disponible: falta aplicar la migracion apply_oferta_educativa_migration.py.")
        cur.execute("SELECT e.id_establecimiento FROM matriculas.establecimiento e ORDER BY e.id_establecimiento")
        ids = [f[0] for f in cur.fetchall()]
    finally:
        cur.close()
        conn.close()
    n = max(1, min(_HILOS_MONITOREO, len(ids)))
    with ThreadPoolExecutor(max_workers=n) as pool:
        partes = list(pool.map(lambda g: _cuadros_de_colegios(g, anio, codigos), [ids[i::n] for i in range(n)]))
    cuadro = rcp.combinar_cuadros([c for parte in partes for c in parte])
    cuadro.update({"anio": anio, "id_establecimiento": None})
    _CACHE_CUADRO[clave] = (time.monotonic(), cuadro)
    return cuadro
# ------------------------------------------------------------------ monitoreo SLEP
def _peor_estado(grados: list):
    estados = [g["estado"] for g in grados]
    return min(estados, key=lambda e: _ORDEN_ESTADO[e]) if estados else None
def _resumen_proceso_por_colegio(cur, anio: int, id_establecimiento=None) -> dict:
    """Conteos del proceso de matricula por colegio, en dos consultas agregadas (sin datos personales).
    Mismas definiciones que el Panel de Control (reglas_panel_proceso)."""
    a, ant = int(anio), int(anio) - 1
    en_a = f"m.anio_escolar = {a}"
    cols = [
        ("matriculados", rpp.SQL_MATRICULADO), ("por_confirmar", rpp.SQL_POR_CONFIRMAR),
        ("pendiente_renovacion", rpp.SQL_PENDIENTE_RENOVACION), ("pendiente_nuevas", rpp.SQL_PENDIENTE_NUEVA),
        ("firmada_clave_unica", rpp.SQL_FIRMADA_CU), ("firmada_papel", rpp.SQL_FIRMADA_PAPEL), ("no_renueva", rpp.SQL_NO_RENUEVA),
        ("matriculas_nuevas",
         f"({rpp._BASE_VIGENTE} AND {rpp._REN} <> 'no renueva' AND NOT EXISTS (SELECT 1 FROM matriculas.matricula p "
         f"WHERE p.id_estudiante = m.id_estudiante AND p.id_establecimiento = m.id_establecimiento "
         f"AND p.anio_escolar = {ant} AND p.estado <> 'Anulada'))"),
    ]
    sel = ", ".join(f"COUNT(DISTINCT m.id_estudiante) FILTER (WHERE {en_a} AND {c})" for _, c in cols)
    alumnos = (f"COUNT(DISTINCT m.id_estudiante) FILTER (WHERE m.fecha_retiro IS NULL AND m.estado IN ('Activa', 'Pendiente Retiro', 'Pendiente Firma') "
               f"AND {rpp._REN} NOT IN ('egresado', 'no renueva'))")
    mov = (f"MAX(m.fecha_matricula) FILTER (WHERE {en_a} AND m.estado <> 'Anulada' AND {rpp._REN} <> 'por renovar' "
           "AND m.fecha_matricula <= CURRENT_DATE), "
           f"MAX(m.firma_manual_en) FILTER (WHERE {en_a})")
    cur.execute(
        f"SELECT m.id_establecimiento, {sel}, {alumnos}, {mov} FROM matriculas.matricula m "
        f"WHERE m.anio_escolar IN ({ant}, {a}) AND (%s::int IS NULL OR m.id_establecimiento = %s) GROUP BY m.id_establecimiento",
        (id_establecimiento, id_establecimiento))
    res = {}
    for f in cur.fetchall():
        d = {nombre: int(f[1 + i] or 0) for i, (nombre, _) in enumerate(cols)}
        n = 1 + len(cols)
        d["alumnos"] = int(f[n] or 0)
        d["ultimo_movimiento"] = f[n + 1]
        d["_firma_manual_en"] = f[n + 2]
        d["egresados"] = 0
        res[f[0]] = d
    # Ultima firma digital (SIMPLE) del año.
    if existe_tabla(cur, "firma_matricula"):
        cur.execute(
            "SELECT m.id_establecimiento, MAX(fm.fecha_firma) FROM matriculas.firma_matricula fm "
            "JOIN matriculas.matricula m ON m.id_matricula = fm.id_matricula WHERE m.anio_escolar = %s "
            "AND (%s::int IS NULL OR m.id_establecimiento = %s) GROUP BY m.id_establecimiento", (a, id_establecimiento, id_establecimiento))
        for id_est, fecha in cur.fetchall():
            if id_est in res and fecha is not None:
                res[id_est]["_firma_digital_en"] = fecha
    # Egresados y 'No renueva' marcados en la matricula del año anterior (mismo criterio que el Panel de Control).
    cur.execute(
        "SELECT m.id_establecimiento, m.id_estudiante, " + rpp._REN + " FROM matriculas.matricula m "
        f"WHERE m.anio_escolar = {ant} AND m.estado <> 'Anulada' AND {rpp._REN} IN ('egresado', 'no renueva') "
        "AND (%s::int IS NULL OR m.id_establecimiento = %s) AND NOT EXISTS (SELECT 1 FROM matriculas.matricula m2 "
        "WHERE m2.id_estudiante = m.id_estudiante AND m2.id_establecimiento = m.id_establecimiento "
        f"AND m2.anio_escolar = {a} AND m2.estado IN ('Activa', 'Pendiente Retiro', 'Pendiente Firma') AND m2.fecha_retiro IS NULL "
        "AND lower(COALESCE(m2.estado_renovacion, '')) NOT IN ('no renueva', 'egresado'))", (id_establecimiento, id_establecimiento))
    previos = {}
    for id_est, id_alumno, marca in cur.fetchall():
        previos.setdefault(id_est, {}).setdefault(marca, set()).add(id_alumno)
    for id_est, marcas in previos.items():
        d = res.setdefault(id_est, {k: 0 for k in ("matriculados", "por_confirmar", "pendiente_renovacion", "pendiente_nuevas",
                                                    "firmada_clave_unica", "firmada_papel", "no_renueva", "matriculas_nuevas", "alumnos", "egresados")})
        d["egresados"] = len(marcas.get("egresado", ()))
        d["no_renueva"] += len(marcas.get("no renueva", ()))
    for d in res.values():
        fechas = [_fecha(d.get("ultimo_movimiento")), _fecha(d.pop("_firma_manual_en", None)), _fecha(d.pop("_firma_digital_en", None))]
        fechas = [f for f in fechas if f is not None]
        d["ultimo_movimiento"] = max(fechas) if fechas else None
    return res
def _fecha(v):
    return v.date() if hasattr(v, "date") and callable(v.date) else v
_VACIO = {"matriculados": 0, "por_confirmar": 0, "pendiente_renovacion": 0, "pendiente_nuevas": 0, "firmada_clave_unica": 0,
          "firmada_papel": 0, "no_renueva": 0, "matriculas_nuevas": 0, "alumnos": 0, "egresados": 0, "ultimo_movimiento": None}
def _pesos_tipos(cur, id_est: int, anio: int) -> dict:
    """{cod_tipo_ensenanza: matriculas no anuladas del ano y del anterior}; los tipos solo de la oferta del ano van con 0.
    Insumo de reglas_vista_ejecutiva.clasificar_subgrupo (solo se consulta para colegios que no requieren proceso)."""
    cur.execute("SELECT cod_tipo_ensenanza, COUNT(*) FROM matriculas.matricula WHERE id_establecimiento = %s "
                "AND anio_escolar IN (%s, %s) AND estado <> 'Anulada' AND cod_tipo_ensenanza IS NOT NULL GROUP BY 1",
                (id_est, anio - 1, anio))
    pesos = {int(t): int(n) for t, n in cur.fetchall()}
    if existe_tabla(cur, "oferta_educativa"):
        cur.execute("SELECT DISTINCT cod_tipo_ensenanza FROM matriculas.oferta_educativa WHERE anio = %s AND id_establecimiento = %s",
                    (anio, id_est))
        for (t,) in cur.fetchall():
            if t is not None:
                pesos.setdefault(int(t), 0)
    return pesos
def fila_monitoreo(cur, id_est: int, rbd, nombre, anio: int, resumen: dict = None, hoy=None) -> dict:
    calc = pas.calcular_estado(cur, id_est, anio)
    p = proyeccion_cur(cur, id_est, anio, calc)
    sae = "cargada" if calc["lista_sae"] else ("no_aplica" if (calc["no_aplica"] or not calc["sae_aplicable"]) else "pendiente")
    av = p["totales"]["avance"]
    cuadro = cuadro_cur(cur, id_est, anio, calc, p)
    ct = cuadro["totales"]
    r = {**_VACIO, **(resumen or {})}
    fila_proceso = calc["fila"] or {}
    estructura = calc["estructura"]
    sin_capacidad = sum(1 for o in estructura if not ((o.get("capacidad_autorizada") or 0) > 0))
    pendientes = r["pendiente_renovacion"] + r["pendiente_nuevas"]
    firmadas = r["firmada_clave_unica"] + r["firmada_papel"]
    total_proceso = r["por_confirmar"] + pendientes + firmadas
    avance = rpp.avance_pct(firmadas, total_proceso)
    tipos = pas._tipos_impartidos(cur, id_est, anio)
    requiere = rpa.requiere_proceso(tipos)
    estado = p["estado"]
    confirmada = bool(fila_proceso.get("estructura_confirmada_en"))
    return {"id_establecimiento": id_est, "rbd": rbd, "nombre": nombre, "estado": estado, "sae": sae,
            "sae_aplicable": calc["sae_aplicable"], "demanda": p["totales"]["demanda"], "oferta": p["totales"]["oferta"],
            "diferencia": p["totales"]["diferencia"], "estado_proyeccion": _peor_estado(p["grados"]),
            "pct_matriculados": av["pct_matriculados"], "pct_confirmados": av["pct_confirmados"], "pct_firmados": av["pct_firmados"],
            "alertas": p["alertas_por_nivel"], "pasos_pendientes": len(rpa.faltantes(calc["checklist"])),
            "estructura_confirmada": confirmada, "fecha_activacion": pas._iso(fila_proceso.get("activado_en")),
            "cursos_estructura": len(estructura), "cursos_sin_capacidad": sin_capacidad,
            "matriculados": r["matriculados"], "por_confirmar": r["por_confirmar"], "pendientes_firma": pendientes,
            "firmadas_clave_unica": r["firmada_clave_unica"], "firmadas_papel": r["firmada_papel"], "firmadas": firmadas,
            "matriculas_nuevas": r["matriculas_nuevas"], "no_renueva": r["no_renueva"], "egresados": r["egresados"],
            "proyectados": ct["proyectados"], "nuevos_sae_pendientes": ct["nuevos_pendientes"], "capacidad_total": ct["capacidad"],
            "matriculados_proyeccion": ct["matriculados"], "matriculados_con_capacidad": sum(f["mat_en_capacidad"] for f in cuadro["_filas"]),
            "pct_avance_proyectado": ct["pct_avance"], "pct_ocupacion": ct["pct_ocupacion"],
            "pct_avance_firmas": avance, "ultimo_movimiento": pas._iso(r["ultimo_movimiento"]),
            "requiere_proceso": requiere, "alumnos": r["alumnos"],
            "tipos_pesos": {} if requiere else _pesos_tipos(cur, id_est, anio),
            "accion_sugerida": rpp.accion_sugerida(anio, estado, requiere, confirmada, sin_capacidad, r["alumnos"], firmadas, pendientes, r["por_confirmar"]),
            "semaforo": rpp.semaforo(estado, requiere, r["alumnos"], avance, r["ultimo_movimiento"], hoy, total_proceso)}
def totales_monitoreo(filas: list) -> dict:
    """Totales de las filas (para la cabecera y el Excel)."""
    claves = ("matriculados", "por_confirmar", "pendientes_firma", "firmadas_clave_unica", "firmadas_papel", "firmadas",
              "matriculas_nuevas", "no_renueva", "egresados", "cursos_estructura", "cursos_sin_capacidad")
    t = {k: sum(f[k] for f in filas) for k in claves}
    total = t["por_confirmar"] + t["pendientes_firma"] + t["firmadas"]
    t["pct_avance_firmas"] = rpp.avance_pct(t["firmadas"], total)
    t["colegios"] = len(filas)
    t["proyectados"] = sum(f.get("proyectados") or 0 for f in filas)
    t["nuevos_sae_pendientes"] = sum(f.get("nuevos_sae_pendientes") or 0 for f in filas)
    t["capacidad_total"] = sum(f.get("capacidad_total") or 0 for f in filas)
    t["pct_avance_proyectado"] = rcp.pct(sum(f.get("matriculados_proyeccion") or 0 for f in filas), t["proyectados"])
    # Ocupacion solo con los colegios que tienen capacidad registrada (si no, un colegio sin estructura inflaria el porcentaje).
    t["pct_ocupacion"] = rcp.pct(sum(f.get("matriculados_con_capacidad") or 0 for f in filas), t["capacidad_total"])
    t["por_semaforo"] = {k: sum(1 for f in filas if f["semaforo"] == k) for k in (rpp.SEM_ROJO, rpp.SEM_AMARILLO, rpp.SEM_VERDE)}
    return t
_CACHE_MONITOREO: dict = {}
_TTL_MONITOREO_S = 90
_HILOS_MONITOREO = 6
def _filas_de_colegios(colegios: list, anio: int, resumen: dict) -> list:
    """Calcula las filas de un grupo de colegios con una conexion propia (cada hilo abre la suya)."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        return [fila_monitoreo(cur, c[0], c[1], c[2], anio, resumen.get(c[0])) for c in colegios]
    finally:
        cur.close()
        conn.close()
def monitoreo_slep(anio: int, id_establecimiento=None, usar_cache: bool = True) -> dict:
    """Una fila por establecimiento (los 66, tengan o no fila en proceso_anual). Solo conteos, sin datos personales.
    Cada colegio exige varias consultas: se reparten en hilos con conexion propia y el resultado se guarda 90 s
    (ver la tabla y exportarla enseguida no repite el calculo)."""
    clave = (int(anio), id_establecimiento)
    guardado = _CACHE_MONITOREO.get(clave)
    if usar_cache and guardado and (time.monotonic() - guardado[0]) < _TTL_MONITOREO_S:
        return guardado[1]
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT e.id_establecimiento, e.rbd, e.nombre FROM matriculas.establecimiento e "
            "WHERE (%s::int IS NULL OR e.id_establecimiento = %s) ORDER BY e.nombre", (id_establecimiento, id_establecimiento))
        colegios = cur.fetchall()
        resumen = _resumen_proceso_por_colegio(cur, anio, id_establecimiento)
    finally:
        cur.close()
        conn.close()
    n = max(1, min(_HILOS_MONITOREO, len(colegios)))
    grupos = [colegios[i::n] for i in range(n)]
    with ThreadPoolExecutor(max_workers=n) as pool:
        partes = list(pool.map(lambda g: _filas_de_colegios(g, anio, resumen), grupos))
    por_id = {f["id_establecimiento"]: f for parte in partes for f in parte}
    filas = [por_id[c[0]] for c in colegios]
    por_estado = {e: 0 for e in rpa.ESTADOS}
    for f in filas:
        por_estado[f["estado"]] += 1
    datos = {"anio": anio, "colegios": filas, "por_estado": por_estado, "totales": totales_monitoreo(filas),
             "sin_lista_sae": sum(1 for f in filas if f["sae"] == "pendiente"),
             "con_deficit": sum(1 for f in filas if f["estado_proyeccion"] in (rpy.DEFICIT, rpy.SIN_OFERTA))}
    _CACHE_MONITOREO[clave] = (time.monotonic(), datos)
    return datos
_ETIQUETA_ESTADO = {rpa.NO_INICIADO: "No iniciado", rpa.EN_CONFIGURACION: "En configuración", rpa.ACTIVO: "Activo", rpa.CERRADO: "Cerrado"}
_ETIQUETA_SAE = {"cargada": "Lista cargada", "no_aplica": "No aplica", "pendiente": "Pendiente"}
_ETIQUETA_SEM = {rpp.SEM_ROJO: "Rojo", rpp.SEM_AMARILLO: "Amarillo", rpp.SEM_VERDE: "Verde"}
_COLOR_SEM = {rpp.SEM_ROJO: "F8D7DA", rpp.SEM_AMARILLO: "FFF3CD", rpp.SEM_VERDE: "D1E7DD"}
COLUMNAS_EXCEL = ["RBD", "Colegio", "Semáforo", "Proceso", "Estructura confirmada", "Fecha de activación", "Lista SAE",
                  "Cursos en estructura", "Cursos sin capacidad", "Proyectados", "Nuevos SAE sin matricular",
                  "% avance sobre proyectados", "% ocupación sobre capacidad", "Matriculados", "Por confirmar", "Pendientes de firma",
                  "Firmadas Clave Única", "Firmadas papel", "Matrículas nuevas", "No renueva", "Egresados (año anterior)",
                  "% avance de firmas", "Último movimiento", "Acción sugerida"]
def _o(v):
    """Un dato que no se pudo calcular se escribe «Sin datos» (nunca 0)."""
    return "Sin datos" if v is None else v
def _valores_fila(f: dict) -> list:
    return [f["rbd"], f["nombre"], _ETIQUETA_SEM[f["semaforo"]], _ETIQUETA_ESTADO[f["estado"]], "Sí" if f["estructura_confirmada"] else "No",
            (f["fecha_activacion"] or "")[:10], _ETIQUETA_SAE[f["sae"]], f["cursos_estructura"], f["cursos_sin_capacidad"],
            f["proyectados"], _o(f["nuevos_sae_pendientes"]), _o(f["pct_avance_proyectado"]), _o(f["pct_ocupacion"]),
            f.get("matriculados_proyeccion", f["matriculados"]), f["por_confirmar"], f["pendientes_firma"], f["firmadas_clave_unica"], f["firmadas_papel"],
            f["matriculas_nuevas"], f["no_renueva"], f["egresados"], f["pct_avance_firmas"], f["ultimo_movimiento"] or "", f["accion_sugerida"]]
def generar_excel_monitoreo(datos: dict, meta: dict):
    """Excel sin datos personales con las mismas columnas de la tabla. Devuelve (buffer, cantidad de filas)."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    columnas = COLUMNAS_EXCEL
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Proceso anual"
    ws.append([f"Monitoreo del proceso de matrícula {datos['anio']}"])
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
        ws.column_dimensions[get_column_letter(col)].width = 20 if col not in (2, len(columnas)) else 38
    ws.freeze_panes = ws.cell(row=fila_enc + 1, column=1)
    t = datos.get("totales") or totales_monitoreo(datos["colegios"])
    # Tres niveles con la misma definicion del Panel (matriculados = matriculados_proyeccion): Total SLEP = SAE + No requiere.
    import reglas_vista_ejecutiva as _rve
    grupos = _rve.totales_por_grupo(datos["colegios"])
    gt = grupos["total_slep"]
    ws.append(["", f"Total SLEP ({gt['colegios_total']} establecimientos)", "", "", "", "", "", t["cursos_estructura"], t["cursos_sin_capacidad"],
               gt["proyectados"], gt["nuevos_sae_sin_matricular"], _o(gt["pct_avance"]), _o(t["pct_ocupacion"]),
               gt["matriculados"], gt["por_confirmar"], gt["pendientes_firma"], gt["firmadas_cu"], gt["firmadas_papel"],
               t["matriculas_nuevas"], t["no_renueva"], t["egresados"], t["pct_avance_firmas"], "", ""])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    filas_grupo = [("Colegios con proceso SAE", grupos["sae"])] + [(f"{g['titulo']} (sin proceso SAE, todos los niveles)", g) for g in grupos["subgrupos"]]
    for rotulo, g in filas_grupo:
        ws.append(["", f"{rotulo} ({g['colegios_total']})", "", "", "", "", "", "", "", g["proyectados"], g["nuevos_sae_sin_matricular"],
                   _o(g["pct_avance"]), "", g["matriculados"], g["por_confirmar"], g["pendientes_firma"], g["firmadas_cu"],
                   g["firmadas_papel"], "", "", "", "", "", ""])
        for c in ws[ws.max_row]:
            c.font = Font(italic=True)
    for f in datos["colegios"]:
        ws.append(_valores_fila(f))
        ws.cell(row=ws.max_row, column=3).fill = PatternFill("solid", fgColor=_COLOR_SEM[f["semaforo"]])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer, len(datos["colegios"])
# ------------------------------------------------------------------ barrido manual de avisos
def barrer_avisos(cur, anio: int) -> dict:
    """Siembra inicial de avisos (produccion/23): usa la misma funcion que el estado (pas.sincronizar_avisos) por cada colegio con
    proceso en configuracion o activo: avisos de pasos y alertas criticas al Director/a sin duplicados, y resuelve los que ya no
    corresponden. A UATP los colegios con deficit (aviso de evento, deduplicado 24 h). Usa el cursor del llamador."""
    if not pas._tablas_proceso(cur):
        return {"colegios": 0, "avisos": 0, "no_disponible": True}
    con_columna = aviso_service.tiene_columna_resuelto(cur)
    cur.execute("SELECT p.id_establecimiento, e.nombre, p.estado FROM matriculas.proceso_anual p "
                "JOIN matriculas.establecimiento e ON e.id_establecimiento = p.id_establecimiento "
                "WHERE p.anio = %s AND p.estado IN ('en_configuracion', 'activo') ORDER BY e.nombre", (anio,))
    colegios = cur.fetchall()
    avisos = 0
    for id_est, nombre, estado in colegios:
        calc = pas.calcular_estado(cur, id_est, anio)
        avisos += pas._sincronizar_seguro(cur, id_est, anio, calc)
        p = proyeccion_cur(cur, id_est, anio, calc)
        if any(g["estado"] in (rpy.DEFICIT, rpy.SIN_OFERTA) for g in p["grados"]):
            avisos += pas.avisar_uatp(cur, id_est, anio, pas.TIPO_AVISO_DEFICIT, f"{nombre}: deficit de cupos {anio}",
                                      "El colegio tiene grados con mas alumnos esperados que cupos ofrecidos.")
    return {"colegios": len(colegios), "avisos": avisos, "no_disponible": False, "sin_columna_resuelto": not con_columna}
