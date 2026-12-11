# services/proyeccion_service.py
"""Proyeccion de demanda contra cupos, alertas y monitoreo SLEP del proceso anual (steering 28).
demanda = continuidad (matriculas vigentes del anio destino por grado, sin 'No renueva', 'Egresado' ni anuladas)
        + nuevos SAE del grado que aun no tienen matricula del anio (sin doble conteo).
oferta  = suma de cupos ofrecidos de la estructura del anio. Solo conteos: nada de RUN ni nombres."""
import io
from fastapi import HTTPException
import reglas_oferta
import reglas_promocion as rp
import reglas_proceso_anual as rpa
import reglas_proyeccion as rpy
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
        "AND regexp_replace(upper(e.run_ipe), '[^0-9K]', '', 'g') = regexp_replace(upper(r.run), '[^0-9K]', '', 'g')) "
        "GROUP BY r.cod_tipo_ensenanza, r.cod_grado", (anio, id_est))
    return {(f[0], f[1]): f[2] for f in cur.fetchall()}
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
    claves = {c for c in set(por_grado) | set(nuevos) | {(o["cod_tipo_ensenanza"], o["cod_grado"]) for o in estructura}
              if not rp.es_especial(c[0])}
    grados = []
    for tipo, grado in sorted(claves):
        cursos = [o for o in estructura if (o["cod_tipo_ensenanza"], o["cod_grado"]) == (tipo, grado)]
        c = por_grado.get((tipo, grado), {})
        p = rpy.proyectar_grado(c.get("continuidad", 0), nuevos.get((tipo, grado), 0), [reglas_oferta.limite_cupos(o["capacidad_autorizada"], o["cupos_ofrecidos"]) or 0 for o in cursos])
        p.update({
            "cod_tipo_ensenanza": tipo, "cod_grado": grado, "etiqueta": _etiqueta_grado(tipo, grado),
            "avance": rpy.avance(c.get("matriculados", 0), c.get("confirmados", 0), c.get("firmados", 0), p["demanda"]),
            "cursos": [{"letra": o["letra"], "etiqueta": o["curso_etiqueta"], "capacidad": o["capacidad_autorizada"],
                        "cupos": reglas_oferta.limite_cupos(o["capacidad_autorizada"], o["cupos_ofrecidos"]), "matriculados": por_curso.get((tipo, grado, o["letra"]), (0, 0))[0],
                        "en_proceso": por_curso.get((tipo, grado, o["letra"]), (0, 0))[1]} for o in cursos],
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
            "grados": grados, "totales": {"demanda": total["demanda"], "oferta": total["oferta"], "diferencia": total["diferencia"],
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
# ------------------------------------------------------------------ monitoreo SLEP
def _peor_estado(grados: list):
    estados = [g["estado"] for g in grados]
    return min(estados, key=lambda e: _ORDEN_ESTADO[e]) if estados else None
def fila_monitoreo(cur, id_est: int, rbd, nombre, anio: int) -> dict:
    calc = pas.calcular_estado(cur, id_est, anio)
    p = proyeccion_cur(cur, id_est, anio, calc)
    sae = "cargada" if calc["lista_sae"] else ("no_aplica" if (calc["no_aplica"] or not calc["sae_aplicable"]) else "pendiente")
    av = p["totales"]["avance"]
    return {"id_establecimiento": id_est, "rbd": rbd, "nombre": nombre, "estado": p["estado"], "sae": sae,
            "sae_aplicable": calc["sae_aplicable"], "demanda": p["totales"]["demanda"], "oferta": p["totales"]["oferta"],
            "diferencia": p["totales"]["diferencia"], "estado_proyeccion": _peor_estado(p["grados"]),
            "pct_matriculados": av["pct_matriculados"], "pct_confirmados": av["pct_confirmados"], "pct_firmados": av["pct_firmados"],
            "alertas": p["alertas_por_nivel"], "pasos_pendientes": len(rpa.faltantes(calc["checklist"]))}
def monitoreo_slep(anio: int, id_establecimiento=None) -> dict:
    """Una fila por colegio con matriculas del anio o del anterior. Solo conteos, sin datos personales."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT e.id_establecimiento, e.rbd, e.nombre FROM matriculas.establecimiento e WHERE e.id_establecimiento IN "
            "(SELECT m.id_establecimiento FROM matriculas.matricula m WHERE m.anio_escolar IN (%s, %s)) "
            "AND (%s::int IS NULL OR e.id_establecimiento = %s) ORDER BY e.nombre", (anio - 1, anio, id_establecimiento, id_establecimiento))
        colegios = cur.fetchall()
        filas = [fila_monitoreo(cur, c[0], c[1], c[2], anio) for c in colegios]
    finally:
        cur.close()
        conn.close()
    por_estado = {e: 0 for e in rpa.ESTADOS}
    for f in filas:
        por_estado[f["estado"]] += 1
    return {"anio": anio, "colegios": filas, "por_estado": por_estado,
            "sin_lista_sae": sum(1 for f in filas if f["sae"] == "pendiente"),
            "con_deficit": sum(1 for f in filas if f["estado_proyeccion"] in (rpy.DEFICIT, rpy.SIN_OFERTA))}
_ETIQUETA_ESTADO = {rpa.NO_INICIADO: "No iniciado", rpa.EN_CONFIGURACION: "En configuración", rpa.ACTIVO: "Activo", rpa.CERRADO: "Cerrado"}
_ETIQUETA_SAE = {"cargada": "Lista cargada", "no_aplica": "No aplica", "pendiente": "Pendiente"}
_ETIQUETA_PROY = {rpy.DEFICIT: "Déficit de cupos", rpy.HOLGURA_EXCESIVA: "Holgura excesiva", rpy.EQUILIBRADO: "Equilibrado",
                  rpy.SIN_OFERTA: "Demanda sin cursos", rpy.SIN_DEMANDA: "Cupos sin demanda", None: "Sin datos"}
def generar_excel_monitoreo(datos: dict, meta: dict):
    """Excel sin datos personales. Devuelve (buffer, cantidad de filas)."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    columnas = ["RBD", "Colegio", "Proceso", "SAE", "Demanda proyectada", "Cupos ofrecidos", "Diferencia", "Proyección",
                "% matriculado", "% confirmado", "% firmado", "Alertas críticas", "Advertencias", "Pasos pendientes"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Proceso anual"
    ws.append([f"Monitoreo del proceso anual {datos['anio']}"])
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
        ws.column_dimensions[get_column_letter(col)].width = 18
    ws.freeze_panes = ws.cell(row=fila_enc + 1, column=1)
    for f in datos["colegios"]:
        ws.append([f["rbd"], f["nombre"], _ETIQUETA_ESTADO[f["estado"]], _ETIQUETA_SAE[f["sae"]], f["demanda"], f["oferta"],
                   f["diferencia"], _ETIQUETA_PROY.get(f["estado_proyeccion"], ""), f["pct_matriculados"], f["pct_confirmados"],
                   f["pct_firmados"], f["alertas"]["critica"], f["alertas"]["advertencia"], f["pasos_pendientes"]])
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
