# services/proceso_anual_service.py
"""Activacion del proceso anual de matricula por colegio (steering 28).
El Director/a confirma la estructura de cursos y cupos, resuelve el paso SAE y activa el proceso. Con la bandera
PROCESO_ANUAL_EXIGE_ACTIVACION encendida, un colegio no activo no puede matricular (409 que dice que falta).
Tablas: proceso_anual y proceso_anual_evento (apply_proceso_anual_migration.py); la estructura vive en oferta_educativa
y curso (sin ALTER). Sin la migracion: las lecturas degradan a 'no_iniciado' (no_disponible=true) y las escrituras
responden 503 nombrando el script. La confirmacion es un acto explicito auditado (quien y cuando), sin OTP (plan,
decision 1); _verificar_acto_confirmacion es el punto de extension para sumarlo despues."""
import json
import logging
from typing import Optional
from fastapi import HTTPException
import config
import reglas_oferta
import reglas_promocion as rp
import reglas_proceso_anual as rpa
import roles
from alcance_cursos import clave_curso
from catalogo_ensenanza import nombre_tipo_ensenanza
from database import get_db_connection
from filtros_curso import sql_clave
from services import alineacion_curso_service, aviso_service, calendario_service, oferta_service, sae_service
from services.modulo_academico import exigir_tablas, existe_tabla
from services.utils import normalizar_texto_curso
logger = logging.getLogger(__name__)
T_PROCESO = "proceso_anual"
T_EVENTO = "proceso_anual_evento"
T_OFERTA = "oferta_educativa"
T_CURSO = "curso"
MIGRACION = "apply_proceso_anual_migration.py"
# Matricula vigente (no anulada, no retirada, no egresada ni 'No renueva'): cuenta como continuidad de un grado.
SQL_ES_VIGENTE = ("(m.estado IN ('Activa', 'Pendiente Retiro', 'Pendiente Firma') AND m.fecha_retiro IS NULL "
                  "AND lower(COALESCE(m.estado_renovacion, '')) NOT IN ('no renueva', 'egresado'))")
TIPO_AVISO_PASO = "proceso_anual_paso_"  # prefijo: el tipo del aviso es proceso_anual_paso_<paso>
TIPO_AVISO_CRITICA = "proceso_anual_alerta_critica"
TIPO_AVISO_ACTIVADO = "proceso_anual_activado"
TIPO_AVISO_DEFICIT = "proceso_anual_deficit"
TIPO_AVISO_ESTRUCTURA = "proceso_anual_estructura_modificada"
# ------------------------------------------------------------------ utilidades
def _es_ti(usuario: dict) -> bool:
    return roles.canonico((usuario or {}).get("rol")) == roles.ADMIN_SLEP
def _iso(v):
    return v.isoformat() if hasattr(v, "isoformat") else v
def _tablas_proceso(cur) -> bool:
    return existe_tabla(cur, T_PROCESO) and existe_tabla(cur, T_EVENTO)
def _exigir_proceso(cur) -> None:
    exigir_tablas(cur, T_PROCESO, T_EVENTO)
def _exigir_puede_confirmar(usuario: dict) -> None:
    if not roles.puede_confirmar_proceso_anual((usuario or {}).get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a del colegio o TI pueden confirmar y activar el proceso anual.")
def _exigir_sin_alcance(usuario: dict) -> None:
    if (usuario or {}).get("alcance_cursos") is not None:
        raise HTTPException(status_code=403, detail="Su perfil esta limitado a sus cursos y no puede acceder a esta informacion.")
def _verificar_acto_confirmacion(usuario: dict, anio: int, id_establecimiento: int, accion: str) -> None:
    """Punto de extension (plan, decision 1): hoy no hace nada. Aqui se sumaria la firma OTP del Director/a."""
    return None
_COLS_FILA = ("estado", "estructura_confirmada_en", "estructura_confirmada_por", "sae_estado", "sae_motivo_no_aplica",
              "activado_en", "activado_por", "cerrado_en", "cerrado_por")
def _leer_fila(cur, id_est: int, anio: int, bloquear: bool = False) -> Optional[dict]:
    cur.execute("SELECT " + ", ".join(_COLS_FILA) + " FROM matriculas.proceso_anual WHERE id_establecimiento = %s AND anio = %s"
                + (" FOR UPDATE" if bloquear else ""), (id_est, anio))
    f = cur.fetchone()
    return dict(zip(_COLS_FILA, f)) if f else None
def _asegurar_fila(cur, id_est: int, anio: int) -> dict:
    cur.execute("INSERT INTO matriculas.proceso_anual (id_establecimiento, anio) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (id_est, anio))
    return _leer_fila(cur, id_est, anio, bloquear=True) or {"estado": rpa.NO_INICIADO}
def _evento(cur, id_est: int, anio: int, tipo: str, id_usuario, detalle: Optional[dict] = None) -> None:
    cur.execute("INSERT INTO matriculas.proceso_anual_evento (id_establecimiento, anio, tipo, id_usuario, detalle) "
                "VALUES (%s, %s, %s, %s, %s::jsonb)",
                (id_est, anio, tipo, id_usuario, json.dumps(detalle or {}, ensure_ascii=False, default=str)))
def _bloqueo(cur, id_est: int, anio: int) -> None:
    cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (7302, int(id_est) * 10000 + int(anio) % 10000))
def _estructura(cur, id_est: int, anio: int) -> list:
    if not existe_tabla(cur, T_OFERTA):
        return []
    cur.execute(oferta_service._SQL_OFERTAS, (anio, id_est, id_est))
    filas = [oferta_service._dict_oferta(f) for f in cur.fetchall()]
    return sorted(filas, key=lambda f: (f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]))
def _tipos_impartidos(cur, id_est: int, anio: int) -> set:
    cur.execute("SELECT DISTINCT cod_tipo_ensenanza FROM matriculas.matricula WHERE anio_escolar = %s AND id_establecimiento = %s",
                (anio - 1, id_est))
    tipos = {r[0] for r in cur.fetchall() if r[0] is not None}
    if existe_tabla(cur, T_OFERTA):
        cur.execute("SELECT DISTINCT cod_tipo_ensenanza FROM matriculas.oferta_educativa WHERE anio = %s AND id_establecimiento = %s",
                    (anio, id_est))
        tipos |= {r[0] for r in cur.fetchall() if r[0] is not None}
    return tipos
def _regimen(cur, id_est: int, anio: int) -> dict:
    if not existe_tabla(cur, "colegio_regimen"):
        return {"configurado": False}
    return calendario_service.leer_regimen(cur, id_est, anio)
def calcular_estado(cur, id_est: int, anio: int) -> dict:
    """Estado, checklist y faltantes de un colegio (lecturas; tolera migracion no aplicada)."""
    disponible = _tablas_proceso(cur)
    fila = _leer_fila(cur, id_est, anio) if disponible else None
    estructura = _estructura(cur, id_est, anio)
    lista = sae_service.obtener_lista_vigente(cur, anio, id_est) is not None
    no_aplica = bool(fila and fila.get("sae_estado") == rpa.SAE_NO_APLICA and (fila.get("sae_motivo_no_aplica") or "").strip())
    sae_aplicable = rpa.sae_aplicable_por_tipos(_tipos_impartidos(cur, id_est, anio))
    checklist = rpa.calcular_checklist(fila, estructura, lista, no_aplica, _regimen(cur, id_est, anio), None, sae_aplicable)
    return {"fila": fila, "estructura": estructura, "lista_sae": lista, "no_aplica": no_aplica, "sae_aplicable": sae_aplicable,
            "checklist": checklist, "disponible": disponible}
