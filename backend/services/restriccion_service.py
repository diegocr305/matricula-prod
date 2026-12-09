# services/restriccion_service.py
"""Restricciones de personas sobre un estudiante (orden judicial, medida de protección).
Tabla restriccion_persona (migración apply_restriccion_persona_migration.py). El actor sale siempre del JWT.
Permisos (roles.py): ve el personal del colegio del alumno, TI y Admisión SLEP; registra, edita la vigencia y revoca el
Director/a (de un colegio donde el alumno tiene matrícula vigente), TI y Admisión SLEP.
Un perfil sin permiso recibe 403; un alumno que no existe o que no es de su colegio o curso recibe 404 uniforme
(«Estudiante no encontrado.»), así no se revela si el alumno tiene restricciones.
Cada consulta del detalle o del documento queda en restriccion_persona_acceso (tabla propia: auditoria_exportacion
registra exportaciones masivas y no guarda el alumno consultado). Sin la migración: 503 al escribir y lista vacía al leer."""
import logging
import uuid
from datetime import date

import psycopg2
from fastapi import HTTPException

import reglas_restriccion as reglas
import roles
from alcance_cursos import estudiante_en_alcance
from database import get_db_connection
from services import storage_service
from services.modulo_academico import existe_tabla

logger = logging.getLogger("restricciones")
MIGRACION = "apply_restriccion_persona_migration.py"
TABLA = "restriccion_persona"
TABLA_ACCESO = "restriccion_persona_acceso"
NO_ENCONTRADO = "Estudiante no encontrado."
RESTRICCION_NO_ENCONTRADA = "Restricción no encontrada."

_NORM_SQL = "REPLACE(REPLACE(REPLACE(UPPER({c}), '.', ''), '-', ''), ' ', '')"


def _hoy() -> date:
    return date.today()


def _tablas_ok(cur) -> bool:
    return existe_tabla(cur, TABLA) and existe_tabla(cur, TABLA_ACCESO)


def _exigir_migracion(cur) -> None:
    if not _tablas_ok(cur):
        raise HTTPException(status_code=503, detail=f"Restricciones de personas no disponibles: falta aplicar la migración {MIGRACION}.")


def _exigir_rol(usuario: dict, gestionar: bool) -> None:
    ok = roles.puede_gestionar_restricciones(usuario.get("rol")) if gestionar else roles.puede_ver_restricciones(usuario.get("rol"))
    if not ok:
        raise HTTPException(status_code=403, detail="Su perfil no tiene permisos sobre las restricciones de personas.")


def _es_central(usuario: dict) -> bool:
    return roles.opera_en_cualquier_colegio(usuario.get("rol"))


def _estudiante_por_rut(cur, rut: str):
    """(id_estudiante, run_ipe) o None. Compara sin puntos, guiones ni espacios."""
    clave = reglas.sin_puntuacion(rut)
    if not clave:
        return None
    cur.execute(
        f"SELECT id_estudiante, run_ipe FROM estudiante WHERE {_NORM_SQL.format(c='run_ipe')} = %s ORDER BY id_estudiante LIMIT 1",
        (clave,),
    )
    return cur.fetchone()


def _matriculas(cur, id_estudiante: int) -> list:
    cur.execute(
        "SELECT id_establecimiento, anio_escolar, curso, estado FROM matricula WHERE id_estudiante = %s",
        (id_estudiante,),
    )
    return cur.fetchall()


def _autorizar(usuario: dict, matriculas: list, gestionar: bool) -> None:
    """404 uniforme si el alumno no es del colegio del usuario (matrícula visible o vigente según la acción) o está fuera de
    su alcance por curso. TI y Admisión SLEP operan sobre cualquier alumno."""
    if _es_central(usuario):
        return
    id_est = usuario.get("id_establecimiento")
    if not id_est:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    anio_actual = _hoy().year
    prueba = reglas.matricula_vigente if gestionar else reglas.matricula_visible
    propias = [(m[0], m[1], m[2]) for m in matriculas
               if int(m[0]) == int(id_est) and prueba(m[3], m[1], anio_actual)]
    if not propias:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    if not estudiante_en_alcance(propias, usuario.get("alcance_cursos"), id_est):
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)


