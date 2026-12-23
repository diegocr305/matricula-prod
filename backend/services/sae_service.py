"""Lista de resultados SAE: carga con reemplazo y bitacora, lista vigente, resumen y exportacion (steering 27).
Los contactos del apoderado viven solo en sae_resultado y nunca se listan ni se exportan.
Sin la migracion: las lecturas responden 'lista no cargada' y las escrituras 503 nombrando el script."""
import hashlib
import io
import re

from fastapi import HTTPException

import reglas_sae as rs
import reglas_nivel_edad as rne
import roles
import config
from database import get_db_connection
from alcance_cursos import curso_en_alcance
from reglas_anulacion import validar_motivo
from services import aviso_service, sae_parser
from services.auditoria_exportacion_service import registrar_exportacion
from services.modulo_academico import existe_tabla
from services.utils import normalizar_rut

MIGRACION = "apply_sae_admision_migration.py"
TABLAS = ("sae_carga", "sae_resultado")
MAX_BYTES = 2 * 1024 * 1024
ESTADOS_PRE = ("Por renovar", "Pendiente firma")


def _es_ti(usuario: dict) -> bool:
    """Opera sobre cualquier colegio: TI y Admision SLEP (nombre historico)."""
    return roles.opera_en_cualquier_colegio(usuario.get("rol"))


def _exigir_migracion(cur) -> None:
    if not all(existe_tabla(cur, t) for t in TABLAS):
        raise HTTPException(status_code=503, detail=f"Lista SAE no disponible: falta aplicar la migracion {MIGRACION}.")


def _rechazar_acotado(usuario: dict) -> None:
    if usuario.get("alcance_cursos") is not None:
        raise HTTPException(status_code=403, detail="Su perfil esta limitado a sus cursos y no puede acceder a la lista SAE.")


def _colegio_efectivo(usuario: dict, id_establecimiento) -> int:
    """Colegio sobre el que opera: el propio para perfiles de colegio; los de nivel central deben indicarlo."""
    if roles.es_slep(usuario.get("rol")):
        if not id_establecimiento:
            raise HTTPException(status_code=422, detail="Indique el establecimiento (establecimiento_id).")
        return int(id_establecimiento)
    propio = usuario.get("id_establecimiento")
    if not propio:
        raise HTTPException(status_code=403, detail="Su usuario no tiene un establecimiento asignado.")
    if id_establecimiento and int(id_establecimiento) != int(propio):
        raise HTTPException(status_code=403, detail="No tiene permisos sobre otro establecimiento.")
    return int(propio)


def obtener_lista_vigente(cur, anio: int, id_establecimiento: int):
    """Resumen de la carga vigente o None (sin tabla o sin lista cargada)."""
    if not all(existe_tabla(cur, t) for t in TABLAS):
        return None
    cur.execute(
        "SELECT id, archivo, sha256, n_total, n_continua, n_nuevo, n_se_va, n_desconocido, n_invalidas, creada_en "
        "FROM sae_carga WHERE anio = %s AND id_establecimiento = %s AND estado = 'vigente'",
        (anio, id_establecimiento))
    f = cur.fetchone()
    if not f:
        return None
    return {"id_carga": f[0], "archivo": f[1], "sha256": f[2], "anio": anio, "id_establecimiento": id_establecimiento,
            "total": f[3], "continua": f[4], "nuevo": f[5], "se_va": f[6], "desconocido": f[7], "invalidas": f[8],
            "cargada_en": f[9]}


def cargar_resultados(cur, anio: int, id_establecimiento: int) -> dict:
    """{run: {run, nombre, estado_sae, estado_original, cod_tipo_ensenanza, cod_grado, grado_texto, jornada}} (sin contactos)."""
    cur.execute(
        "SELECT run, nombre, estado_sae, estado_original, cod_tipo_ensenanza, cod_grado, grado_texto, jornada "
        "FROM sae_resultado WHERE anio = %s AND id_establecimiento = %s", (anio, id_establecimiento))
    claves = ("run", "nombre", "estado_sae", "estado_original", "cod_tipo_ensenanza", "cod_grado", "grado_texto", "jornada")
    return {f[0]: dict(zip(claves, f)) for f in cur.fetchall()}


def escribir_carga(cur, anio, id_establecimiento, archivo, sha, parsed, id_usuario) -> int:
    """Reemplaza la lista vigente del (anio, colegio) dentro de la transaccion del llamador. Devuelve id_carga."""
    cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (7301, int(id_establecimiento) * 10000 + int(anio) % 10000))
    cur.execute("UPDATE sae_carga SET estado = 'reemplazada' WHERE anio = %s AND id_establecimiento = %s AND estado = 'vigente'",
                (anio, id_establecimiento))
    cur.execute("DELETE FROM sae_resultado WHERE anio = %s AND id_establecimiento = %s", (anio, id_establecimiento))
    r = parsed["resumen"]
    cur.execute(
        "INSERT INTO sae_carga (anio, id_establecimiento, archivo, sha256, estado, n_total, n_continua, n_nuevo, n_se_va, "
        "n_desconocido, n_invalidas, id_usuario) VALUES (%s,%s,%s,%s,'vigente',%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (anio, id_establecimiento, (archivo or "")[:255], sha, r["total"], r["continua"], r["nuevo"], r["se_va"],
         r["desconocido"], r["invalidas"], id_usuario))
    id_carga = cur.fetchone()[0]
    cur.executemany(
        "INSERT INTO sae_resultado (id_carga, anio, id_establecimiento, run, nombre, estado_sae, estado_original, "
        "cod_tipo_ensenanza, cod_grado, grado_texto, jornada, apoderado_nombre, apoderado_celular, apoderado_email) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        [(id_carga, anio, id_establecimiento, f["run"], f["nombre"], f["estado_sae"], f["estado_original"],
          f["cod_tipo_ensenanza"], f["cod_grado"], f["grado_texto"], f["jornada"], f["apoderado_nombre"],
          f["apoderado_celular"], f["apoderado_email"]) for f in parsed["filas"]])
    _marcar_proceso_sae_cargada(cur, anio, id_establecimiento, id_usuario)
    return id_carga