def _dict_estado(usuario: dict, anio: int, id_est: int, calc: dict) -> dict:
    fila = calc["fila"] or {}
    faltan = rpa.faltantes(calc["checklist"])
    return {
        "anio": anio, "id_establecimiento": id_est, "estado": fila.get("estado") or rpa.NO_INICIADO,
        "no_disponible": not calc["disponible"], "exige_activacion": bool(config.PROCESO_ANUAL_EXIGE_ACTIVACION),
        "anio_desde": config.PROCESO_ANUAL_ANIO_DESDE, "checklist": calc["checklist"], "faltantes": faltan,
        "puede_activar": not faltan and (fila.get("estado") == rpa.EN_CONFIGURACION),
        "motivos_no_activar": rpa.motivos_no_activar(calc["checklist"], fila.get("estado") or rpa.NO_INICIADO),
        "paso_siguiente": rpa.paso_siguiente(calc["checklist"], fila.get("estado") or rpa.NO_INICIADO),
        "puede_confirmar": roles.puede_confirmar_proceso_anual((usuario or {}).get("rol")),
        "estructura_confirmada_en": _iso(fila.get("estructura_confirmada_en")),
        "sae_estado": rpa.SAE_CARGADA if calc["lista_sae"] else (fila.get("sae_estado") or rpa.SAE_PENDIENTE),
        "sae_motivo_no_aplica": fila.get("sae_motivo_no_aplica"), "sae_aplicable": calc["sae_aplicable"],
        "activado_en": _iso(fila.get("activado_en")), "cerrado_en": _iso(fila.get("cerrado_en")),
        "cursos": len(calc["estructura"]),
        # Cursos de la estructura (solo tipo, grado, letra y etiqueta): el selector del wizard los usa para filtrar.
        "estructura_cursos": [{"cod_tipo_ensenanza": f["cod_tipo_ensenanza"], "cod_grado": f["cod_grado"], "letra": f["letra"],
                               "curso_etiqueta": f["curso_etiqueta"]} for f in calc["estructura"]],
    }
# ------------------------------------------------------------------ avisos
def _aviso_dedupe(cur, id_usuario, tipo: str, titulo: str, mensaje: str, enlace: str) -> bool:
    """Un aviso por usuario, tipo y colegio cada 24 h. Sin la tabla aviso_usuario no hace nada."""
    if not id_usuario or not existe_tabla(cur, aviso_service.TABLA):
        return False
    cur.execute("SELECT 1 FROM aviso_usuario WHERE id_usuario = %s AND tipo = %s AND enlace = %s "
                "AND creado_en > now() - interval '24 hours' LIMIT 1", (int(id_usuario), tipo, enlace))
    if cur.fetchone():
        return False
    aviso_service.crear_aviso(cur, id_usuario, tipo, titulo, mensaje, None, enlace)
    return True
def _sufijo_enlace(id_est: int, anio: int) -> str:
    return f"&anio={anio}&establecimiento_id={id_est}"
def enlace_paso(paso: str, id_est: int, anio: int, alerta: Optional[str] = None) -> str:
    """Enlace profundo al asistente: /proceso-anual?paso=<paso>[&alerta=<codigo>]&anio=<anio>&establecimiento_id=<id>."""
    return f"/proceso-anual?paso={paso}" + (f"&alerta={alerta}" if alerta else "") + _sufijo_enlace(id_est, anio)
def _enlace(id_est: int, anio: int) -> str:
    """Enlace de los avisos de evento (activado, deficit, estructura modificada): llevan al paso de revision."""
    return enlace_paso("revision", id_est, anio)
def _destinatarios_uatp(cur) -> list:
    cur.execute("SELECT id_usuario FROM matriculas.usuario WHERE activo = true AND lower(rol) = 'uatp'")
    return [r[0] for r in cur.fetchall()]
def avisar_director(cur, id_est: int, anio: int, tipo: str, titulo: str, mensaje: str) -> int:
    n = 0
    for d in aviso_service.destinatarios_colegio(cur, id_est, [roles.COLEGIO]):
        n += 1 if _aviso_dedupe(cur, d["id_usuario"], tipo, titulo, mensaje, _enlace(id_est, anio)) else 0
    return n
def avisar_uatp(cur, id_est: int, anio: int, tipo: str, titulo: str, mensaje: str) -> int:
    n = 0
    for u in _destinatarios_uatp(cur):
        n += 1 if _aviso_dedupe(cur, u, tipo, titulo, mensaje, _enlace(id_est, anio)) else 0
    return n
_TITULO_PASO = {"cursos": "falta confirmar los cursos y cupos", "sae": "falta resolver la lista SAE",
                "regimen": "falta registrar el regimen del calendario"}
_TITULO_ALERTA = "alerta critica"
def sincronizar_avisos(cur, id_est: int, anio: int, calc: Optional[dict] = None) -> int:
    """Deja en la campana del Director/a un aviso por cada paso obligatorio pendiente y por cada alerta critica (una por codigo),
    sin duplicar (indice unico parcial), y resuelve solos los que ya no corresponden. Solo con el proceso en configuracion; al
    activarse o cerrarse resuelve todos. Sin la migracion apply_aviso_resuelto_migration.py no hace nada. Devuelve los avisos nuevos."""
    if not _tablas_proceso(cur) or not aviso_service.tiene_columna_resuelto(cur):
        return 0
    calc = calc or calcular_estado(cur, id_est, anio)
    estado = (calc["fila"] or {}).get("estado") or rpa.NO_INICIADO
    if estado == rpa.NO_INICIADO:
        return 0
    vigentes, nuevos = [], 0
    if estado == rpa.EN_CONFIGURACION:
        directores = aviso_service.destinatarios_colegio(cur, id_est, [roles.COLEGIO])
        for item in calc["checklist"]:
            if not item["obligatorio"] or item["ok"] or item.get("paso") not in _TITULO_PASO:
                continue
            enlace = enlace_paso(item["paso"], id_est, anio)
            vigentes.append(enlace)
            for d in directores:
                nuevos += aviso_service.abrir_aviso_unico(
                    cur, d["id_usuario"], TIPO_AVISO_PASO + item["paso"], f"Proceso {anio}: {_TITULO_PASO[item['paso']]}",
                    item["detalle"], enlace)
        from services import proyeccion_service  # import diferido (evita ciclo)
        porcodigo = {}
        for a in proyeccion_service.alertas_cur(cur, id_est, anio, calc=calc):
            if a["nivel"] == "critica" and a["codigo"] != "sin_lista_sae":  # la lista SAE ya tiene su propio paso
                porcodigo.setdefault(a["codigo"], a)
        for codigo, a in porcodigo.items():
            enlace = enlace_paso("revision", id_est, anio, alerta=codigo)
            vigentes.append(enlace)
            for d in directores:
                nuevos += aviso_service.abrir_aviso_unico(
                    cur, d["id_usuario"], TIPO_AVISO_CRITICA, f"Proceso {anio}: {_TITULO_ALERTA}", a["texto"], enlace)
    aviso_service.resolver_avisos(cur, _sufijo_enlace(id_est, anio), vigentes)
    return nuevos
def _sincronizar_seguro(cur, id_est: int, anio: int, calc: Optional[dict] = None) -> int:
    """sincronizar_avisos dentro de un SAVEPOINT: un fallo de avisos solo se registra y nunca rompe la accion ni la lectura."""
    try:
        cur.execute("SAVEPOINT sync_avisos")
        n = sincronizar_avisos(cur, id_est, anio, calc)
        cur.execute("RELEASE SAVEPOINT sync_avisos")
        return n
    except Exception:
        logger.warning("No se pudieron sincronizar los avisos del proceso anual (colegio %s, anio %s).", id_est, anio, exc_info=True)
        try:
            cur.execute("ROLLBACK TO SAVEPOINT sync_avisos")
        except Exception:
            pass
        return 0
def resolver_avisos_colegio(cur, id_est: int, anio: int) -> int:
    """Al activar o cerrar: resuelve todos los avisos de pasos y alertas del colegio."""
    try:
        cur.execute("SAVEPOINT resolver_avisos")
        n = aviso_service.resolver_avisos(cur, _sufijo_enlace(id_est, anio), [])
        cur.execute("RELEASE SAVEPOINT resolver_avisos")
        return n
    except Exception:
        logger.warning("No se pudieron resolver los avisos del proceso anual.", exc_info=True)
        try:
            cur.execute("ROLLBACK TO SAVEPOINT resolver_avisos")
        except Exception:
            pass
        return 0
def _nombre_colegio(cur, id_est: int) -> str:
    cur.execute("SELECT nombre FROM matriculas.establecimiento WHERE id_establecimiento = %s", (id_est,))
    f = cur.fetchone()
    return f[0] if f else f"Establecimiento {id_est}"