def _registrar_acceso(cur, usuario: dict, id_estudiante: int, id_restriccion, accion: str, cantidad: int) -> None:
    cur.execute(
        "INSERT INTO restriccion_persona_acceso (id_estudiante, id_restriccion, id_usuario, correo_usuario, rol_usuario, "
        "id_establecimiento, accion, cantidad) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (id_estudiante, id_restriccion, usuario.get("id_usuario"), usuario.get("sub"), usuario.get("rol"),
         usuario.get("id_establecimiento"), accion, cantidad),
    )


def _colegio_del_registro(usuario: dict, matriculas: list) -> int:
    """Colegio que registra: el del usuario; TI y Admisión SLEP usan el de la matrícula más reciente no anulada del alumno."""
    if not _es_central(usuario):
        return int(usuario["id_establecimiento"])
    candidatas = sorted((m for m in matriculas if str(m[3]) != "Anulada"), key=lambda m: int(m[1] or 0), reverse=True)
    if not candidatas:
        raise HTTPException(status_code=422, detail="El estudiante no tiene matrícula vigente en ningún colegio.")
    return int(candidatas[0][0])


def _fila_a_dict(f, hoy: date, id_est_usuario, incluir_revocacion: bool) -> dict:
    d = {
        "id": f[0], "tipo": f[1], "tipo_etiqueta": reglas.ETIQUETAS_TIPO.get(f[1], f[1]),
        "run_persona": f[2], "nombre_persona": f[3], "descripcion": f[4], "tiene_documento": bool(f[5]),
        "vigente_desde": f[6].isoformat() if f[6] else None, "vigente_hasta": f[7].isoformat() if f[7] else None,
        "id_establecimiento": f[8], "de_otro_colegio": bool(id_est_usuario) and int(f[8]) != int(id_est_usuario),
        "creada_en": f[9].isoformat() if f[9] else None, "estado": f[10],
        "estado_efectivo": reglas.estado_efectivo(f[10], f[6], f[7], hoy),
    }
    if incluir_revocacion:
        d["revocada_en"] = f[11].isoformat() if f[11] else None
        d["motivo_revocacion"] = f[12]
    return d


_SELECT = ("SELECT id, tipo, run_persona, nombre_persona, descripcion, documento_ruta, vigente_desde, vigente_hasta, "
           "id_establecimiento, creada_en, estado, revocada_en, motivo_revocacion FROM restriccion_persona")


# ----------------------------- lectura ---------------------------------------
def listar_estudiante(rut: str, usuario: dict, historial: bool = False) -> dict:
    """Restricciones del estudiante (por defecto solo las que rigen hoy). Registra el acceso si devuelve alguna."""
    _exigir_rol(usuario, gestionar=False)
    puede_gestionar = roles.puede_gestionar_restricciones(usuario.get("rol"))
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not _tablas_ok(cur):
            return {"restricciones": [], "no_disponible": True, "puede_gestionar": puede_gestionar}
        est = _estudiante_por_rut(cur, rut)
        if not est:
            raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
        _autorizar(usuario, _matriculas(cur, est[0]), gestionar=False)
        cur.execute(_SELECT + " WHERE id_estudiante = %s ORDER BY creada_en DESC, id DESC", (est[0],))
        hoy = _hoy()
        filas = [_fila_a_dict(f, hoy, usuario.get("id_establecimiento"), True) for f in cur.fetchall()]
        if not historial:
            filas = [f for f in filas if f["estado_efectivo"] == "vigente"]
        if filas:
            _registrar_acceso(cur, usuario, est[0], None, "ver_detalle", len(filas))
        conn.commit()
        return {"restricciones": filas, "no_disponible": False, "puede_gestionar": puede_gestionar}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def marcas(ruts, usuario: dict) -> dict:
    """RUN (sin puntuación) de los estudiantes de la lista que tienen una restricción vigente hoy y que el usuario puede ver.
    Solo una marca (sin persona ni descripción): por eso no se registra como consulta del detalle."""
    _exigir_rol(usuario, gestionar=False)
    claves = reglas.lista_ruts(ruts)
    if not claves:
        return {"ruts": []}
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not _tablas_ok(cur):
            return {"ruts": []}
        hoy = _hoy()
        cur.execute(
            f"SELECT DISTINCT e.id_estudiante, {_NORM_SQL.format(c='e.run_ipe')} FROM restriccion_persona r "
            "JOIN estudiante e ON e.id_estudiante = r.id_estudiante "
            "WHERE r.estado = 'vigente' AND r.vigente_desde <= %s AND (r.vigente_hasta IS NULL OR r.vigente_hasta >= %s) "
            f"AND {_NORM_SQL.format(c='e.run_ipe')} = ANY(%s)",
            (hoy, hoy, claves),
        )
        candidatos = cur.fetchall()
        visibles = []
        for id_est, clave in candidatos:
            try:
                _autorizar(usuario, _matriculas(cur, id_est), gestionar=False)
                visibles.append(clave)
            except HTTPException:
                continue
        return {"ruts": sorted(set(visibles))}
    finally:
        cur.close()
        conn.close()


