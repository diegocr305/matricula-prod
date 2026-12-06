# services/solicitud_acceso_service.py
"""Solicitudes de acceso del Director/a a UATP (steering 20).
El Director/a (Colegio) pide agregar personas a su equipo; UATP o TI aprueban (se crea el acceso con las mismas
validaciones de «Usuarios y perfiles») o rechazan con motivo. El colegio y el solicitante salen siempre del JWT.
Sin la migracion la escritura responde 503 nombrando el script y la lectura devuelve vacio (no_disponible)."""
import json
from fastapi import HTTPException
import roles
from database import get_db_connection
from reglas_solicitud_acceso import validar_motivo, validar_personas, validar_rol_aprobacion
from services import admin_usuarios_service as usuarios
from services import aviso_service
from services.modulo_academico import existe_tabla

TABLA = "acceso_solicitud"
MIGRACION = "apply_solicitud_acceso_migration.py"
ENLACE_BANDEJA = "/usuarios?pestana=solicitudes"
ENLACE_DIRECTOR = "/solicitar-acceso"
ESTADOS = ("pendiente", "aprobada", "rechazada", "cancelada")
_ROLES_CENTRALES_SQL = ["admin_slep", "slep", "admin", "uatp"]


def _503() -> HTTPException:
    return HTTPException(status_code=503, detail=f"Solicitudes de acceso no disponibles: falta aplicar la migración {MIGRACION}.")