# ------------------------------------------------------------------ lecturas
def leer_estado(usuario: dict, anio: int, id_est: int) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        calc = calcular_estado(cur, id_est, anio)
        resultado = _dict_estado(usuario, anio, id_est, calc)
        if roles.puede_confirmar_proceso_anual((usuario or {}).get("rol")):
            # Leer el estado nunca falla por los avisos: cubre el regimen (Calendario) y la lista SAE cargados desde otra pantalla.
            try:
                _sincronizar_seguro(cur, id_est, anio, calc)
                conn.commit()
            except Exception:
                logger.warning("Avisos del proceso anual: no se pudo confirmar la sincronizacion.", exc_info=True)
                try:
                    conn.rollback()
                except Exception:
                    pass
        return resultado
    finally:
        cur.close()
        conn.close()
def _conteo_vigentes_por_curso(cur, id_est: int, anio: int) -> dict:
    """{(tipo, grado, letra): (vigentes, ya_firmadas_o_confirmadas)} del anio: lo que hay que reasignar al quitar un curso."""
    cur.execute(
        f"SELECT m.cod_tipo_ensenanza, m.cod_grado, upper(COALESCE(m.letra_curso, '')), COUNT(*), "
        f"COUNT(*) FILTER (WHERE NOT (m.estado = 'Pendiente Firma' OR lower(COALESCE(m.estado_renovacion, '')) "
        f"IN ('por renovar', 'pendiente firma'))) FROM matriculas.matricula m WHERE m.id_establecimiento = %s "
        f"AND m.anio_escolar = %s AND {SQL_ES_VIGENTE} AND m.cod_tipo_ensenanza IS NOT NULL AND m.cod_grado IS NOT NULL "
        f"GROUP BY 1, 2, 3", (id_est, anio))
    return {(r[0], r[1], r[2]): (int(r[3] or 0), int(r[4] or 0)) for r in cur.fetchall()}
def _ocupacion_por_curso_letra(cur, id_est: int, anio: int) -> dict:
    """{(tipo, grado, letra): (matriculados, por confirmar)} del anio, con las mismas definiciones de la oferta (steering 23)."""
    cur.execute(
        f"SELECT m.cod_tipo_ensenanza, m.cod_grado, upper(COALESCE(m.letra_curso, '')), "
        f"COUNT(*) FILTER (WHERE {reglas_oferta.SQL_ES_MATRICULADO}), COUNT(*) FILTER (WHERE {reglas_oferta.SQL_ES_EN_PROCESO}) "
        f"FROM matriculas.matricula m WHERE m.id_establecimiento = %s AND m.anio_escolar = %s "
        f"AND m.cod_tipo_ensenanza IS NOT NULL AND m.cod_grado IS NOT NULL GROUP BY 1, 2, 3", (id_est, anio))
    return {(r[0], r[1], r[2]): (int(r[3] or 0), int(r[4] or 0)) for r in cur.fetchall()}