def obtener_documento(id_restriccion: int, usuario: dict):
    """(bytes, content_type, nombre) del respaldo. Registra el acceso."""
    _exigir_rol(usuario, gestionar=False)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        cur.execute("SELECT id_estudiante, documento_ruta FROM restriccion_persona WHERE id = %s", (id_restriccion,))
        fila = cur.fetchone()
        if not fila:
            raise HTTPException(status_code=404, detail=RESTRICCION_NO_ENCONTRADA)
        try:
            _autorizar(usuario, _matriculas(cur, fila[0]), gestionar=False)
        except HTTPException:
            raise HTTPException(status_code=404, detail=RESTRICCION_NO_ENCONTRADA)
        if not fila[1]:
            raise HTTPException(status_code=404, detail="La restricción no tiene documento de respaldo.")
        _registrar_acceso(cur, usuario, fila[0], id_restriccion, "ver_documento", 1)
        conn.commit()
        ruta = fila[1]
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    try:
        return storage_service.obtener_archivo_bytes(ruta)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="El documento no está disponible en el almacenamiento.")


# ----------------------------- escritura -------------------------------------
def _guardar_archivo(id_estudiante: int, contenido: bytes, nombre: str) -> str:
    ext = reglas.extension_respaldo(nombre)
    storage_service.validar_tamano_archivo(contenido, nombre or "respaldo")
    clave = f"restricciones/rest_{id_estudiante}_{uuid.uuid4().hex[:10]}{ext}"
    storage_service.guardar_archivo(contenido, clave, content_type=reglas.CONTENT_TYPES[ext])
    return clave


def _borrar_archivo(clave) -> None:
    if not clave:
        return
    try:
        storage_service.eliminar_archivo(clave)
    except Exception:
        logger.warning("No se pudo borrar el archivo huérfano de una restricción.")


def crear(rut_estudiante: str, run_persona: str, nombre_persona: str, tipo: str, descripcion: str,
          vigente_desde, vigente_hasta, contenido: bytes, nombre_archivo, usuario: dict) -> dict:
    _exigir_rol(usuario, gestionar=True)
    run = reglas.validar_run_persona(run_persona)
    nombre = reglas.validar_nombre_persona(nombre_persona)
    tipo = reglas.validar_tipo(tipo)
    descripcion = reglas.validar_descripcion(descripcion)
    desde, hasta = reglas.validar_vigencia(vigente_desde, vigente_hasta, _hoy())
    if contenido:
        reglas.extension_respaldo(nombre_archivo)
        storage_service.validar_tamano_archivo(contenido, nombre_archivo or "respaldo")
    conn = get_db_connection()
    cur = conn.cursor()
    clave = None
    try:
        _exigir_migracion(cur)
        est = _estudiante_por_rut(cur, rut_estudiante)
        if not est:
            raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
        matriculas = _matriculas(cur, est[0])
        _autorizar(usuario, matriculas, gestionar=True)
        if reglas.coincide_persona(run, est[1]):
            raise HTTPException(status_code=422, detail="La persona restringida no puede ser el propio estudiante.")
        id_colegio = _colegio_del_registro(usuario, matriculas)
        if contenido:
            clave = _guardar_archivo(est[0], contenido, nombre_archivo)
        try:
            cur.execute(
                "INSERT INTO restriccion_persona (id_estudiante, run_persona, nombre_persona, tipo, descripcion, documento_ruta, "
                "vigente_desde, vigente_hasta, id_establecimiento, creada_por) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "RETURNING id",
                (est[0], run, nombre, tipo, descripcion, clave, desde, hasta, id_colegio, usuario.get("id_usuario")),
            )
        except psycopg2.errors.UniqueViolation:
            raise HTTPException(status_code=409, detail="Ya existe una restricción vigente de ese tipo para esa persona. Edite su vigencia o revóquela primero.")
        nuevo_id = cur.fetchone()[0]
        conn.commit()
        return {"ok": True, "id": nuevo_id, "tiene_documento": bool(clave)}
    except Exception:
        conn.rollback()
        _borrar_archivo(clave)
        raise
    finally:
        cur.close()
        conn.close()