def _marcar_proceso_sae_cargada(cur, anio, id_establecimiento, id_usuario) -> None:
    """Si el colegio estaba marcado 'no_aplica' en el proceso anual (steering 28) y ahora tiene lista, pasa a 'cargada'
    y deja el evento. No cambia el estado del proceso. Sin la tabla o sin fila no hace nada."""
    if not (existe_tabla(cur, "proceso_anual") and existe_tabla(cur, "proceso_anual_evento")):
        return
    cur.execute("UPDATE matriculas.proceso_anual SET sae_estado = 'cargada', sae_motivo_no_aplica = NULL, actualizado_en = now() "
                "WHERE id_establecimiento = %s AND anio = %s AND sae_estado = 'no_aplica'", (id_establecimiento, anio))
    if getattr(cur, "rowcount", 0) == 1:
        cur.execute("INSERT INTO matriculas.proceso_anual_evento (id_establecimiento, anio, tipo, id_usuario, detalle) "
                    "VALUES (%s, %s, 'sae_cargada', %s, %s::jsonb)",
                    (id_establecimiento, anio, id_usuario, '{"origen": "carga de lista SAE"}'))


def _vista_previa(parsed: dict) -> dict:
    return {"rbd": parsed["rbd"], "anio": parsed["anio"], "nombre_colegio": parsed["nombre_colegio"],
            "resumen": parsed["resumen"], "invalidas": parsed["invalidas"][:200]}