def propuesta_estructura(usuario: dict, anio: int, id_est: int) -> dict:
    """Estructura propuesta del anio desde los cursos activos del anio anterior (reglas_promocion), mezclada con lo ya
    guardado en oferta_educativa. Los cursos del anio anterior que no siguen salen en 'no_siguen' con su motivo."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        tipos = _tipos_impartidos(cur, id_est, anio)
        cur.execute(
            "SELECT m.cod_tipo_ensenanza, m.cod_grado, COALESCE(m.letra_curso, ''), COUNT(*) FROM matriculas.matricula m "
            "WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND m.estado = 'Activa' "
            "GROUP BY m.cod_tipo_ensenanza, m.cod_grado, COALESCE(m.letra_curso, '')", (id_est, anio - 1))
        origen = cur.fetchall()
        guardada = _estructura(cur, id_est, anio)
        fila = _leer_fila(cur, id_est, anio) if _tablas_proceso(cur) else None
        hay_guardado_previo = False
        if fila is not None:
            cur.execute("SELECT 1 FROM matriculas.proceso_anual_evento WHERE id_establecimiento = %s AND anio = %s "
                        "AND tipo IN ('estructura_guardada', 'estructura_confirmada', 'estructura_modificada') LIMIT 1", (id_est, anio))
            hay_guardado_previo = cur.fetchone() is not None
        cur.execute("SELECT DISTINCT m.cod_tipo_ensenanza, m.cod_grado FROM matriculas.matricula m "
                    "WHERE m.id_establecimiento = %s AND m.cod_tipo_ensenanza IS NOT NULL AND m.cod_grado IS NOT NULL", (id_est,))
        historicos = [(r[0], r[1]) for r in cur.fetchall()]
        vigentes_anio = _conteo_vigentes_por_curso(cur, id_est, anio)
        ocupacion = _ocupacion_por_curso_letra(cur, id_est, anio)
        from services import oferta_service
        nuevos_sae = oferta_service.nuevos_sae_por_grado_seguro(cur, id_est, anio)
    finally:
        cur.close()
        conn.close()
    grados_disponibles = rpa.grados_disponibles(tipos, historicos, [(g["cod_tipo_ensenanza"], g["cod_grado"]) for g in guardada])
    solo_especial = rpa.solo_especial(tipos)
    propuestas, no_siguen = {}, []
    # Equivalencia de media (steering 28): estructura guardada del anio y matricula de origen por (tipo, grado) de media.
    media_por_grado, letras_media = {}, {}
    for g in guardada:
        if g["cod_tipo_ensenanza"] in rp.TIPOS_MEDIA:
            media_por_grado.setdefault(g["cod_grado"], {}).setdefault(g["cod_tipo_ensenanza"], 0)
            letras_media.setdefault((g["cod_tipo_ensenanza"], g["cod_grado"]), []).append(g["letra"])
    for tipo, grado, _letra, n in origen:
        if tipo in rp.TIPOS_MEDIA and grado is not None:
            media_por_grado.setdefault(grado, {})[tipo] = media_por_grado.get(grado, {}).get(tipo, 0) + n
    for tipo, grado, letra, n in origen:
        letra = str(letra or "").strip().upper()
        d = rp.destino_promocion(tipo, grado, tipos, media_por_grado)
        if d.get("redirigido_tp"):
            letra = rp.letra_destino(letra, letras_media.get((d["cod_tipo_ensenanza"], d["cod_grado"])))
        if rp.es_especial(tipo) and rp.etiqueta_grado_curso(tipo, grado):
            # Educacion especial: sin regla de promocion; los cursos del anio anterior se repiten (alimentan oferta y cupos).
            k = (tipo, grado, letra)
            p = propuestas.setdefault(k, {
                "cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra,
                "curso_etiqueta": rp.construir_curso(rp.etiqueta_grado_curso(tipo, grado), letra), "alumnos_origen": 0})
            p["alumnos_origen"] += n
            continue
        if d["accion"] == rp.ACCION_PROMUEVE:
            k = (d["cod_tipo_ensenanza"], d["cod_grado"], letra)
            p = propuestas.setdefault(k, {
                "cod_tipo_ensenanza": k[0], "cod_grado": k[1], "letra": letra,
                "curso_etiqueta": rp.construir_curso(d["label"], letra), "alumnos_origen": 0})
            p["alumnos_origen"] += n
        else:
            no_siguen.append({"cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra, "alumnos": n, "accion": d["accion"]})
        if (tipo, grado) in rp.GRADOS_DE_INGRESO:
            # Pre-kinder: nadie lo alimenta por promocion; se repite el curso del anio anterior (ingresan por SAE o matricula nueva).
            k = (tipo, grado, letra)
            propuestas.setdefault(k, {
                "cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra,
                "curso_etiqueta": rp.construir_curso(rp.ETIQUETA_PARVULARIA[grado], letra), "alumnos_origen": 0})
    # Una vez que el Director/a guardo o confirmo la estructura (o el proceso esta activo), solo cuenta lo guardado en
    # oferta_educativa: los cursos del anio anterior que no se guardaron fueron descartados y no se vuelven a proponer.
    solo_guardada = rpa.estructura_es_autoritativa(fila, hay_guardado_previo)
    if solo_guardada:
        propuestas = {}
    filas = {}
    for k, p in propuestas.items():
        filas[k] = {**p, "reconocimiento_oficial": None, "rex_reconocimiento_numero": None, "rex_reconocimiento_fecha": None,
                    "capacidad_autorizada": None, "cupos_ofrecidos": None, "observaciones": None, "origen": "promocion"}
    for g in guardada:
        k = (g["cod_tipo_ensenanza"], g["cod_grado"], g["letra"])
        previo = filas.get(k)
        filas[k] = {**g, "alumnos_origen": previo["alumnos_origen"] if previo else 0,
                    "origen": "ambos" if previo else "borrador"}
    for k, f in filas.items():
        total, confirmadas = vigentes_anio.get(k, (0, 0))
        f["vigentes"], f["confirmadas"] = total, confirmadas
        f["matriculados"], f["en_proceso"] = ocupacion.get(k, (0, 0))
    # Columnas de solo lectura (steering 23 y 28): el Director/a solo ingresa la capacidad.
    reglas_oferta.anexar_vacantes(list(filas.values()), nuevos_sae)
    ordenadas = sorted(filas.values(), key=lambda f: (f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]))
    return {"anio": anio, "id_establecimiento": id_est, "estado": (fila or {}).get("estado") or rpa.NO_INICIADO,
            "confirmada": bool((fila or {}).get("estructura_confirmada_en")), "solo_guardada": solo_guardada, "filas": ordenadas,
            "grados_disponibles": grados_disponibles, "solo_especial": solo_especial,
            "no_siguen": sorted(no_siguen, key=lambda f: (f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]))}
# ------------------------------------------------------------------ escrituras
def _contar_curso(cur, id_est: int, anio: int, etiqueta: str) -> dict:
    """Alumnos vigentes y matriculados del curso (por clave normalizada del texto)."""
    cur.execute(
        f"SELECT COUNT(*) FILTER (WHERE {SQL_ES_VIGENTE}), COUNT(*) FILTER (WHERE {reglas_oferta.SQL_ES_MATRICULADO}) "
        f"FROM matriculas.matricula m WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND {sql_clave('m.curso')} = %s",
        (id_est, anio, clave_curso(etiqueta)))
    f = cur.fetchone() or (0, 0)
    return {"vigentes": int(f[0] or 0), "matriculados": int(f[1] or 0)}
def _upsert_estructura(cur, id_est: int, anio: int, v: dict, id_usuario) -> None:
    cur.execute(
        "INSERT INTO matriculas.oferta_educativa (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta, "
        "reconocimiento_oficial, rex_reconocimiento_numero, rex_reconocimiento_fecha, capacidad_autorizada, cupos_ofrecidos, "
        "observaciones, actualizado_por, actualizado_en) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now()) "
        "ON CONFLICT (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra) DO UPDATE SET "
        "curso_etiqueta = EXCLUDED.curso_etiqueta, reconocimiento_oficial = EXCLUDED.reconocimiento_oficial, "
        "rex_reconocimiento_numero = EXCLUDED.rex_reconocimiento_numero, rex_reconocimiento_fecha = EXCLUDED.rex_reconocimiento_fecha, "
        "capacidad_autorizada = EXCLUDED.capacidad_autorizada, cupos_ofrecidos = EXCLUDED.cupos_ofrecidos, "
        "observaciones = EXCLUDED.observaciones, actualizado_por = EXCLUDED.actualizado_por, actualizado_en = now()",
        (id_est, anio, v["cod_tipo_ensenanza"], v["cod_grado"], v["letra"], v["curso_etiqueta"], v["reconocimiento_oficial"],
         v["rex_reconocimiento_numero"], v["rex_reconocimiento_fecha"], v["capacidad_autorizada"], v["cupos_ofrecidos"],
         v["observaciones"], id_usuario))
    canonico = normalizar_texto_curso(v["curso_etiqueta"])
    cur.execute(
        "INSERT INTO matriculas.curso (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, curso_clave, curso_etiqueta, "
        "curso_textos) VALUES (%s, %s, %s, %s, %s, %s, %s, ARRAY[%s]) "
        "ON CONFLICT (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra) DO UPDATE SET "
        "curso_clave = EXCLUDED.curso_clave, curso_etiqueta = EXCLUDED.curso_etiqueta, "
        "curso_textos = (SELECT array_agg(DISTINCT x) FROM unnest(matriculas.curso.curso_textos || EXCLUDED.curso_textos) x)",
        (anio, id_est, v["cod_tipo_ensenanza"], v["cod_grado"], v["letra"], clave_curso(canonico), canonico[:80], canonico))
def _cursos_con_vigentes(cur, id_est: int, anio: int) -> dict:
    """{(tipo, grado, letra): etiqueta} de los cursos con matriculas vigentes del anio (la etiqueta sale del texto de la matricula)."""
    cur.execute(
        f"SELECT m.cod_tipo_ensenanza, m.cod_grado, upper(m.letra_curso), max(m.curso) FROM matriculas.matricula m "
        f"WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND {SQL_ES_VIGENTE} AND m.cod_tipo_ensenanza IS NOT NULL "
        f"AND m.cod_grado IS NOT NULL AND COALESCE(m.letra_curso, '') <> '' GROUP BY 1, 2, 3", (id_est, anio))
    return {(r[0], r[1], r[2]): (r[3] or "") for r in cur.fetchall()}
def _quitar_curso(cur, id_est: int, anio: int, o: dict) -> None:
    cur.execute("DELETE FROM matriculas.oferta_educativa WHERE id_establecimiento = %s AND anio = %s AND cod_tipo_ensenanza = %s "
                "AND cod_grado = %s AND letra = %s", (id_est, anio, o["cod_tipo_ensenanza"], o["cod_grado"], o["letra"]))
    if _contar_curso(cur, id_est, anio, o["curso_etiqueta"])["vigentes"] == 0 and existe_tabla(cur, T_CURSO):
        cur.execute("SAVEPOINT quitar_curso")
        try:
            cur.execute("DELETE FROM matriculas.curso WHERE id_establecimiento = %s AND anio = %s AND cod_tipo_ensenanza = %s "
                        "AND cod_grado = %s AND letra = %s", (id_est, anio, o["cod_tipo_ensenanza"], o["cod_grado"], o["letra"]))
            cur.execute("RELEASE SAVEPOINT quitar_curso")
        except Exception:  # el curso tiene datos del libro de clases: se deja
            cur.execute("ROLLBACK TO SAVEPOINT quitar_curso")
def guardar_estructura(usuario: dict, anio: int, id_est: int, filas: list, confirmar: bool = False, motivo=None,
                       reasignaciones: Optional[list] = None) -> dict:
    """Guarda la estructura completa del anio (reemplaza la lista). Sin activar: borrador o confirmada (confirmar=True exige
    capacidad y cupos). Con el proceso ACTIVO el cambio exige motivo y queda como evento. Quitar un curso con alumnos exige
    indicar el curso destino en `reasignaciones` (409 con la cantidad si falta); no se bajan los cupos bajo los matriculados."""
    _exigir_puede_confirmar(usuario)
    validas, errores = rpa.validar_estructura(filas, confirmar=confirmar)
    if errores:
        raise HTTPException(status_code=422, detail=" ".join(errores))
    id_usuario = usuario.get("id_usuario")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_proceso(cur)
        exigir_tablas(cur, T_OFERTA, T_CURSO)
        _bloqueo(cur, id_est, anio)
        fila = _asegurar_fila(cur, id_est, anio)
        estado = fila.get("estado") or rpa.NO_INICIADO
        if estado == rpa.CERRADO:
            raise HTTPException(status_code=409, detail="El proceso anual de este colegio esta cerrado.")
        actuales = {(o["cod_tipo_ensenanza"], o["cod_grado"], o["letra"]): o for o in _estructura(cur, id_est, anio)}
        nuevas = {reglas_oferta.llave_curso(v): v for v in validas}
        quitados = [o for k, o in actuales.items() if k not in nuevas]
        # Cursos del borrador (promovidos, sin fila en oferta_educativa) con matriculas vigentes que ya no estan en la estructura.
        for k, etiqueta in _cursos_con_vigentes(cur, id_est, anio).items():
            if k not in nuevas and k not in actuales:
                quitados.append({"cod_tipo_ensenanza": k[0], "cod_grado": k[1], "letra": k[2], "curso_etiqueta": etiqueta})
        if estado == rpa.ACTIVO:
            motivo = rpa.validar_motivo(motivo)
            _verificar_acto_confirmacion(usuario, anio, id_est, "modificar_estructura")
            _validar_modificacion_activa(cur, id_est, anio, actuales, nuevas)
        movidas = _reasignar_al_quitar(cur, id_est, anio, quitados, nuevas, reasignaciones, id_usuario)
        for v in validas:
            _upsert_estructura(cur, id_est, anio, v, id_usuario)
        for o in quitados:
            _quitar_curso(cur, id_est, anio, o)
        agregados = [v["curso_etiqueta"] for k, v in nuevas.items() if k not in actuales]
        # Misma transaccion: el texto de las matriculas del anio queda alineado con la etiqueta de la estructura.
        alineadas = len(alineacion_curso_service.alinear_texto_curso(cur, anio, id_establecimiento=id_est))
        detalle = {"cursos": len(validas), "agregados": agregados, "quitados": [o["curso_etiqueta"] for o in quitados],
                   "matriculas_alineadas": alineadas}
        if movidas:
            detalle["reasignaciones"] = movidas
        if estado == rpa.ACTIVO:
            detalle["motivo"] = motivo
            _evento(cur, id_est, anio, "estructura_modificada", id_usuario, detalle)
            nombre = _nombre_colegio(cur, id_est)
            avisar_uatp(cur, id_est, anio, TIPO_AVISO_ESTRUCTURA, "Estructura modificada tras activar",
                        f"{nombre} modifico su estructura {anio} despues de activar el proceso. Motivo: {motivo}")
            resultado_estado = rpa.ACTIVO
        else:
            if confirmar:
                _verificar_acto_confirmacion(usuario, anio, id_est, "confirmar_estructura")
                cur.execute("UPDATE matriculas.proceso_anual SET estado = 'en_configuracion', estructura_confirmada_en = now(), "
                            "estructura_confirmada_por = %s, actualizado_en = now() WHERE id_establecimiento = %s AND anio = %s",
                            (id_usuario, id_est, anio))
                _evento(cur, id_est, anio, "estructura_confirmada", id_usuario, detalle)
            else:
                cur.execute("UPDATE matriculas.proceso_anual SET estado = 'en_configuracion', estructura_confirmada_en = NULL, "
                            "estructura_confirmada_por = NULL, actualizado_en = now() WHERE id_establecimiento = %s AND anio = %s",
                            (id_est, anio))
                _evento(cur, id_est, anio, "estructura_guardada", id_usuario, detalle)
            resultado_estado = rpa.EN_CONFIGURACION
        _sincronizar_seguro(cur, id_est, anio)
        conn.commit()
        return {"guardadas": len(validas), "confirmada": bool(confirmar) or estado == rpa.ACTIVO,
                "estado": resultado_estado, "agregados": agregados, "quitados": detalle["quitados"],
                "reasignadas": sum(m["movidas"] for m in movidas)}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
def _texto_sin_letra(etiqueta: str, letra: str) -> str:
    t = normalizar_texto_curso(etiqueta)
    if letra and t.upper().endswith(" " + letra.upper()):
        t = t[: -(len(letra) + 1)].rstrip()
    return t
def _reasignar_al_quitar(cur, id_est: int, anio: int, quitados: list, nuevas: dict, reasignaciones, id_usuario) -> list:
    """Mueve, en la misma transaccion, las matriculas vigentes de cada curso que se quita al curso destino indicado.
    Pre-matriculas (Por renovar, Pendiente firma) se mueven siempre; Firmadas o Activas confirmadas solo con
    `mover_confirmadas`. Sin destino, o con cupos insuficientes en el destino, responde 409 con la cantidad."""
    mapa_q = {(o["cod_tipo_ensenanza"], o["cod_grado"], o["letra"]): o for o in quitados}
    try:
        reglas = rpa.validar_reasignaciones(reasignaciones, mapa_q, nuevas)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    agregado_destino: dict = {}
    resumen = []
    for k, o in mapa_q.items():
        n = _contar_curso(cur, id_est, anio, o["curso_etiqueta"])["vigentes"]
        if not n:
            continue
        regla = reglas.get(k)
        if not regla:
            hay_otro = any(c[0] == k[0] and c[1] == k[1] for c in nuevas)
            ayuda = ("Primero reasigne esos alumnos. Elija el curso destino de ese grado." if hay_otro else "Primero reasigne esos alumnos o dejelos sin curso asignado.")
            raise HTTPException(status_code=409, detail=f"No se puede quitar {o['curso_etiqueta']}: tiene {n} alumnos "
                                                        f"(matriculas y pre-matriculas vigentes). {ayuda}")
        cur.execute(
            f"SELECT m.id_matricula, m.estado, m.estado_renovacion FROM matriculas.matricula m WHERE m.id_establecimiento = %s "
            f"AND m.anio_escolar = %s AND {SQL_ES_VIGENTE} AND ((m.cod_tipo_ensenanza = %s AND m.cod_grado = %s "
            f"AND upper(COALESCE(m.letra_curso, '')) = %s) OR {sql_clave('m.curso')} = %s) FOR UPDATE",
            (id_est, anio, k[0], k[1], k[2].upper(), clave_curso(o["curso_etiqueta"])))
        filas = cur.fetchall()
        ids = [f[0] for f in filas]
        confirmadas = [f[0] for f in filas if not rpa.es_movible_sin_confirmar(f[1], f[2])]
        if confirmadas and not regla["mover_confirmadas"]:
            raise HTTPException(status_code=409, detail=f"{o['curso_etiqueta']}: {len(confirmadas)} de {len(ids)} matriculas ya estan "
                                                        "firmadas o confirmadas. Confirme expresamente moverlas para quitar el curso.")
        if regla["sin_curso"]:
            curso_txt, letra_d = _texto_sin_letra(o["curso_etiqueta"], k[2]), None
        else:
            destino = nuevas[(k[0], k[1], regla["letra_destino"])]
            curso_txt, letra_d = normalizar_texto_curso(destino["curso_etiqueta"]), regla["letra_destino"]
            cap = destino.get("capacidad_autorizada")
            if cap is not None:
                actual = _contar_curso(cur, id_est, anio, destino["curso_etiqueta"])["vigentes"] + agregado_destino.get(
                    (k[0], k[1], regla["letra_destino"]), 0)
                if reglas_oferta.bloquea_sobrecupo(cap, actual, len(ids) - 1):
                    raise HTTPException(status_code=409, detail=reglas_oferta.mensaje_sobrecupo(
                        destino["curso_etiqueta"], actual + len(ids), int(cap)) + " Suba la capacidad del curso destino o elija otro.")
            agregado_destino[(k[0], k[1], regla["letra_destino"])] = agregado_destino.get(
                (k[0], k[1], regla["letra_destino"]), 0) + len(ids)
        if ids:
            cur.execute("UPDATE matriculas.matricula SET curso = %s, letra_curso = %s WHERE id_matricula = ANY(%s)",
                        (curso_txt, letra_d, ids))
        item = {"cod_tipo": k[0], "cod_grado": k[1], "letra_origen": k[2], "letra_destino": regla["letra_destino"],
                "sin_curso": regla["sin_curso"], "movidas": len(ids), "confirmadas_movidas": len(confirmadas)}
        _evento(cur, id_est, anio, "reasignacion_al_quitar_curso", id_usuario, item)
        resumen.append(item)
    return resumen
def _validar_modificacion_activa(cur, id_est, anio, actuales: dict, nuevas: dict) -> None:
    for k, v in nuevas.items():
        if k in actuales and v["capacidad_autorizada"] is not None:
            mat = _contar_curso(cur, id_est, anio, v["curso_etiqueta"])["matriculados"]
            if v["capacidad_autorizada"] < mat:
                raise HTTPException(status_code=409, detail=f"{v['curso_etiqueta']}: la capacidad ({v['capacidad_autorizada']}) no puede "
                                                            f"quedar bajo los matriculados ({mat}).")
def declarar_sae_no_aplica(usuario: dict, anio: int, id_est: int, motivo) -> dict:
    _exigir_puede_confirmar(usuario)
    motivo = rpa.validar_motivo(motivo)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_proceso(cur)
        _bloqueo(cur, id_est, anio)
        fila = _asegurar_fila(cur, id_est, anio)
        if fila.get("estado") == rpa.CERRADO:
            raise HTTPException(status_code=409, detail="El proceso anual de este colegio esta cerrado.")
        if sae_service.obtener_lista_vigente(cur, anio, id_est) is not None:
            raise HTTPException(status_code=409, detail="El colegio ya tiene una lista SAE cargada: no corresponde declarar que no aplica.")
        nuevo_estado = fila.get("estado") if fila.get("estado") in (rpa.ACTIVO,) else rpa.EN_CONFIGURACION
        cur.execute("UPDATE matriculas.proceso_anual SET sae_estado = 'no_aplica', sae_motivo_no_aplica = %s, estado = %s, "
                    "actualizado_en = now() WHERE id_establecimiento = %s AND anio = %s", (motivo, nuevo_estado, id_est, anio))
        _evento(cur, id_est, anio, "sae_no_aplica", usuario.get("id_usuario"), {"motivo": motivo})
        _sincronizar_seguro(cur, id_est, anio)
        conn.commit()
        return {"ok": True, "sae_estado": rpa.SAE_NO_APLICA}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
def iniciar(usuario: dict, anio: int, id_est: int) -> dict:
    """Abre la configuracion del anio (no_iniciado -> en_configuracion) y avisa al Director/a lo que falta. Idempotente."""
    _exigir_puede_confirmar(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_proceso(cur)
        _bloqueo(cur, id_est, anio)
        fila = _asegurar_fila(cur, id_est, anio)
        estado = fila.get("estado") or rpa.NO_INICIADO
        if estado in (rpa.ACTIVO, rpa.CERRADO):
            raise HTTPException(status_code=409, detail=f"El proceso ya esta en estado '{estado}'.")
        if estado == rpa.NO_INICIADO:
            cur.execute("UPDATE matriculas.proceso_anual SET estado = 'en_configuracion', actualizado_en = now() "
                        "WHERE id_establecimiento = %s AND anio = %s", (id_est, anio))
            _evento(cur, id_est, anio, "iniciado", usuario.get("id_usuario"), {})
        calc = calcular_estado(cur, id_est, anio)
        faltan = rpa.faltantes(calc["checklist"])
        avisados = _sincronizar_seguro(cur, id_est, anio)
        conn.commit()
        return {"ok": True, "estado": rpa.EN_CONFIGURACION, "faltantes": faltan, "avisos": avisados}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
def activar(usuario: dict, anio: int, id_est: int) -> dict:
    """en_configuracion -> activo. 409 con la lista de lo que falta. Solo Director/a del colegio o TI."""
    _exigir_puede_confirmar(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_proceso(cur)
        _bloqueo(cur, id_est, anio)
        fila = _asegurar_fila(cur, id_est, anio)
        estado = fila.get("estado") or rpa.NO_INICIADO
        if estado == rpa.ACTIVO:
            raise HTTPException(status_code=409, detail="El proceso ya esta activo.")
        if estado == rpa.CERRADO:
            raise HTTPException(status_code=409, detail="El proceso anual de este colegio esta cerrado.")
        calc = calcular_estado(cur, id_est, anio)
        faltan = rpa.faltantes(calc["checklist"])
        if faltan:
            raise HTTPException(status_code=409, detail="No se puede activar el proceso. Falta: " + "; ".join(faltan) + ".")
        _verificar_acto_confirmacion(usuario, anio, id_est, "activar")
        cur.execute("UPDATE matriculas.proceso_anual SET estado = 'activo', activado_en = now(), activado_por = %s, "
                    "sae_estado = %s, actualizado_en = now() WHERE id_establecimiento = %s AND anio = %s",
                    (usuario.get("id_usuario"), rpa.SAE_CARGADA if calc["lista_sae"] else rpa.SAE_NO_APLICA, id_est, anio))
        _evento(cur, id_est, anio, "activado", usuario.get("id_usuario"), {"cursos": len(calc["estructura"])})
        resolver_avisos_colegio(cur, id_est, anio)
        nombre = _nombre_colegio(cur, id_est)
        avisar_uatp(cur, id_est, anio, TIPO_AVISO_ACTIVADO, f"Proceso {anio} activado",
                    f"{nombre} activo su proceso de matricula {anio}.")
        from services import proyeccion_service  # import diferido (evita ciclo)
        criticas = [a for a in proyeccion_service.alertas_cur(cur, id_est, anio, calc=calc) if a["nivel"] == "critica"]
        if criticas:
            avisar_uatp(cur, id_est, anio, TIPO_AVISO_DEFICIT, f"{nombre}: alertas criticas del proceso {anio}",
                        f"El colegio activo con {len(criticas)} alerta(s) critica(s), por ejemplo: {criticas[0]['texto']}")
        conn.commit()
        return {"ok": True, "estado": rpa.ACTIVO}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
def cerrar(usuario: dict, anio: int, id_est: int) -> dict:
    if not _es_ti(usuario):
        raise HTTPException(status_code=403, detail="Solo TI cierra el proceso anual de un colegio.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_proceso(cur)
        _bloqueo(cur, id_est, anio)
        fila = _leer_fila(cur, id_est, anio, bloquear=True)
        estado = (fila or {}).get("estado") or rpa.NO_INICIADO
        if not rpa.transicion_valida(estado, rpa.CERRADO):
            raise HTTPException(status_code=409, detail=f"Solo se cierra un proceso activo (estado actual: '{estado}').")
        cur.execute("UPDATE matriculas.proceso_anual SET estado = 'cerrado', cerrado_en = now(), cerrado_por = %s, "
                    "actualizado_en = now() WHERE id_establecimiento = %s AND anio = %s", (usuario.get("id_usuario"), id_est, anio))
        _evento(cur, id_est, anio, "cerrado", usuario.get("id_usuario"), {})
        resolver_avisos_colegio(cur, id_est, anio)
        conn.commit()
        return {"ok": True, "estado": rpa.CERRADO}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
# ------------------------------------------------------------------ reasignacion y repitentes
def _curso_en_estructura(cur, id_est: int, anio: int, tipo: int, grado: int, letra: str) -> Optional[dict]:
    for o in _estructura(cur, id_est, anio):
        if (o["cod_tipo_ensenanza"], o["cod_grado"], o["letra"]) == (int(tipo), int(grado), (letra or "").upper()):
            return o
    return None
def reasignar(usuario: dict, anio: int, id_est: int, cod_tipo: int, cod_grado: int, letra_origen: str, letra_destino: str,
              confirmar: bool = False) -> dict:
    """Mueve de una letra a otra las pre-matriculas 'Por renovar' de un grado. Sin confirmar solo informa la cantidad."""
    _exigir_puede_confirmar(usuario)
    _exigir_sin_alcance(usuario)
    letra_o, letra_d = (letra_origen or "").strip().upper(), (letra_destino or "").strip().upper()
    if letra_o == letra_d:
        raise HTTPException(status_code=422, detail="La letra de origen y la de destino son iguales.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_proceso(cur)
        destino = _curso_en_estructura(cur, id_est, anio, cod_tipo, cod_grado, letra_d)
        if not destino:
            raise HTTPException(status_code=409, detail="El curso de destino no esta en la estructura del anio. Agreguelo primero.")
        _bloqueo(cur, id_est, anio)
        cur.execute("SELECT m.id_matricula FROM matriculas.matricula m WHERE m.id_establecimiento = %s AND m.anio_escolar = %s "
                    "AND m.cod_tipo_ensenanza = %s AND m.cod_grado = %s AND COALESCE(m.letra_curso, '') = %s "
                    "AND m.estado = 'Activa' AND lower(COALESCE(m.estado_renovacion, '')) = 'por renovar' FOR UPDATE",
                    (id_est, anio, cod_tipo, cod_grado, letra_o))
        ids = [r[0] for r in cur.fetchall()]
        if not confirmar:
            return {"aplicado": False, "cantidad": len(ids), "curso_destino": destino["curso_etiqueta"]}
        if ids:
            cur.execute("UPDATE matriculas.matricula SET curso = %s, letra_curso = %s WHERE id_matricula = ANY(%s) "
                        "AND lower(COALESCE(estado_renovacion, '')) = 'por renovar'",
                        (normalizar_texto_curso(destino["curso_etiqueta"]), letra_d, ids))
        _evento(cur, id_est, anio, "reasignacion", usuario.get("id_usuario"),
                {"cod_tipo": cod_tipo, "cod_grado": cod_grado, "letra_origen": letra_o, "letra_destino": letra_d, "cantidad": len(ids)})
        conn.commit()
        return {"aplicado": True, "cantidad": len(ids), "curso_destino": destino["curso_etiqueta"]}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
def _origen_repitencia(cur, id_est: int, id_alumno: int, anio_m: int):
    cur.execute("SELECT m.id_matricula, m.cod_tipo_ensenanza, m.cod_grado, COALESCE(m.letra_curso, ''), m.curso, m.nivel_ensenanza "
                "FROM matriculas.matricula m WHERE m.id_estudiante = %s AND m.id_establecimiento = %s AND m.anio_escolar = %s "
                "AND m.estado = 'Activa' ORDER BY m.id_matricula DESC LIMIT 1", (id_alumno, id_est, anio_m - 1))
    return cur.fetchone()
def cursos_mismo_grado(cur, id_est: int, anio: int, tipo: int, grado: int) -> list:
    """Cursos (todas las letras) de un grado y tipo de ensenanza en el anio: la estructura (oferta_educativa) del colegio; si no
    hay ninguna de ese grado, la tabla curso del anio."""
    # En media (HC y TP) el plan puede cambiar de un anio a otro (p. ej. 3° medio A 610 en 2026 y 810 en 2027): se buscan
    # los cursos del mismo grado en cualquier tipo de media; primero los del mismo tipo de origen.
    tipos = _tipos_cambio(tipo)
    cursos = _cursos_grado_tipos(cur, id_est, anio, tipos, grado)
    cursos = sorted(cursos, key=lambda c: (c["letra"], c["cod_tipo_ensenanza"] != int(tipo)))
    vistos, unicos = set(), []
    for c in cursos:  # una entrada por letra (la del mismo tipo de origen si existe)
        if (c["letra"] or "").upper() not in vistos:
            vistos.add((c["letra"] or "").upper())
            unicos.append(c)
    return unicos
def opciones_repitente(cur, id_est: int, id_alumno: int, anio: int) -> dict:
    """Origen del alumno (anio-1) y cursos de ese mismo grado en el anio, para el selector de Confirmar renovacion."""
    o = _origen_repitencia(cur, id_est, id_alumno, anio)
    if not o:
        return {"disponible": False, "mensaje": "No hay matricula de origen del anio anterior en este colegio.", "cursos": []}
    _, tipo_o, grado_o, letra_o, curso_o, _nivel = o
    cursos = cursos_mismo_grado(cur, id_est, anio, tipo_o, grado_o)
    if not cursos:
        return {"disponible": False, "origen": curso_o, "letra_origen": letra_o, "cursos": [],
                "mensaje": f"No hay cursos de {curso_o} (mismo grado) para {anio}. Agregue el curso a la estructura antes de marcar repitente."}
    return {"disponible": True, "origen": curso_o, "letra_origen": letra_o, "cod_tipo_ensenanza": tipo_o, "cod_grado": grado_o,
            "cursos": [{"letra": c["letra"], "curso_etiqueta": c["curso_etiqueta"]} for c in cursos], "mensaje": None}
def resolver_destino_repitente(cur, id_est: int, id_alumno: int, anio_m: int, tipo_actual, grado_actual,
                               letra: Optional[str] = None, desde_confirmacion: bool = False) -> dict:
    """Valida y devuelve el curso destino de un repitente: mismo tipo y grado de origen. `letra` por defecto es la de origen.
    Endpoint de Director/a: 409. Desde la confirmacion de renovacion: 422 (curso que no existe) y se permite elegir otra letra
    aunque la pre-matricula ya este en el grado de origen."""
    codigo = 422 if desde_confirmacion else 409
    o = _origen_repitencia(cur, id_est, id_alumno, anio_m)
    if not o:
        raise HTTPException(status_code=409, detail="No hay matricula de origen del anio anterior en este colegio.")
    _, tipo_o, grado_o, letra_o, _curso_o, nivel_o = o
    if not desde_confirmacion and (tipo_o, grado_o) == (tipo_actual, grado_actual):
        raise HTTPException(status_code=409, detail="La pre-matricula ya esta en el grado de origen.")
    letra_d = (letra if letra is not None else letra_o or "").strip().upper()
    destino = _curso_en_estructura(cur, id_est, anio_m, tipo_o, grado_o, letra_d) or next(
        (c for c in cursos_mismo_grado(cur, id_est, anio_m, tipo_o, grado_o) if (c["letra"] or "").upper() == letra_d), None)
    if not destino:
        raise HTTPException(status_code=codigo, detail="El curso del grado de origen no esta en la estructura del anio. Agreguelo primero."
                            if not desde_confirmacion else
                            "El curso elegido no existe para el anio en el mismo grado y tipo de ensenanza que el alumno cursaba. "
                            "Elija una letra de la lista o pida al Director/a que agregue el curso.")
    return {"tipo": int(destino.get("cod_tipo_ensenanza") or tipo_o), "grado": grado_o, "letra": letra_d,
            "curso": normalizar_texto_curso(destino["curso_etiqueta"]), "curso_etiqueta": destino["curso_etiqueta"], "nivel": nivel_o}
TIPOS_MEDIA_CAMBIO = (310, 410, 510, 610, 710, 810)  # media HC y TP: se puede pasar de una a otra dentro del mismo grado
def _tipos_cambio(tipo) -> tuple:
    """Tipos de ensenanza a los que puede pasar un alumno de `tipo`: toda la media entre si; basica y parvularia, solo el mismo."""
    return TIPOS_MEDIA_CAMBIO if int(tipo) in TIPOS_MEDIA_CAMBIO else (int(tipo),)
def _cursos_grado_tipos(cur, id_est: int, anio: int, tipos: tuple, grado: int) -> list:
    """Cursos de un grado en los tipos dados: la estructura del anio (oferta_educativa) y, si no hay ninguno, la tabla curso."""
    cursos = [o for o in _estructura(cur, id_est, anio) if o["cod_tipo_ensenanza"] in tipos and o["cod_grado"] == int(grado)]
    if not cursos and existe_tabla(cur, "curso"):
        cur.execute("SELECT cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta FROM matriculas.curso "
                    "WHERE anio = %s AND id_establecimiento = %s AND cod_tipo_ensenanza = ANY(%s) AND cod_grado = %s",
                    (anio, id_est, list(tipos), int(grado)))
        cursos = [{"cod_tipo_ensenanza": f[0], "cod_grado": f[1], "letra": f[2] or "", "curso_etiqueta": f[3]} for f in cur.fetchall()]
    return sorted(cursos, key=lambda c: (c["letra"], c["cod_tipo_ensenanza"]))
def opciones_cambio_letra(cur, id_est: int, anio: int, tipo, grado, letra_actual: str, curso_actual: str) -> dict:
    """Otros cursos del MISMO grado para «Cambiar letra»: en media, de cualquier tipo (310 a 810); en basica y parvularia, del mismo tipo."""
    letra_a = (letra_actual or "").strip().upper()
    otros = [c for c in _cursos_grado_tipos(cur, id_est, anio, _tipos_cambio(tipo), grado)
             if (c["cod_tipo_ensenanza"], (c["letra"] or "").strip().upper()) != (int(tipo), letra_a)]
    base = {"curso_actual": curso_actual, "letra_actual": letra_actual, "cod_tipo_ensenanza": tipo, "cod_grado": grado,
            "tipo_actual_nombre": nombre_tipo_ensenanza(tipo)}
    if not otros:
        return {**base, "disponible": False, "cursos": [],
                "mensaje": "No hay otros cursos de este nivel en la estructura; el Director/a puede agregarlo en Proceso de matrícula > Cursos y cupos."}
    return {**base, "disponible": True, "mensaje": None,
            "cursos": [{"letra": c["letra"], "curso_etiqueta": c["curso_etiqueta"], "cod_tipo_ensenanza": c["cod_tipo_ensenanza"],
                        "tipo_nombre": nombre_tipo_ensenanza(c["cod_tipo_ensenanza"]),
                        "cambia_tipo": c["cod_tipo_ensenanza"] != int(tipo)} for c in otros]}
def resolver_destino_cambio_letra(cur, id_est: int, anio: int, tipo, grado, nivel, letra, tipo_pedido=None, grado_pedido=None) -> dict:
    """Valida el destino de «Cambiar letra»: MISMO grado (422 si no) y un tipo permitido (media entre si; basica y parvularia el
    mismo; 422 si no) con un curso que exista en la estructura del anio (422 si no). `tipo_pedido` es el tipo del curso destino."""
    tipo_d = int(tipo_pedido) if tipo_pedido is not None else int(tipo)
    if tipo_d not in _tipos_cambio(tipo) or (grado_pedido is not None and int(grado_pedido) != int(grado)):
        raise HTTPException(status_code=422, detail="El cambio solo puede ser a un curso del mismo grado y, en media, de la enseñanza media (HC o TP).")
    letra_d = (letra or "").strip().upper()
    if not letra_d:
        raise HTTPException(status_code=422, detail="Indique la letra del curso al que pasa el estudiante.")
    destino = next((c for c in _cursos_grado_tipos(cur, id_est, anio, (tipo_d,), grado) if (c["letra"] or "").strip().upper() == letra_d), None)
    if not destino:
        raise HTTPException(status_code=422, detail="El curso elegido no existe para el año en el mismo grado. "
                            "Elija un curso de la lista o pida al Director/a que lo agregue en Proceso de matrícula > Cursos y cupos.")
    return {"tipo": tipo_d, "grado": int(grado), "letra": letra_d, "curso": normalizar_texto_curso(destino["curso_etiqueta"]),
            "curso_etiqueta": destino["curso_etiqueta"], "nivel": nivel}
def aplicar_destino_repitente(cur, id_matricula: int, destino: dict) -> None:
    cur.execute("UPDATE matriculas.matricula SET cod_tipo_ensenanza = %s, cod_grado = %s, letra_curso = %s, curso = %s, "
                "nivel_ensenanza = %s WHERE id_matricula = %s AND lower(COALESCE(estado_renovacion, '')) = 'por renovar'",
                (destino["tipo"], destino["grado"], destino["letra"], destino["curso"], destino["nivel"], id_matricula))
def marcar_repitente(usuario: dict, id_matricula: int) -> dict:
    """Decision 8: deja a un alumno en el mismo grado de origen. id_matricula es la pre-matricula 'Por renovar' del anio destino
    (se mueve al grado de origen) o la fila de origen marcada 'Egresado' (se recrea la pre-matricula y se quita 'Egresado')."""
    _exigir_puede_confirmar(usuario)
    _exigir_sin_alcance(usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_proceso(cur)
        cur.execute("SELECT m.id_establecimiento, m.anio_escolar, m.id_estudiante, m.estado, m.estado_renovacion, m.cod_tipo_ensenanza, "
                    "m.cod_grado, COALESCE(m.letra_curso, ''), m.curso, m.nivel_ensenanza FROM matriculas.matricula m "
                    "WHERE m.id_matricula = %s FOR UPDATE", (id_matricula,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Matricula no encontrada.")
        id_est, anio_m, id_alumno, estado, renov, tipo, grado, letra, curso, nivel = f
        if not _es_ti(usuario) and int(usuario.get("id_establecimiento") or 0) != int(id_est):
            raise HTTPException(status_code=403, detail="No tiene permisos sobre otro establecimiento.")
        renov_n = (renov or "").strip().lower()
        if renov_n == "egresado":
            anio_dest, grado_dest, tipo_dest, letra_dest, curso_dest, nivel_dest = anio_m + 1, grado, tipo, letra, curso, nivel
            cur.execute("SELECT 1 FROM matriculas.matricula WHERE id_estudiante = %s AND id_establecimiento = %s AND anio_escolar = %s "
                        "AND estado <> 'Anulada'", (id_alumno, id_est, anio_dest))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="El alumno ya tiene matricula del anio siguiente en este colegio.")
            if not _curso_en_estructura(cur, id_est, anio_dest, tipo_dest, grado_dest, letra_dest):
                raise HTTPException(status_code=409, detail="El curso del mismo grado no esta en la estructura del anio siguiente. Agreguelo primero.")
            cur.execute("INSERT INTO matriculas.matricula (numero_correlativo, anio_escolar, id_estudiante, id_establecimiento, "
                        "fecha_matricula, nivel_ensenanza, curso, estado, cod_tipo_ensenanza, cod_grado, letra_curso, "
                        "id_usuario_ejecutor, estado_firma, estado_renovacion) "
                        "VALUES (NULL, %s, %s, %s, make_date(%s, 3, 1), %s, %s, 'Activa', %s, %s, %s, %s, 'Pendiente', 'Por renovar')",
                        (anio_dest, id_alumno, id_est, anio_dest, nivel_dest, normalizar_texto_curso(curso_dest), tipo_dest,
                         grado_dest, letra_dest, usuario.get("id_usuario")))
            cur.execute("UPDATE matriculas.matricula SET estado_renovacion = NULL WHERE id_matricula = %s", (id_matricula,))
            anio_evento, accion = anio_dest, "recrea_prematricula"
        elif renov_n == "por renovar" and estado == "Activa":
            destino = resolver_destino_repitente(cur, id_est, id_alumno, anio_m, tipo, grado)
            aplicar_destino_repitente(cur, id_matricula, destino)
            anio_evento, accion = anio_m, "mueve_prematricula"
        else:
            raise HTTPException(status_code=409, detail="Solo se puede marcar repitente una pre-matricula 'Por renovar' o una fila de origen 'Egresado'. "
                                                        "Los estados avanzados no se modifican.")
        _evento(cur, id_est, anio_evento, "repitente", usuario.get("id_usuario"), {"id_matricula": id_matricula, "accion": accion})
        conn.commit()
        return {"ok": True, "accion": accion}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
# ------------------------------------------------------------------ gate
def exigir_proceso_activo(cur, usuario: dict, anio, id_est, cod_tipo=None, cod_grado=None, letra=None, curso_texto=None) -> None:
    """Llamar dentro de la transaccion de crear matricula y confirmar renovacion (despues de la continuidad, antes del SAE).
    Con PROCESO_ANUAL_EXIGE_ACTIVACION=false (defecto) no hace nada. Aplica solo a anio >= PROCESO_ANUAL_ANIO_DESDE; TI y Admision SLEP
    estan exentos; los tipos de adultos y especial no entran. Tabla ausente: permite y deja un warning (nunca bloquea por migracion)."""
    if not config.PROCESO_ANUAL_EXIGE_ACTIVACION:
        return
    if anio is None or int(anio) < config.PROCESO_ANUAL_ANIO_DESDE:
        return
    if roles.opera_en_cualquier_colegio((usuario or {}).get("rol")):  # TI y Admision SLEP
        return
    if cod_tipo is not None and not rpa.tipo_en_proceso(cod_tipo):
        return
    if not existe_tabla(cur, T_PROCESO):
        logger.warning("[PROCESO_ANUAL] bandera activa pero falta %s: no se bloquea la matricula.", MIGRACION)
        return
    anio = int(anio)
    fila = _leer_fila(cur, id_est, anio)
    estado = (fila or {}).get("estado") or rpa.NO_INICIADO
    if estado == rpa.CERRADO:
        raise HTTPException(status_code=409, detail=f"El proceso de matricula {anio} de este colegio esta cerrado.")
    if estado != rpa.ACTIVO:
        # Marcha blanca por colegio: con PROCESO_ANUAL_BLOQUEA_NO_ACTIVOS=false (defecto) un colegio que aun no activa
        # su proceso matricula como siempre; la validacion de cursos confirmados rige solo para los que ya activaron.
        if not config.PROCESO_ANUAL_BLOQUEA_NO_ACTIVOS:
            return
        calc = calcular_estado(cur, id_est, anio)
        faltan = rpa.faltantes(calc["checklist"]) or ["la activacion del proceso por el Director/a"]
        raise HTTPException(status_code=409, detail=f"El proceso de matricula {anio} de este colegio aun no esta activo. "
                                                    "Falta: " + "; ".join(faltan) + ".")
    if not existe_tabla(cur, T_OFERTA):
        logger.warning("[PROCESO_ANUAL] falta oferta_educativa: no se valida el curso contra la estructura.")
        return
    clave = clave_curso(curso_texto) if curso_texto else ""
    cur.execute(
        "SELECT 1 FROM matriculas.oferta_educativa WHERE id_establecimiento = %s AND anio = %s AND "
        f"((cod_tipo_ensenanza = %s AND cod_grado = %s AND letra = %s) OR ({sql_clave('curso_etiqueta')} = %s AND %s <> '')) LIMIT 1",
        (id_est, anio, cod_tipo if cod_tipo is not None else -1, cod_grado if cod_grado is not None else -1,
         (letra or "").strip().upper(), clave, clave))
    if not cur.fetchone():
        nombre = curso_texto or "El curso elegido"
        raise HTTPException(status_code=409, detail=f"{nombre} no esta en la estructura de cursos confirmada por el Director/a "
                                                    f"para {anio}. Pida al Director/a agregarlo antes de matricular.")