def _exigir_director(usuario: dict) -> int:
    """403 si no es Director/a (Colegio) o no tiene colegio. Devuelve el id del colegio del JWT."""
    if not roles.puede_solicitar_acceso_equipo(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Solo el Director/a puede solicitar accesos para su equipo.")
    if usuario.get("alcance_cursos") is not None:
        raise HTTPException(status_code=403, detail="Su perfil está limitado a sus cursos y no puede solicitar accesos.")
    id_est = usuario.get("id_establecimiento")
    if not id_est:
        raise HTTPException(status_code=403, detail="Su usuario no tiene un establecimiento asignado.")
    return int(id_est)


def _despachar(tareas, background_tasks) -> None:
    """Programa los correos (nunca bloquean ni lanzan)."""
    for fn, args in tareas:
        if background_tasks is not None:
            background_tasks.add_task(fn, *args)
        else:
            fn(*args)


def _con_conexion(operacion):
    """Ejecuta operacion(cur) en una transaccion; commit si termina bien, rollback si falla."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        resultado = operacion(cur)
        conn.commit()
        return resultado
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:  # error de BD: no se filtra el detalle al cliente
        conn.rollback()
        print(f"[SOLICITUD-ACCESO] Error: {e}")
        raise HTTPException(status_code=500, detail="No se pudo completar la operación.")
    finally:
        cur.close()
        conn.close()


def _colegio(cur, id_est):
    cur.execute("SELECT nombre, rbd FROM establecimiento WHERE id_establecimiento = %s", (id_est,))
    fila = cur.fetchone()
    return (fila[0], fila[1]) if fila else ("", "")


def _nombre_actor(usuario: dict) -> str:
    return usuario.get("nombre") or usuario.get("sub") or "Un funcionario"


def _destinatarios_centrales(cur) -> list:
    cur.execute("SELECT id_usuario, rol FROM usuario WHERE activo = true AND lower(rol) = ANY(%s)", (_ROLES_CENTRALES_SQL,))
    return [f[0] for f in cur.fetchall() if roles.canonico(f[1]) in (roles.ADMIN_SLEP, roles.UATP)]


def _correos_de(cur, ids) -> list:
    ids = sorted({int(i) for i in ids if i})
    if not ids:
        return []
    cur.execute("SELECT email_institucional FROM usuario WHERE id_usuario = ANY(%s)", (ids,))
    return [f[0] for f in cur.fetchall() if f[0]]


def _item(f) -> dict:
    cursos = f[7]
    if isinstance(cursos, str):
        cursos = json.loads(cursos or "[]")
    return {
        "id": f[0], "id_establecimiento": f[1], "nombre": f[2], "correo": f[3], "funcion": f[4], "rol_solicitado": f[5],
        "estado": f[6], "cursos": cursos or [], "observacion": f[8], "rol_aprobado": f[9], "motivo_resolucion": f[10],
        "creado_en": f[11].isoformat() if f[11] else None, "resuelto_en": f[12].isoformat() if f[12] else None,
    }


_COLUMNAS = ("s.id, s.id_establecimiento, s.nombre, s.correo, s.funcion, s.rol_solicitado, s.estado, s.cursos, "
             "s.observacion, s.rol_aprobado, s.motivo_resolucion, s.creado_en, s.resuelto_en")


# ---------------------------------------------------------------------------
# Director/a
# ---------------------------------------------------------------------------
def crear_solicitudes(usuario: dict, personas, background_tasks=None) -> dict:
    id_est = _exigir_director(usuario)
    validadas = validar_personas(personas)

    def _op(cur):
        if not existe_tabla(cur, TABLA):
            raise _503()
        for p in validadas:
            cur.execute("SELECT rol FROM usuario WHERE lower(email_institucional) = %s", (p["correo"],))
            fila_usuario = cur.fetchone()
            usuarios.validar_correo_no_es_slep(fila_usuario[0] if fila_usuario else None)
            cur.execute("SELECT 1 FROM acceso_establecimiento WHERE lower(correo) = %s AND id_establecimiento = %s", (p["correo"], id_est))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail=f"{p['correo']} ya tiene acceso a su establecimiento.")
            cur.execute("SELECT 1 FROM acceso_solicitud WHERE lower(correo) = %s AND id_establecimiento = %s AND estado = 'pendiente'",
                        (p["correo"], id_est))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail=f"Ya hay una solicitud pendiente para {p['correo']}.")
            if p["cursos"]:
                anios = {c["anio"] for c in p["cursos"]}
                usuarios.resolver_cursos(p["cursos"], usuarios._cursos_existentes(cur, id_est, anios))
        ids = []
        for p in validadas:
            cur.execute(
                "INSERT INTO acceso_solicitud (id_establecimiento, id_solicitante, nombre, correo, funcion, rol_solicitado, cursos, observacion) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s) RETURNING id",
                (id_est, usuario.get("id_usuario"), p["nombre"], p["correo"], p["funcion"], p["rol"], json.dumps(p["cursos"]), p["observacion"]),
            )
            ids.append(cur.fetchone()[0])
        if existe_tabla(cur, aviso_service.TABLA):
            nombre, rbd = _colegio(cur, id_est)
            n = len(ids)
            mensaje = (f"{_nombre_actor(usuario)} solicita acceso para {n} {'persona' if n == 1 else 'personas'} "
                       f"del establecimiento {rbd} {nombre}. Revise la bandeja de solicitudes.")
            for id_dest in _destinatarios_centrales(cur):
                aviso_service.crear_aviso(cur, id_dest, "solicitud_acceso_nueva", "Nueva solicitud de acceso", mensaje, enlace=ENLACE_BANDEJA)
        return {"ok": True, "ids": ids, "creadas": len(ids)}

    return _con_conexion(_op)


def listar_mias(usuario: dict) -> dict:
    id_est = _exigir_director(usuario)

    def _op(cur):
        if not existe_tabla(cur, TABLA):
            return {"items": [], "no_disponible": True}
        cur.execute(f"SELECT {_COLUMNAS} FROM acceso_solicitud s WHERE s.id_establecimiento = %s ORDER BY s.creado_en DESC LIMIT 100", (id_est,))
        return {"items": [_item(f) for f in cur.fetchall()], "no_disponible": False}

    return _con_conexion(_op)


def cursos_del_colegio(usuario: dict, anio: int) -> list:
    id_est = _exigir_director(usuario)
    return usuarios.listar_cursos(id_est, int(anio))


def cancelar(usuario: dict, id_solicitud: int) -> dict:
    id_est = _exigir_director(usuario)

    def _op(cur):
        if not existe_tabla(cur, TABLA):
            raise _503()
        cur.execute("SELECT id_establecimiento, id_solicitante, estado FROM acceso_solicitud WHERE id = %s FOR UPDATE", (id_solicitud,))
        fila = cur.fetchone()
        if not fila or int(fila[0]) != id_est:
            raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
        if fila[1] != usuario.get("id_usuario"):
            raise HTTPException(status_code=403, detail="Solo quien hizo la solicitud puede cancelarla.")
        if fila[2] != "pendiente":
            raise HTTPException(status_code=409, detail="La solicitud ya fue resuelta.")
        cur.execute("UPDATE acceso_solicitud SET estado = 'cancelada', resuelto_en = now(), id_resuelto_por = %s WHERE id = %s",
                    (usuario.get("id_usuario"), id_solicitud))
        return {"ok": True, "id": id_solicitud, "estado": "cancelada"}

    return _con_conexion(_op)


# ---------------------------------------------------------------------------
# UATP / TI
# ---------------------------------------------------------------------------
def listar_bandeja(estado=None, id_establecimiento=None, page=1, page_size=50) -> dict:
    page, page_size = max(int(page), 1), min(max(int(page_size), 1), 200)
    if estado and estado not in ESTADOS:
        raise HTTPException(status_code=422, detail="Estado no válido.")
    condiciones, params = [], []
    if estado:
        condiciones.append("s.estado = %s")
        params.append(estado)
    if id_establecimiento is not None:
        condiciones.append("s.id_establecimiento = %s")
        params.append(int(id_establecimiento))
    where = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""

    def _op(cur):
        if not existe_tabla(cur, TABLA):
            return {"items": [], "total": 0, "page": page, "page_size": page_size, "no_disponible": True}
        cur.execute(f"SELECT count(*) FROM acceso_solicitud s {where}", params)
        total = cur.fetchone()[0]
        cur.execute(
            f"SELECT {_COLUMNAS}, e.nombre, e.rbd, u.email_institucional FROM acceso_solicitud s "
            "LEFT JOIN establecimiento e ON e.id_establecimiento = s.id_establecimiento "
            "LEFT JOIN usuario u ON u.id_usuario = s.id_solicitante "
            f"{where} ORDER BY (s.estado = 'pendiente') DESC, s.creado_en DESC LIMIT %s OFFSET %s",
            params + [page_size, (page - 1) * page_size],
        )
        items = []
        for f in cur.fetchall():
            d = _item(f)
            d.update({"establecimiento": f[13], "rbd": f[14], "solicitante": f[15]})
            items.append(d)
        return {"items": items, "total": total, "page": page, "page_size": page_size, "no_disponible": False}

    return _con_conexion(_op)


def _bloquear_pendiente(cur, id_solicitud):
    """Lee la solicitud con FOR UPDATE: 404 si no existe, 409 si ya no esta pendiente."""
    if not existe_tabla(cur, TABLA):
        raise _503()
    cur.execute(
        "SELECT id_establecimiento, id_solicitante, nombre, correo, rol_solicitado, cursos, estado FROM acceso_solicitud WHERE id = %s FOR UPDATE",
        (id_solicitud,),
    )
    fila = cur.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    if fila[6] != "pendiente":
        raise HTTPException(status_code=409, detail="La solicitud ya fue resuelta.")
    return fila


def _avisar_resultado(cur, fila, id_solicitud, resultado, motivo, rol=None):
    """Aviso interno al Director/a solicitante y tarea de correo (sin RUN)."""
    nombre_colegio, rbd = _colegio(cur, fila[0])
    if resultado == "aprobada":
        titulo = "Solicitud de acceso aprobada"
        mensaje = f"El equipo de accesos aprobó el acceso de {fila[2]} ({fila[3]}) con el perfil {rol}."
    else:
        titulo = "Solicitud de acceso rechazada"
        mensaje = f"El equipo de accesos rechazó el acceso de {fila[2]} ({fila[3]}). Motivo: {motivo}"
    if existe_tabla(cur, aviso_service.TABLA):
        aviso_service.crear_aviso(cur, fila[1], "solicitud_acceso_resuelta", titulo, mensaje, enlace=ENLACE_DIRECTOR)
    from services.email_service import enviar_aviso_resultado_solicitud_acceso
    return (enviar_aviso_resultado_solicitud_acceso, (_correos_de(cur, [fila[1]]), fila[2], fila[3], f"{rbd} {nombre_colegio}".strip(), resultado, motivo))


def aprobar(actor: dict, id_solicitud: int, rol_override=None, background_tasks=None) -> dict:
    """Crea el acceso con crear_acceso (dominio, correo SLEP 409, ya tiene acceso 409, cursos 422) y marca la solicitud.
    Si crear_acceso falla la solicitud sigue pendiente y el error llega a quien aprueba."""
    rol_forzado = validar_rol_aprobacion(rol_override)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        fila = _bloquear_pendiente(cur, id_solicitud)
        rol = rol_forzado or roles.canonico(fila[4])
        cursos = fila[5]
        if isinstance(cursos, str):
            cursos = json.loads(cursos or "[]")
        cursos = cursos if roles.acepta_alcance_curso(rol) else []
        creado = usuarios.crear_acceso(actor, {"correo": fila[3], "id_establecimiento": fila[0], "rol": rol, "cursos": cursos}, cur=cur)
        cur.execute(
            "UPDATE acceso_solicitud SET estado = 'aprobada', rol_aprobado = %s, id_resuelto_por = %s, resuelto_en = now(), id_acceso = %s WHERE id = %s",
            (rol, actor.get("id_usuario"), creado.get("id"), id_solicitud),
        )
        tarea = _avisar_resultado(cur, fila, id_solicitud, "aprobada", None, rol)
        conn.commit()
        usuarios.invalidar_cache(fila[3], fila[0])
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        print(f"[SOLICITUD-ACCESO] Error al aprobar: {e}")
        raise HTTPException(status_code=500, detail="No se pudo completar la operación.")
    finally:
        cur.close()
        conn.close()
    _despachar([tarea], background_tasks)
    return {"ok": True, "id": id_solicitud, "estado": "aprobada", "rol": rol, "id_acceso": creado.get("id")}


def rechazar(actor: dict, id_solicitud: int, motivo, background_tasks=None) -> dict:
    motivo = validar_motivo(motivo)

    def _op(cur):
        fila = _bloquear_pendiente(cur, id_solicitud)
        cur.execute(
            "UPDATE acceso_solicitud SET estado = 'rechazada', motivo_resolucion = %s, id_resuelto_por = %s, resuelto_en = now() WHERE id = %s",
            (motivo, actor.get("id_usuario"), id_solicitud),
        )
        return _avisar_resultado(cur, fila, id_solicitud, "rechazada", motivo)

    tarea = _con_conexion(_op)
    _despachar([tarea], background_tasks)
    return {"ok": True, "id": id_solicitud, "estado": "rechazada"}