def cargar_lista(actor: dict, id_establecimiento, contenido: bytes, nombre_archivo: str, aplicar: bool, anio=None) -> dict:
    """Vista previa (aplicar=False, no escribe) o carga con reemplazo transaccional (aplicar=True)."""
    if not roles.puede_cargar_lista_sae(actor.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no puede cargar la lista de resultados SAE.")
    _rechazar_acotado(actor)
    id_est = _colegio_efectivo(actor, id_establecimiento)
    if len(contenido) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="El archivo supera 2 MB.")
    parsed = sae_parser.leer_lista_sae(contenido, nombre_archivo, anio)
    anio_final = parsed["anio"] or (int(anio) if anio else None)
    if not anio_final:
        raise HTTPException(status_code=422, detail="No se pudo leer el anio del nombre del archivo. Indique el anio (en un CSV siempre es obligatorio) o no renombre el archivo.")
    if not parsed["rbd"]:
        raise HTTPException(status_code=422, detail="No se pudo leer el RBD del nombre del archivo. No renombre el archivo descargado del SAE.")
    if not parsed["filas"]:
        raise HTTPException(status_code=422, detail="Ninguna fila del archivo es valida: " + "; ".join(
            f"fila {i['fila']}: {i['motivo']}" for i in parsed["invalidas"][:5]))
    sha = hashlib.sha256(contenido).hexdigest()
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT rbd, nombre FROM establecimiento WHERE id_establecimiento = %s", (id_est,))
        est = cur.fetchone()
        if not est:
            raise HTTPException(status_code=404, detail="Establecimiento no encontrado.")
        if str(est[0]).strip() != str(parsed["rbd"]).strip():
            raise HTTPException(status_code=422, detail=f"El archivo es del RBD {parsed['rbd']} y el establecimiento seleccionado es el RBD {est[0]}.")
        vigente = obtener_lista_vigente(cur, anio_final, id_est)
        misma = bool(vigente and vigente["sha256"] == sha)
        resultado = {**_vista_previa(parsed), "anio": anio_final, "id_establecimiento": id_est, "colegio": est[1],
                     "sin_cambios": misma, "reemplaza_lista": bool(vigente and not misma), "aplicado": False}
        if parsed["resumen"]["desconocido"]:
            resultado["advertencias"] = [f"{n} fila(s) con estado SAE no reconocido: {t}"
                                         for t, n in parsed["resumen"]["estados_desconocidos"].items()]
        if not aplicar:
            return resultado
        _exigir_migracion(cur)
        if misma:
            return resultado
        id_carga = escribir_carga(cur, anio_final, id_est, nombre_archivo, sha, parsed, actor.get("id_usuario"))
        conn.commit()
        return {**resultado, "aplicado": True, "id_carga": id_carga}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def listar_cargas(usuario: dict, anio: int, id_establecimiento=None) -> dict:
    if not roles.puede_ver_resumen_sae(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no puede ver la lista SAE.")
    _rechazar_acotado(usuario)
    id_est = _colegio_efectivo(usuario, id_establecimiento)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not all(existe_tabla(cur, t) for t in TABLAS):
            return {"lista_no_cargada": True, "cargas": []}
        cur.execute(
            "SELECT c.id, c.archivo, c.estado, c.n_total, c.n_continua, c.n_nuevo, c.n_se_va, c.n_desconocido, c.n_invalidas, "
            "c.creada_en, u.email_institucional FROM sae_carga c LEFT JOIN usuario u ON u.id_usuario = c.id_usuario "
            "WHERE c.anio = %s AND c.id_establecimiento = %s ORDER BY c.creada_en DESC, c.id DESC", (anio, id_est))
        claves = ("id", "archivo", "estado", "total", "continua", "nuevo", "se_va", "desconocido", "invalidas", "cargada_en", "usuario")
        return {"lista_no_cargada": False, "cargas": [dict(zip(claves, f)) for f in cur.fetchall()]}
    finally:
        cur.close()
        conn.close()


def _es_pre(estado, estado_renov) -> bool:
    return estado_renov in ESTADOS_PRE or estado == "Pendiente Firma"


def _item(run, nombre, extra=None) -> dict:
    d = {"run": run, "nombre": nombre}
    if extra:
        d.update(extra)
    return d


def _resumen_colegio_cur(cur, anio: int, id_est: int) -> dict:
    lista = obtener_lista_vigente(cur, anio, id_est)
    if not lista:
        return {"lista_no_cargada": True, "anio": anio, "id_establecimiento": id_est}
    resultados = cargar_resultados(cur, anio, id_est)
    cur.execute(
        "SELECT e.run_ipe, e.nombres, e.apellido_paterno, m.estado, m.estado_renovacion FROM matricula m "
        "JOIN estudiante e ON e.id_estudiante = m.id_estudiante "
        "WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND COALESCE(m.estado, '') <> 'Anulada'",
        (id_est, anio))
    mats = {}
    entradas = []
    for run_ipe, nombres, ap, estado, renov in cur.fetchall():
        entrada = (f"{nombres or ''} {ap or ''}".strip(), _es_pre(estado, renov))
        # El RGM guarda el IPE con DV ('100833203-3') y la lista SAE sin DV ('100833203'): se registra bajo todas sus claves.
        claves = claves_run(run_ipe) or [normalizar_rut(run_ipe)]
        entradas.append((claves, entrada))
        for clave in claves:
            mats.setdefault(clave, entrada)
    por_estado = {rs.ESTADO_CONTINUA: [], rs.ESTADO_NUEVO: [], rs.ESTADO_SE_VA: [], rs.ESTADO_DESCONOCIDO: []}
    ya, nuevos_pend, se_va_pre, continua_sin = [], [], [], []
    for run, r in resultados.items():
        it = _item(run, r["nombre"], {"curso": r["grado_texto"]})
        por_estado[r["estado_sae"]].append(it)
        m = mats.get(run)
        if m and not m[1]:
            ya.append(it)
        if r["estado_sae"] == rs.ESTADO_NUEVO and not m:
            nuevos_pend.append(it)
        if r["estado_sae"] == rs.ESTADO_SE_VA and m and m[1]:
            se_va_pre.append(it)
        if r["estado_sae"] == rs.ESTADO_CONTINUA and not m:
            continua_sin.append(it)
    fuera = [_item(claves[0], m[0]) for claves, m in entradas if m[1] and not any(c in resultados for c in claves)]
    return {
        "lista_no_cargada": False, "anio": anio, "id_establecimiento": id_est,
        "carga": {k: lista[k] for k in ("id_carga", "archivo", "cargada_en", "total", "invalidas")},
        "conteos": {"continua": len(por_estado["continua"]), "nuevo": len(por_estado["nuevo"]),
                    "se_va": len(por_estado["se_va"]), "desconocido": len(por_estado["desconocido"]),
                    "ya_matriculados_o_renovados": len(ya), "nuevos_pendientes": len(nuevos_pend),
                    "se_va_con_prematricula_abierta": len(se_va_pre), "continua_sin_prematricula": len(continua_sin),
                    "prematriculas_fuera_de_lista": len(fuera)},
        "listas": {"se_va": por_estado["se_va"], "desconocido": por_estado["desconocido"],
                   "nuevos_pendientes": nuevos_pend, "se_va_con_prematricula_abierta": se_va_pre,
                   "continua_sin_prematricula": continua_sin, "prematriculas_fuera_de_lista": fuera},
    }


def resumen_colegio(usuario: dict, anio: int, id_establecimiento=None) -> dict:
    if not roles.puede_ver_resumen_sae(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no puede ver la lista SAE.")
    _rechazar_acotado(usuario)
    id_est = _colegio_efectivo(usuario, id_establecimiento)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        return _resumen_colegio_cur(cur, anio, id_est)
    finally:
        cur.close()
        conn.close()


def resumen_slep(usuario: dict, anio: int) -> dict:
    """Una fila por colegio con lista vigente (solo nivel central)."""
    if not roles.puede_ver_resumen_sae(usuario.get("rol")) or not roles.es_slep(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no puede ver el resumen SAE de todos los colegios.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not all(existe_tabla(cur, t) for t in TABLAS):
            return {"lista_no_cargada": True, "anio": anio, "colegios": []}
        cur.execute(
            "SELECT c.id_establecimiento, e.rbd, e.nombre, c.n_total, c.n_continua, c.n_nuevo, c.n_se_va, c.n_desconocido, "
            "c.creada_en FROM sae_carga c JOIN establecimiento e ON e.id_establecimiento = c.id_establecimiento "
            "WHERE c.anio = %s AND c.estado = 'vigente' ORDER BY e.nombre", (anio,))
        claves = ("id_establecimiento", "rbd", "colegio", "total", "continua", "nuevo", "se_va", "desconocido", "cargada_en")
        return {"lista_no_cargada": False, "anio": anio, "colegios": [dict(zip(claves, f)) for f in cur.fetchall()]}
    finally:
        cur.close()
        conn.close()


def exportar_resumen_xlsx(usuario: dict, anio: int, id_establecimiento=None) -> bytes:
    """Excel del resumen SAE sin contactos; queda en auditoria_exportacion (tipo resumen_sae)."""
    from openpyxl import Workbook
    if roles.es_slep(usuario.get("rol")) and not id_establecimiento:
        datos = resumen_slep(usuario, anio)
        wb = Workbook()
        ws = wb.active
        ws.title = "Colegios"
        ws.append(["RBD", "Colegio", "Total", "Continua", "Nuevo", "Se va", "Estado desconocido", "Cargada"])
        for c in datos["colegios"]:
            ws.append([c["rbd"], c["colegio"], c["total"], c["continua"], c["nuevo"], c["se_va"], c["desconocido"],
                       str(c["cargada_en"] or "")[:19]])
        cantidad, id_reg = len(datos["colegios"]), None
    else:
        datos = resumen_colegio(usuario, anio, id_establecimiento)
        if datos.get("lista_no_cargada"):
            raise HTTPException(status_code=404, detail="La lista SAE de este colegio aun no se ha cargado.")
        wb = Workbook()
        ws = wb.active
        ws.title = "Resumen"
        ws.append(["Concepto", "Cantidad"])
        for k, v in datos["conteos"].items():
            ws.append([k.replace("_", " "), v])
        cantidad = 0
        for nombre, lista in datos["listas"].items():
            h = wb.create_sheet(nombre[:31])
            h.append(["RUN", "Nombre", "Curso"])
            for it in lista:
                h.append([it["run"], it["nombre"], it.get("curso") or ""])
            cantidad += len(lista)
        id_reg = datos["id_establecimiento"]
    buf = io.BytesIO()
    wb.save(buf)
    registrar_exportacion(usuario, "resumen_sae", "xlsx", id_reg, {"anio": anio}, cantidad)
    return buf.getvalue()


# --- Reglas defensivas, excepciones, No renueva y precarga (plan sae-admision, decisiones 2 a 6, 8, 11, 12) ---
TABLA_EXCEPCION = "sae_excepcion"
TIPO_AVISO_SOLICITADA = "sae_excepcion_solicitada"
TIPO_AVISO_RESUELTA = "sae_excepcion_resuelta"
ENLACE_MATRICULAS = "/matriculas"
MARCA_EXCEPCION = "[Excepción SAE]"
MARCA_NO_RENUEVA = "[No renueva - SAE]"
_COLS_RESULTADO = ("run", "nombre", "estado_sae", "estado_original", "cod_tipo_ensenanza", "cod_grado", "grado_texto", "jornada")


def claves_run(run) -> list:
    """Formas en que un mismo RUN o IPE puede estar guardado: normalizado ('12345678-9'), sin guion y, para un IPE con
    digito verificador, el IPE sin DV (asi lo guarda la lista SAE)."""
    s = re.sub(r"[.\s-]", "", str(run or "")).upper()
    if not s:
        return []
    claves = []
    norm = normalizar_rut(run)
    if norm:
        claves.append(norm)
    claves.append(s)
    if len(s) >= 10 and s.startswith("100"):
        claves.append(s[:-1])
    return list(dict.fromkeys(claves))


def _buscar_resultado(cur, anio: int, id_establecimiento: int, claves: list):
    if not claves:
        return None
    cur.execute(
        "SELECT run, nombre, estado_sae, estado_original, cod_tipo_ensenanza, cod_grado, grado_texto, jornada "
        "FROM sae_resultado WHERE anio = %s AND id_establecimiento = %s AND run = ANY(%s) LIMIT 1",
        (anio, id_establecimiento, claves))
    f = cur.fetchone()
    return dict(zip(_COLS_RESULTADO, f)) if f else None


def _previas_estudiante(cur, id_estudiante) -> list:
    """[(id_establecimiento, anio_escolar, estado, estado_renovacion)] de matriculas no anuladas."""
    if id_estudiante is None:
        return []
    cur.execute("SELECT id_establecimiento, anio_escolar, estado, estado_renovacion FROM matricula "
                "WHERE id_estudiante = %s AND COALESCE(estado, '') <> 'Anulada'", (id_estudiante,))
    return cur.fetchall()


def es_del_colegio(previas, anio: int, id_establecimiento: int) -> bool:
    """Decision 3: matricula no anulada en el colegio el anio anterior, o matricula/pre-matricula del anio destino."""
    for p in previas or []:
        if p[0] is not None and int(p[0]) == int(id_establecimiento) and p[1] in (int(anio) - 1, int(anio)):
            return True
    return False


def _tiene_prematricula(previas, anio: int, id_establecimiento: int) -> bool:
    return any(p[0] is not None and int(p[0]) == int(id_establecimiento) and p[1] == int(anio)
               and _es_pre(p[2], p[3]) for p in previas or [])


def _excepcion_abierta(cur, anio, id_establecimiento, claves):
    if not claves or not existe_tabla(cur, TABLA_EXCEPCION):
        return None
    cur.execute(
        "SELECT id, estado, motivo FROM sae_excepcion WHERE anio = %s AND id_establecimiento = %s AND run = ANY(%s) "
        "AND estado IN ('solicitada', 'autorizada') ORDER BY id DESC LIMIT 1", (anio, id_establecimiento, claves))
    f = cur.fetchone()
    return {"id": f[0], "estado": f[1], "motivo": f[2]} if f else None


def evaluar_alumno(cur, anio, id_establecimiento, run=None, cod_tipo=None, cod_grado=None, id_estudiante=None,
                   previas=None, id_matricula=None, validar_nivel=False) -> dict:
    """validar_nivel=True solo en matricula nueva y su vista previa (bloquea si el nivel difiere del SAE).
    Aplica las reglas SAE a un alumno. Sin lista vigente (o sin tabla) devuelve 'permitir' con aviso lista_no_cargada.
    Devuelve rs.evaluar(...) mas lista_cargada, estado_sae, resultado (sin contactos), excepcion y claves."""
    lista = obtener_lista_vigente(cur, anio, id_establecimiento)
    if not lista:
        ev = rs.evaluar(None, False, False)
        ev.update(lista_cargada=False, estado_sae=None, resultado=None, excepcion=None, claves=[])
        return ev
    if id_matricula is not None and (cod_tipo is None or cod_grado is None or id_estudiante is None):
        cur.execute("SELECT id_estudiante, cod_tipo_ensenanza, cod_grado FROM matricula WHERE id_matricula = %s", (id_matricula,))
        f = cur.fetchone()
        if f:
            id_estudiante = id_estudiante if id_estudiante is not None else f[0]
            cod_tipo = cod_tipo if cod_tipo is not None else f[1]
            cod_grado = cod_grado if cod_grado is not None else f[2]
    if run is None and id_estudiante is not None:
        cur.execute("SELECT run_ipe FROM estudiante WHERE id_estudiante = %s", (id_estudiante,))
        f = cur.fetchone()
        run = f[0] if f else None
    claves = claves_run(run)
    if id_estudiante is None and claves:
        cur.execute("SELECT id_estudiante FROM estudiante WHERE run_ipe = ANY(%s) LIMIT 1", (claves,))
        f = cur.fetchone()
        id_estudiante = f[0] if f else None
    res = _buscar_resultado(cur, anio, id_establecimiento, claves)
    if previas is None:
        previas = _previas_estudiante(cur, id_estudiante)
    exc = _excepcion_abierta(cur, anio, id_establecimiento, claves)
    if res and cod_grado is not None and res["cod_grado"] is not None:
        if cod_tipo is not None and res["cod_tipo_ensenanza"] is not None:
            g_sae, g_el = (res["cod_tipo_ensenanza"], res["cod_grado"]), (int(cod_tipo), int(cod_grado))
        else:
            g_sae, g_el = res["cod_grado"], int(cod_grado)
    else:
        g_sae = g_el = None
    ev = rs.evaluar(res["estado_sae"] if res else None, es_del_colegio(previas, anio, id_establecimiento), True,
                    g_sae, g_el, bool(exc and exc["estado"] == "autorizada"),
                    _tiene_prematricula(previas, anio, id_establecimiento), res["estado_original"] if res else None,
                    tipo_sae=res["cod_tipo_ensenanza"] if res else None, grado_sae_num=res["cod_grado"] if res else None,
                    tipo_elegido=cod_tipo, validar_nivel=bool(validar_nivel),
                    anotate_activo=bool(config.ANOTATE_LISTA_ACTIVO), sae_cerrado=config.sae_cerrado())
    ev.update(lista_cargada=True, estado_sae=res["estado_sae"] if res else None, claves=claves, excepcion=exc,
              resultado={k: res[k] for k in ("nombre", "cod_tipo_ensenanza", "cod_grado", "grado_texto", "jornada")} if res else None)
    return ev


def exigir_permiso_matricula(cur, usuario, anio, id_establecimiento, id_estudiante=None, cod_tipo=None, cod_grado=None,
                             previas=None, run=None, id_matricula=None, validar_nivel=False, admite_declaracion=False) -> dict:
    """Llamar dentro de la transaccion de crear matricula o confirmar renovacion. 409 si el SAE no permite matricular
    y no hay excepcion autorizada vigente. Devuelve la evaluacion (para cerrar_tras_matricula)."""
    ev = evaluar_alumno(cur, anio, id_establecimiento, run, cod_tipo, cod_grado, id_estudiante, previas, id_matricula,
                        validar_nivel=validar_nivel)
    if ev["accion"] == rs.ACCION_DECLARAR and ev.get("codigo") == "sae_cerrado" and id_matricula is not None:
        # Confirmar la renovacion de un alumno del colegio que el SAE marco 'se va' y se queda: tras el cierre continua
        # por «Anótate en la lista»; queda nota con el usuario (no hay pantalla de declaracion en la renovacion).
        ev = {**ev, "accion": rs.ACCION_PERMITIR,
              "nota_cierre": f"[Cierre SAE] Figuraba 'se va' en el SAE; continúa en el establecimiento (Anótate en la lista). "
                             f"Confirmado por {(usuario or {}).get('sub') or (usuario or {}).get('id_usuario')}"}
    if ev["accion"] == rs.ACCION_DECLARAR and not admite_declaracion:
        # Solo la matricula nueva admite la declaracion del colegio (steering 27); en otro flujo sigue bloqueado.
        raise HTTPException(status_code=409, detail=rs.MSG_NO_POSTULO)
    if ev["accion"] == rs.ACCION_BLOQUEAR:
        extra = ""
        if ev["excepcion"] and ev["excepcion"]["estado"] == "solicitada":
            extra = " Ya hay una solicitud de excepción pendiente de la Dirección."
        raise HTTPException(status_code=409, detail=ev["mensaje"] + extra)
    return ev


def cerrar_tras_matricula(cur, ev: dict, anio, id_establecimiento, id_matricula) -> None:
    """Tras crear la matricula o confirmar la renovacion: consume la excepcion (un solo uso, queda en observaciones) y
    pone en NULL los contactos del apoderado que el SAE trajo (decision 6a)."""
    if not ev or not ev.get("lista_cargada"):
        return
    if ev.get("nota_cierre"):
        _agregar_observacion(cur, id_matricula, ev["nota_cierre"])
    exc = ev.get("excepcion")
    if exc and ev.get("codigo") == "excepcion_autorizada":
        cur.execute("UPDATE sae_excepcion SET estado = 'usada', id_matricula = %s, usada_en = now() "
                    "WHERE id = %s AND estado = 'autorizada'", (id_matricula, exc["id"]))
        _agregar_observacion(cur, id_matricula, f"{MARCA_EXCEPCION} {exc['motivo']}")
    if ev.get("claves"):
        cur.execute("UPDATE sae_resultado SET apoderado_celular = NULL, apoderado_email = NULL "
                    "WHERE anio = %s AND id_establecimiento = %s AND run = ANY(%s) "
                    "AND (apoderado_celular IS NOT NULL OR apoderado_email IS NOT NULL)",
                    (anio, id_establecimiento, ev["claves"]))


def _agregar_observacion(cur, id_matricula, texto: str) -> None:
    cur.execute("UPDATE matricula SET observaciones = CONCAT(COALESCE(observaciones, ''), "
                "CASE WHEN COALESCE(observaciones, '') = '' THEN '' ELSE ' | ' END, %s) WHERE id_matricula = %s",
                (texto, id_matricula))


def _nombre_actor(usuario: dict) -> str:
    return usuario.get("nombre") or usuario.get("sub") or "Un funcionario"


def _exigir_tablas_excepcion(cur) -> None:
    _exigir_migracion(cur)
    if not existe_tabla(cur, TABLA_EXCEPCION):
        raise HTTPException(status_code=503, detail=f"Lista SAE no disponible: falta aplicar la migracion {MIGRACION}.")


def _id_estudiante_por_run(cur, claves):
    if not claves:
        return None
    cur.execute("SELECT id_estudiante FROM estudiante WHERE run_ipe = ANY(%s) LIMIT 1", (claves,))
    f = cur.fetchone()
    return f[0] if f else None


def _exigir_alumno_en_alcance(cur, usuario: dict, id_estudiante, id_establecimiento) -> None:
    """Un perfil acotado por curso solo pide excepcion para alumnos de sus cursos (403 en otro caso)."""
    alcance = usuario.get("alcance_cursos")
    if alcance is None:
        return
    ok = False
    if id_estudiante is not None:
        cur.execute("SELECT anio_escolar, curso FROM matricula WHERE id_estudiante = %s AND id_establecimiento = %s "
                    "AND COALESCE(estado, '') <> 'Anulada'", (id_estudiante, id_establecimiento))
        ok = any(curso_en_alcance(alcance, a, c) for a, c in cur.fetchall())
    if not ok:
        raise HTTPException(status_code=403, detail="El estudiante no pertenece a sus cursos.")


def crear_excepcion(usuario: dict, run, anio: int, motivo, establecimiento_id=None, nombre_alumno=None,
                    cod_tipo_ensenanza=None, cod_grado=None) -> dict:
    """Director/a y TI autorizan directo; Matriculador y Docente_Jefe solicitan y el Director/a resuelve (decision 5)."""
    rol = usuario.get("rol")
    autoriza = roles.puede_autorizar_excepcion_sae(rol)
    if not autoriza and not roles.puede_solicitar_excepcion_sae(rol):
        raise HTTPException(status_code=403, detail="Su perfil no puede pedir ni autorizar excepciones SAE.")
    motivo = validar_motivo(motivo)
    id_est = _colegio_efectivo(usuario, establecimiento_id)
    run_norm = rs.normalizar_run(run)
    if not run_norm:
        raise HTTPException(status_code=422, detail="El RUN o IPE del estudiante no es válido.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_tablas_excepcion(cur)
        if not obtener_lista_vigente(cur, anio, id_est):
            raise HTTPException(status_code=409, detail="No hay lista SAE cargada para este colegio y año: no se necesita excepción.")
        claves = claves_run(run_norm)
        id_estudiante = _id_estudiante_por_run(cur, claves)
        _exigir_alumno_en_alcance(cur, usuario, id_estudiante, id_est)
        # Con el nivel elegido en el wizard se puede excepcionar tambien el bloqueo por nivel de ensenanza.
        ev = evaluar_alumno(cur, anio, id_est, run=run_norm, cod_tipo=cod_tipo_ensenanza, cod_grado=cod_grado,
                            id_estudiante=id_estudiante, validar_nivel=cod_tipo_ensenanza is not None)
        if ev["excepcion"]:
            raise HTTPException(status_code=409, detail="Ya existe una excepción abierta para este estudiante.")
        if ev["accion"] == rs.ACCION_DECLARAR:
            raise HTTPException(status_code=409, detail="Este estudiante no figura en la lista del SAE, pero no necesita excepci\u00f3n: puede matricularlo con la declaraci\u00f3n de \u00abAn\u00f3tate en la lista\u00bb.")
        if ev["accion"] != rs.ACCION_BLOQUEAR:
            raise HTTPException(status_code=409, detail="Este estudiante no está bloqueado por el SAE: no necesita excepción.")
        res = ev["resultado"]
        run_guardado = (_buscar_resultado(cur, anio, id_est, claves) or {}).get("run") or run_norm
        nombre = ((res or {}).get("nombre") or nombre_alumno or "")[:200] or None
        estado = "autorizada" if autoriza else "solicitada"
        cur.execute(
            "INSERT INTO sae_excepcion (anio, id_establecimiento, run, nombre_alumno, estado_sae, estado, motivo, "
            "id_usuario_solicita, id_usuario_resuelve, resuelta_en) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, CASE WHEN %s THEN now() ELSE NULL END) RETURNING id",
            (anio, id_est, run_guardado, nombre, ev["estado_sae"], estado, motivo, usuario.get("id_usuario"),
             usuario.get("id_usuario") if autoriza else None, autoriza))
        id_exc = cur.fetchone()[0]
        if not autoriza and existe_tabla(cur, aviso_service.TABLA):
            for d in aviso_service.destinatarios_colegio(cur, id_est, [roles.COLEGIO]):
                aviso_service.crear_aviso(
                    cur, d["id_usuario"], TIPO_AVISO_SOLICITADA, "Solicitud de excepción SAE",
                    f"{_nombre_actor(usuario)} solicita matricular a {nombre or 'un estudiante'} aunque el SAE lo bloquea. Motivo: {motivo}",
                    enlace=ENLACE_MATRICULAS)
        conn.commit()
        return {"ok": True, "id": id_exc, "estado": estado}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        if getattr(e, "pgcode", None) == "23505":
            raise HTTPException(status_code=409, detail="Ya existe una excepción abierta para este estudiante.")
        raise
    finally:
        cur.close()
        conn.close()


def listar_excepciones(usuario: dict, anio: int, establecimiento_id=None) -> dict:
    rol = usuario.get("rol")
    if not (roles.puede_autorizar_excepcion_sae(rol) or roles.puede_solicitar_excepcion_sae(rol) or roles.puede_ver_resumen_sae(rol)):
        raise HTTPException(status_code=403, detail="Su perfil no puede ver las excepciones SAE.")
    id_est = _colegio_efectivo(usuario, establecimiento_id)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, TABLA_EXCEPCION):
            return {"lista_no_cargada": True, "excepciones": []}
        sql = ("SELECT x.id, x.run, x.nombre_alumno, x.estado_sae, x.estado, x.motivo, x.motivo_rechazo, x.id_matricula, "
               "x.creada_en, x.resuelta_en, u.nombre FROM sae_excepcion x LEFT JOIN usuario u ON u.id_usuario = x.id_usuario_solicita "
               "WHERE x.anio = %s AND x.id_establecimiento = %s")
        params = [anio, id_est]
        if usuario.get("alcance_cursos") is not None:
            sql += " AND x.id_usuario_solicita = %s"
            params.append(usuario.get("id_usuario"))
        cur.execute(sql + " ORDER BY x.id DESC", tuple(params))
        claves = ("id", "run", "nombre_alumno", "estado_sae", "estado", "motivo", "motivo_rechazo", "id_matricula",
                  "creada_en", "resuelta_en", "solicitante")
        return {"lista_no_cargada": False, "excepciones": [dict(zip(claves, f)) for f in cur.fetchall()]}
    finally:
        cur.close()
        conn.close()


def _resolver(id_excepcion: int, usuario: dict, aprobar: bool, motivo=None) -> dict:
    if not roles.puede_autorizar_excepcion_sae(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a o TI resuelven solicitudes de excepción SAE.")
    if not aprobar:
        motivo = validar_motivo(motivo)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_tablas_excepcion(cur)
        cur.execute("SELECT id, id_establecimiento, estado, id_usuario_solicita, nombre_alumno FROM sae_excepcion "
                    "WHERE id = %s FOR UPDATE", (id_excepcion,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Solicitud de excepción no encontrada.")
        if not _es_ti(usuario):
            propio = usuario.get("id_establecimiento")
            if not propio or int(f[1]) != int(propio):
                raise HTTPException(status_code=403, detail="No tiene permisos sobre otro establecimiento.")
        if f[2] != "solicitada":
            raise HTTPException(status_code=409, detail=f"La solicitud ya fue resuelta ({f[2]}).")
        nuevo = "autorizada" if aprobar else "rechazada"
        cur.execute("UPDATE sae_excepcion SET estado = %s, id_usuario_resuelve = %s, resuelta_en = now(), motivo_rechazo = %s "
                    "WHERE id = %s", (nuevo, usuario.get("id_usuario"), None if aprobar else motivo, id_excepcion))
        if f[3] and f[3] != usuario.get("id_usuario") and existe_tabla(cur, aviso_service.TABLA):
            txt = (f"{_nombre_actor(usuario)} autorizó la excepción SAE para {f[4] or 'el estudiante'}. Ya puede matricularlo."
                   if aprobar else
                   f"{_nombre_actor(usuario)} rechazó la excepción SAE para {f[4] or 'el estudiante'}. Motivo: {motivo}")
            aviso_service.crear_aviso(cur, f[3], TIPO_AVISO_RESUELTA,
                                      "Excepción SAE autorizada" if aprobar else "Excepción SAE rechazada", txt,
                                      enlace=ENLACE_MATRICULAS)
        conn.commit()
        return {"ok": True, "id": id_excepcion, "estado": nuevo}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def aprobar_excepcion(id_excepcion: int, usuario: dict) -> dict:
    return _resolver(id_excepcion, usuario, True)


def rechazar_excepcion(id_excepcion: int, usuario: dict, motivo) -> dict:
    return _resolver(id_excepcion, usuario, False, motivo)


def marcar_no_renueva(id_matricula: int, usuario: dict) -> dict:
    """Decision 11: pre-matricula de un alumno que el SAE marca 'se va' queda 'No renueva'. No cambia 'estado' ni borra."""
    if not roles.puede_autorizar_excepcion_sae(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a o TI marcan una pre-matrícula como «No renueva».")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        cur.execute("SELECT m.id_estudiante, m.id_establecimiento, m.anio_escolar, m.estado_renovacion, e.run_ipe "
                    "FROM matricula m JOIN estudiante e ON e.id_estudiante = m.id_estudiante "
                    "WHERE m.id_matricula = %s", (id_matricula,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        id_estudiante, id_est, anio, renov, run = f
        if not _es_ti(usuario):
            propio = usuario.get("id_establecimiento")
            if not propio or int(id_est) != int(propio):
                raise HTTPException(status_code=403, detail="No tiene permisos sobre matrículas de otro establecimiento.")
        from services.matricula_service import bloquear_estudiante  # import diferido (evita ciclo)
        bloquear_estudiante(cur, id_estudiante)
        cur.execute("SELECT estado_renovacion FROM matricula WHERE id_matricula = %s FOR UPDATE", (id_matricula,))
        renov = cur.fetchone()[0]
        if renov not in ESTADOS_PRE:
            raise HTTPException(status_code=409, detail="Solo una pre-matrícula «Por renovar» o «Pendiente firma» puede marcarse «No renueva».")
        if not obtener_lista_vigente(cur, anio, id_est):
            raise HTTPException(status_code=409, detail="No hay lista SAE cargada para este colegio y año.")
        res = _buscar_resultado(cur, anio, id_est, claves_run(run))
        if not res or res["estado_sae"] != rs.ESTADO_SE_VA:
            raise HTTPException(status_code=409, detail="El SAE no indica que este estudiante se va del establecimiento.")
        cur.execute("UPDATE matricula SET estado_renovacion = 'No renueva' WHERE id_matricula = %s", (id_matricula,))
        _agregar_observacion(cur, id_matricula, f"{MARCA_NO_RENUEVA} Figura «se va» en la lista de resultados SAE {anio}.")
        conn.commit()
        return {"ok": True, "id_matricula": id_matricula, "estado_renovacion": "No renueva"}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def _aviso_edad_alumno(cur, run, anio, cod_tipo, cod_grado):
    """Aviso de edad (solo informativo, nunca bloquea). Cualquier fallo de lectura se ignora: no es parte de la decision."""
    if cod_tipo is None or cod_grado is None:
        return None
    try:
        cur.execute("SELECT fecha_nacimiento FROM estudiante WHERE run_ipe = ANY(%s) LIMIT 1", (claves_run(run),))
        f = cur.fetchone()
        return rne.aviso_edad(f[0], anio, cod_tipo, cod_grado) if f and f[0] else None
    except Exception:
        return None


def _declaracion_admision_info(cur, ev, anio, id_est, run, cod_tipo) -> dict:
    "Bandera y texto de la declaracion de admision (steering 27) para el wizard. Un fallo de lectura no bloquea la evaluacion."
    import reglas_declaracion_admision as rda
    requiere = False
    lista = bool(ev.get("lista_cargada"))
    if lista and ev.get("estado_sae") is None:
        try:
            cur.execute("SELECT id_estudiante FROM estudiante WHERE run_ipe = ANY(%s) LIMIT 1", (claves_run(run),))
            f = cur.fetchone()
            previas = _previas_estudiante(cur, f[0]) if f else []
            requiere = rda.requiere_declaracion(lista, es_del_colegio(previas, anio, id_est), cod_tipo,
                                                ev.get("estado_sae"), config.ANOTATE_LISTA_ACTIVO)
        except Exception:
            requiere = False
    requiere = requiere or ev.get("accion") == rs.ACCION_DECLARAR
    return {"requiere_declaracion_admision": requiere,
            "declaracion_admision": rda.info_declaracion() if requiere else None,
            "anotate_lista_activo": bool(config.ANOTATE_LISTA_ACTIVO), "sae_cerrado": config.sae_cerrado()}


def evaluar_por_rut(usuario: dict, rut, anio: int, establecimiento_id=None, cod_grado=None, cod_tipo=None,
                    validar_nivel=False) -> dict:
    """Decision del SAE para un RUN en el colegio del usuario. Sin contactos. Nunca falla por falta de migracion."""
    id_est = _colegio_efectivo(usuario, establecimiento_id)
    run = rs.normalizar_run(rut)
    if not run:
        raise HTTPException(status_code=422, detail="El RUN o IPE no es válido.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        ev = evaluar_alumno(cur, anio, id_est, run=run, cod_tipo=cod_tipo, cod_grado=cod_grado, validar_nivel=validar_nivel)
        res = ev["resultado"] or {}
        exc = ev["excepcion"]
        return {
            **_declaracion_admision_info(cur, ev, anio, id_est, run, cod_tipo),
            "aviso_edad": _aviso_edad_alumno(cur, run, anio, cod_tipo, cod_grado),
            "lista_cargada": ev["lista_cargada"], "accion": ev["accion"], "codigo": ev["codigo"], "mensaje": ev["mensaje"],
            "avisos": ev["avisos"], "estado_sae": ev["estado_sae"], "nombre_sae": res.get("nombre"),
            "grado_sugerido": {"cod_tipo_ensenanza": res.get("cod_tipo_ensenanza"), "cod_grado": res.get("cod_grado"),
                               "texto": res.get("grado_texto"), "jornada": res.get("jornada")} if res else None,
            "excepcion": {"id": exc["id"], "estado": exc["estado"]} if exc else None,
        }
    finally:
        cur.close()
        conn.close()


_PAT_ANOTATE = "%[Declaración admisión «Anótate en la lista»%"
_PAT_FUERA = "%[Declaración admisión: ingreso fuera del proceso%"
_PAT_PAPEL = "%[Declaración admisión: matrícula registrada en papel%"


def resumen_declaraciones_admision(usuario: dict, anio: int) -> dict:
    "Conteo por colegio y por opcion de las declaraciones de admision del anio (steering 27). Solo nivel central; sin datos personales."
    import reglas_declaracion_admision as rda
    if not (roles.es_slep(usuario.get("rol")) and roles.puede_ver_vista_ejecutiva(usuario.get("rol"))):
        raise HTTPException(status_code=403, detail="Su perfil no puede ver el resumen de declaraciones de admisión.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # La opcion se cuenta por la marca (sin version: cuentan v1 y v2); excluye matriculas anuladas.
        cur.execute(
            "SELECT e.id_establecimiento, e.rbd, e.nombre, "
            "COUNT(*) FILTER (WHERE m.observaciones ILIKE %s), COUNT(*) FILTER (WHERE m.observaciones ILIKE %s), "
            "COUNT(*) FILTER (WHERE m.observaciones ILIKE %s) "
            "FROM matricula m JOIN establecimiento e ON e.id_establecimiento = m.id_establecimiento "
            "WHERE m.anio_escolar = %s AND COALESCE(m.estado, '') <> 'Anulada' "
            "AND (m.observaciones ILIKE %s OR m.observaciones ILIKE %s OR m.observaciones ILIKE %s) "
            "GROUP BY e.id_establecimiento, e.rbd, e.nombre ORDER BY e.nombre",
            (_PAT_ANOTATE, _PAT_FUERA, _PAT_PAPEL, anio, _PAT_ANOTATE, _PAT_FUERA, _PAT_PAPEL))
        colegios = [{"id_establecimiento": f[0], "rbd": f[1], "colegio": f[2], "anotate_lista": f[3],
                     "fuera_proceso": f[4], "registro_papel": f[5], "total": f[3] + f[4] + f[5]} for f in cur.fetchall()]
        return {"anio": anio, "version": rda.VERSION, "anotate_lista_activo": bool(config.ANOTATE_LISTA_ACTIVO),
                "colegios": colegios,
                "total_anotate_lista": sum(c["anotate_lista"] for c in colegios),
                "total_fuera_proceso": sum(c["fuera_proceso"] for c in colegios),
                "total_registro_papel": sum(c["registro_papel"] for c in colegios), "sae_cerrado": config.sae_cerrado()}
    finally:
        cur.close()
        conn.close()


def precarga(usuario: dict, rut, anio: int, establecimiento_id=None) -> dict:
    """Datos del SAE para precargar el alta de un alumno 'nuevo' (decisiones 6 y 8). Unica salida de los contactos.
    Si el alumno ya existe en el RGM no se devuelven nombres ni apoderado (no se sobrescribe a nadie)."""
    if not roles.puede_escribir(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no puede matricular.")
    _rechazar_acotado(usuario)
    id_est = _colegio_efectivo(usuario, establecimiento_id)
    run = rs.normalizar_run(rut)
    if not run:
        raise HTTPException(status_code=422, detail="El RUN o IPE no es válido.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not obtener_lista_vigente(cur, anio, id_est):
            return {"lista_no_cargada": True, "aplica": False}
        claves = claves_run(run)
        cur.execute(
            "SELECT run, nombre, estado_sae, cod_tipo_ensenanza, cod_grado, grado_texto, jornada, apoderado_nombre, "
            "apoderado_celular, apoderado_email FROM sae_resultado "
            "WHERE anio = %s AND id_establecimiento = %s AND run = ANY(%s) LIMIT 1", (anio, id_est, claves))
        f = cur.fetchone()
        if not f or f[2] != rs.ESTADO_NUEVO:
            return {"lista_no_cargada": False, "aplica": False, "estado_sae": f[2] if f else None}
        existe = _id_estudiante_por_run(cur, claves) is not None
        salida = {"lista_no_cargada": False, "aplica": True, "estado_sae": f[2], "ya_existe_en_rgm": existe,
                  "nombre_completo": f[1],
                  "grado": {"cod_tipo_ensenanza": f[3], "cod_grado": f[4], "texto": f[5], "jornada": f[6]}}
        if not existe:
            salida["nombre_sugerido"] = rs.dividir_nombre_sugerido(f[1])
            salida["apoderado"] = {"nombre_completo": f[7], "nombre_sugerido": rs.dividir_nombre_sugerido(f[7]),
                                   "celular": f[8], "email": f[9]}
            salida["origen"] = "sugerido desde SAE"
        return salida
    finally:
        cur.close()
        conn.close()