def _cargar_para_gestionar(cur, id_restriccion: int, usuario: dict):
    """Fila bloqueada de la restricción tras comprobar que el usuario puede gestionarla (404 uniforme si no)."""
    cur.execute("SELECT id_estudiante, estado, documento_ruta, vigente_desde FROM restriccion_persona WHERE id = %s FOR UPDATE",
                (id_restriccion,))
    fila = cur.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail=RESTRICCION_NO_ENCONTRADA)
    try:
        _autorizar(usuario, _matriculas(cur, fila[0]), gestionar=True)
    except HTTPException:
        raise HTTPException(status_code=404, detail=RESTRICCION_NO_ENCONTRADA)
    if fila[1] != "vigente":
        raise HTTPException(status_code=409, detail="La restricción ya fue revocada.")
    return fila


def editar_vigencia(id_restriccion: int, vigente_desde, vigente_hasta, usuario: dict) -> dict:
    _exigir_rol(usuario, gestionar=True)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        fila = _cargar_para_gestionar(cur, id_restriccion, usuario)
        desde = reglas.a_fecha(vigente_desde) or fila[3]
        desde, hasta = reglas.validar_vigencia(desde, vigente_hasta, _hoy())
        cur.execute("UPDATE restriccion_persona SET vigente_desde = %s, vigente_hasta = %s WHERE id = %s", (desde, hasta, id_restriccion))
        conn.commit()
        return {"ok": True, "id": id_restriccion}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def adjuntar_documento(id_restriccion: int, contenido: bytes, nombre_archivo, usuario: dict) -> dict:
    _exigir_rol(usuario, gestionar=True)
    if not contenido:
        raise HTTPException(status_code=422, detail="Adjunte el documento de respaldo (PDF, JPG o PNG).")
    reglas.extension_respaldo(nombre_archivo)
    storage_service.validar_tamano_archivo(contenido, nombre_archivo or "respaldo")
    conn = get_db_connection()
    cur = conn.cursor()
    clave = None
    try:
        _exigir_migracion(cur)
        fila = _cargar_para_gestionar(cur, id_restriccion, usuario)
        clave = _guardar_archivo(fila[0], contenido, nombre_archivo)
        cur.execute("UPDATE restriccion_persona SET documento_ruta = %s WHERE id = %s", (clave, id_restriccion))
        conn.commit()
        return {"ok": True, "id": id_restriccion, "tiene_documento": True}
    except Exception:
        conn.rollback()
        _borrar_archivo(clave)
        raise
    finally:
        cur.close()
        conn.close()


def revocar(id_restriccion: int, motivo: str, usuario: dict) -> dict:
    _exigir_rol(usuario, gestionar=True)
    motivo = reglas.validar_motivo(motivo)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        _cargar_para_gestionar(cur, id_restriccion, usuario)
        cur.execute(
            "UPDATE restriccion_persona SET estado = 'revocada', revocada_por = %s, revocada_en = now(), motivo_revocacion = %s WHERE id = %s",
            (usuario.get("id_usuario"), motivo, id_restriccion),
        )
        conn.commit()
        return {"ok": True, "id": id_restriccion, "estado": "revocada"}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
