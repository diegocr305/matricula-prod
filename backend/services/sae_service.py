"""Lista de resultados SAE: carga con reemplazo y bitacora, lista vigente, resumen y exportacion (steering 27).
Los contactos del apoderado viven solo en sae_resultado y nunca se listan ni se exportan.
Sin la migracion: las lecturas responden 'lista no cargada' y las escrituras 503 nombrando el script."""
import hashlib
import io

from fastapi import HTTPException

import reglas_sae as rs
import roles
from database import get_db_connection
from services import sae_parser
from services.auditoria_exportacion_service import registrar_exportacion
from services.modulo_academico import existe_tabla
from services.utils import normalizar_rut

MIGRACION = "apply_sae_admision_migration.py"
TABLAS = ("sae_carga", "sae_resultado")
MAX_BYTES = 2 * 1024 * 1024
ESTADOS_PRE = ("Por renovar", "Pendiente firma")


def _es_ti(usuario: dict) -> bool:
    return roles.canonico(usuario.get("rol")) == roles.ADMIN_SLEP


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
    return id_carga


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
    parsed = sae_parser.leer_lista_sae(contenido, nombre_archivo)
    anio_final = parsed["anio"] or (int(anio) if anio else None)
    if not anio_final:
        raise HTTPException(status_code=422, detail="No se pudo leer el anio del nombre del archivo. Indique el anio o no renombre el archivo.")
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
    for run_ipe, nombres, ap, estado, renov in cur.fetchall():
        mats[normalizar_rut(run_ipe)] = (f"{nombres or ''} {ap or ''}".strip(), _es_pre(estado, renov))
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
    fuera = [_item(run, m[0]) for run, m in mats.items() if m[1] and run not in resultados]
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
