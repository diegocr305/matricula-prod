"""Administración de accesos (módulo «Usuarios y perfiles»).

- Accesos de colegio (tabla acceso_establecimiento + acceso_curso): TI (admin_slep) y UATP.
- Usuarios de nivel central (tabla usuario): solo TI.

Las reglas de validación son funciones puras (sin BD) para poder probarlas. Todas las
consultas usan parámetros %s. El actor sale siempre de la sesión (JWT), nunca del cuerpo.
Cada cambio invalida el caché de alcance (alcance_cursos.invalidar_cache) para que surta
efecto de inmediato. Si la migración de acceso_curso aún no se aplicó, la API de cursos
responde 503 con un mensaje claro.
"""
import os
import re
from typing import Iterable, Optional

from fastapi import HTTPException

import roles
from alcance_cursos import clave_curso, etiqueta_curso, invalidar_cache
from database import get_db_connection

DOMINIO_CORREO = (os.getenv("GOOGLE_HOSTED_DOMAIN") or "slepvalparaiso.cl").strip().lower().lstrip("@")
_RE_CORREO = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")


# ---------------------------------------------------------------------------
# Reglas puras
# ---------------------------------------------------------------------------
def normalizar_correo(correo) -> str:
    """Minúsculas, dominio institucional obligatorio. 422 si no cumple."""
    texto = str(correo or "").strip().lower()
    if not _RE_CORREO.match(texto) or not texto.endswith("@" + DOMINIO_CORREO):
        raise HTTPException(status_code=422, detail=f"El correo debe ser institucional (@{DOMINIO_CORREO}).")
    return texto


def validar_rol_colegio(actor_rol, rol) -> str:
    """Rol canónico de colegio que el actor puede asignar. 422 si no existe, 403 si no le corresponde."""
    canonico = roles.canonico(rol)
    if canonico is None:
        raise HTTPException(status_code=422, detail="Rol no reconocido.")
    if canonico not in roles.ROLES_COLEGIO_ASIGNABLES:
        # admin_slep, UATP y Visualizador_SLEP no son accesos de colegio.
        if canonico in roles.roles_asignables_por(actor_rol):
            raise HTTPException(status_code=422, detail="Ese rol es de nivel central: se gestiona en «Usuarios SLEP».")
        raise HTTPException(status_code=403, detail="Su perfil no puede asignar ese rol.")
    if canonico not in roles.roles_asignables_por(actor_rol):
        raise HTTPException(status_code=403, detail="Su perfil no puede asignar ese rol.")
    return canonico


def validar_rol_slep(actor_rol, rol) -> str:
    """Solo TI asigna roles de nivel central."""
    if not roles.puede_gestionar_usuarios_slep(actor_rol):
        raise HTTPException(status_code=403, detail="Esta acción es exclusiva de Informática.")
    canonico = roles.canonico(rol)
    if canonico not in roles.ROLES_SLEP_ASIGNABLES:
        raise HTTPException(status_code=422, detail="El rol debe ser admin_slep, UATP, Visualizador_SLEP, Planificacion_SLEP o Admision_SLEP.")
    return canonico


def validar_cursos_para_rol(rol_canonico, cursos: Optional[Iterable], exigir_si_docente: bool = True) -> None:
    """Docente_Jefe exige al menos un curso; solo Matriculador y Docente_Jefe aceptan cursos."""
    cursos = list(cursos or [])
    if cursos and not roles.acepta_alcance_curso(rol_canonico):
        raise HTTPException(
            status_code=422,
            detail="Solo los perfiles Matriculador y Profesor jefe pueden limitarse a cursos.",
        )
    if exigir_si_docente and rol_canonico == roles.DOCENTE_JEFE and not cursos:
        raise HTTPException(status_code=422, detail="El profesor jefe debe tener al menos un curso asignado.")


def resolver_cursos(solicitados: Iterable, existentes: Iterable) -> list:
    """Cruza los cursos pedidos [{anio, curso}] con los existentes en matricula [(anio, curso, cod_tipo)].
    Devuelve [(anio, clave, etiqueta, cod_tipo)] sin duplicados; 422 si alguno no existe."""
    indice = {}
    for anio, curso, cod_tipo in existentes:
        indice.setdefault((int(anio), clave_curso(curso)), (etiqueta_curso(curso), cod_tipo))
    resultado, vistos = [], set()
    for c in solicitados:
        anio, texto = int(c["anio"]), c["curso"]
        clave = clave_curso(texto)
        if not clave:
            raise HTTPException(status_code=422, detail="Hay un curso vacío en la solicitud.")
        if (anio, clave) not in indice:
            raise HTTPException(
                status_code=422,
                detail=f"El curso «{texto}» no existe en ese establecimiento para el año {anio}.",
            )
        if (anio, clave) in vistos:
            continue
        vistos.add((anio, clave))
        etiqueta, cod_tipo = indice[(anio, clave)]
        resultado.append((anio, clave, etiqueta, cod_tipo))
    return resultado


def deduplicar_cursos(filas: Iterable) -> list:
    """[(curso, cod_tipo)] -> [{clave, etiqueta, cod_tipo_ensenanza}] sin duplicados por clave, ordenados."""
    salida = {}
    for curso, cod_tipo in filas:
        clave = clave_curso(curso)
        if clave and clave not in salida:
            salida[clave] = {"clave": clave, "etiqueta": etiqueta_curso(curso), "cod_tipo_ensenanza": cod_tipo}
    return sorted(salida.values(), key=lambda c: c["etiqueta"])


def validar_no_autoedicion(actor_correo, correo_objetivo, *, cambia_rol=False, desactiva=False) -> None:
    """Nadie se desactiva a sí mismo ni cambia su propio rol (409)."""
    if str(actor_correo or "").lower() != str(correo_objetivo or "").lower():
        return
    if desactiva:
        raise HTTPException(status_code=409, detail="No puede desactivar su propio acceso.")
    if cambia_rol:
        raise HTTPException(status_code=409, detail="No puede cambiar su propio rol.")


def validar_no_ultimo_admin(roles_otros_activos: Iterable) -> None:
    """409 si, tras el cambio, no quedaría ningún admin_slep activo."""
    if not any(roles.canonico(r) == roles.ADMIN_SLEP for r in roles_otros_activos):
        raise HTTPException(status_code=409, detail="Debe quedar al menos un administrador SLEP (TI) activo.")


def validar_correo_no_es_slep(rol_existente) -> None:
    """Un correo con rol de nivel central no puede agregarse como acceso de colegio (409)."""
    if rol_existente is not None and roles.es_slep(rol_existente):
        raise HTTPException(
            status_code=409,
            detail="Ese correo ya tiene un perfil de nivel central (SLEP); no puede agregarse como acceso de colegio.",
        )


def campos_cambiados(antes, despues) -> list:
    """Nombres de campos distintos entre dos filas de auditoría (dicts o None)."""
    a, d = antes or {}, despues or {}
    return sorted(k for k in set(a) | set(d) if a.get(k) != d.get(k))


# ---------------------------------------------------------------------------
# Utilidades de BD
# ---------------------------------------------------------------------------
def _tabla_cursos_existe(cur) -> bool:
    cur.execute("SELECT to_regclass('acceso_curso') IS NOT NULL")
    return bool(cur.fetchone()[0])


def _exigir_tabla_cursos(cur) -> None:
    if not _tabla_cursos_existe(cur):
        raise HTTPException(
            status_code=503,
            detail="La asignación por curso aún no está disponible: falta aplicar la migración de acceso_curso.",
        )


def _cursos_existentes(cur, id_establecimiento, anios: Iterable) -> list:
    anios = sorted({int(a) for a in anios})
    if not anios:
        return []
    cur.execute(
        "SELECT DISTINCT anio_escolar, curso, cod_tipo_ensenanza FROM matricula "
        "WHERE id_establecimiento = %s AND anio_escolar = ANY(%s) AND curso IS NOT NULL AND estado <> 'Anulada'",
        (id_establecimiento, anios),
    )
    return [(r[0], r[1], r[2]) for r in cur.fetchall()] + _cursos_oferta(cur, id_establecimiento, anios)


def _cursos_oferta(cur, id_establecimiento, anios: Iterable) -> list:
    """Cursos de la estructura del anio (oferta educativa): permiten pedir el acceso de un Profesor jefe antes de que
    existan matriculas del anio (proceso anual). Sin la tabla devuelve vacio."""
    from services.modulo_academico import existe_tabla
    if not existe_tabla(cur, "oferta_educativa"):
        return []
    cur.execute(
        "SELECT anio, curso_etiqueta, cod_tipo_ensenanza FROM oferta_educativa "
        "WHERE id_establecimiento = %s AND anio = ANY(%s) AND curso_etiqueta IS NOT NULL",
        (id_establecimiento, sorted({int(a) for a in anios})),
    )
    return [(r[0], r[1], r[2]) for r in cur.fetchall()]


def _reemplazar_cursos(cur, id_acceso, id_establecimiento, cursos, anios_vaciar=()) -> None:
    """Borra e inserta las filas de los años enviados (los demás años no se tocan)."""
    anios = {int(c["anio"]) for c in cursos} | {int(a) for a in anios_vaciar}
    if not anios:
        return
    _exigir_tabla_cursos(cur)
    resueltos = resolver_cursos(cursos, _cursos_existentes(cur, id_establecimiento, anios)) if cursos else []
    cur.execute("DELETE FROM acceso_curso WHERE id_acceso = %s AND anio_escolar = ANY(%s)", (id_acceso, sorted(anios)))
    for anio, clave, etiqueta, cod_tipo in resueltos:
        cur.execute(
            "INSERT INTO acceso_curso (id_acceso, anio_escolar, curso_clave, curso_etiqueta, cod_tipo_ensenanza) "
            "VALUES (%s, %s, %s, %s, %s)",
            (id_acceso, anio, clave, etiqueta, cod_tipo),
        )


def _total_cursos(cur, id_acceso) -> int:
    if not _tabla_cursos_existe(cur):
        return 0
    cur.execute("SELECT count(*) FROM acceso_curso WHERE id_acceso = %s", (id_acceso,))
    return cur.fetchone()[0]


def _cursos_por_acceso(cur, ids: list) -> dict:
    if not ids or not _tabla_cursos_existe(cur):
        return {}
    cur.execute(
        "SELECT id_acceso, anio_escolar, curso_etiqueta FROM acceso_curso "
        "WHERE id_acceso = ANY(%s) ORDER BY anio_escolar, curso_etiqueta",
        (ids,),
    )
    salida = {}
    for id_acceso, anio, etiqueta in cur.fetchall():
        salida.setdefault(id_acceso, []).append({"anio": anio, "curso": etiqueta})
    return salida


def _fila_acceso(cur, id_acceso):
    cur.execute(
        "SELECT id, correo, id_establecimiento, rol, es_principal, activo FROM acceso_establecimiento WHERE id = %s",
        (id_acceso,),
    )
    fila = cur.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail="Acceso no encontrado.")
    return {"id": fila[0], "correo": fila[1], "id_establecimiento": fila[2], "rol": fila[3],
            "es_principal": fila[4], "activo": fila[5]}


def _con_conexion(operacion):
    """Ejecuta operacion(cur) en una transacción; commit si termina bien, rollback si falla."""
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
        print(f"[ADMIN-USUARIOS] Error: {e}")
        raise HTTPException(status_code=500, detail="No se pudo completar la operación.")
    finally:
        cur.close()
        conn.close()


def _desactivar_usuario_sin_accesos(cur, correo) -> None:
    """Deja usuario.activo=false solo si el correo no conserva ningún acceso de colegio activo."""
    cur.execute("SELECT count(*) FROM acceso_establecimiento WHERE lower(correo) = %s AND activo = true", (correo.lower(),))
    if cur.fetchone()[0] == 0:
        cur.execute(
            "UPDATE usuario SET activo = false WHERE lower(email_institucional) = %s AND lower(rol) NOT IN "
            "('admin_slep','slep','admin','uatp','visualizador_slep','visualizador','planificacion_slep','planificacion slep','planificación slep','admision_slep','admision slep','admisión slep')",
            (correo.lower(),),
        )


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------
def obtener_catalogo(actor: dict) -> dict:
    from services.matricula_service import info_anios_matricula  # import diferido (módulo pesado)
    rol = actor.get("rol")

    def _op(cur):
        cur.execute("SELECT id_establecimiento, rbd, nombre FROM establecimiento ORDER BY nombre")
        return [{"id_establecimiento": r[0], "rbd": r[1], "nombre": r[2]} for r in cur.fetchall()]

    colegios = _con_conexion(_op)
    asignables = roles.roles_asignables_por(rol)
    return {
        "roles_asignables": [{"rol": r, "descripcion": roles.descripcion_rol(r),
                              "acepta_cursos": roles.acepta_alcance_curso(r),
                              "exige_cursos": r == roles.DOCENTE_JEFE} for r in asignables],
        "roles_colegio": [r for r in asignables if r in roles.ROLES_COLEGIO_ASIGNABLES],
        "roles_slep": [r for r in asignables if r in roles.ROLES_SLEP_ASIGNABLES],
        "perfiles": [{"rol": d["canonico"], "descripcion": roles.descripcion_rol(d["canonico"]),
                      "alcance": d["alcance"], "escribe": d["escribe"], "pestanas": sorted(d["pestanas"])}
                     for d in roles.ROLES.values()],
        "colegios": colegios,
        "anios": info_anios_matricula(),
        "puede_gestionar_slep": roles.puede_gestionar_usuarios_slep(rol),
        "dominio_correo": DOMINIO_CORREO,
    }


# ---------------------------------------------------------------------------
# Accesos de colegio
# ---------------------------------------------------------------------------
def listar_accesos(id_establecimiento=None, rol=None, activo=None, q=None, page=1, page_size=50) -> dict:
    page, page_size = max(int(page), 1), min(max(int(page_size), 1), 200)
    condiciones, params = [], []
    if id_establecimiento is not None:
        condiciones.append("a.id_establecimiento = %s")
        params.append(id_establecimiento)
    if rol:
        canonico = roles.canonico(rol)
        condiciones.append("lower(a.rol) = %s")
        params.append((canonico or str(rol)).lower())
    if activo is not None:
        condiciones.append("a.activo = %s")
        params.append(activo)
    if q:
        condiciones.append("a.correo ILIKE %s")
        params.append(f"%{q.strip()}%")
    where = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""

    def _op(cur):
        cur.execute(f"SELECT count(*) FROM acceso_establecimiento a {where}", params)
        total = cur.fetchone()[0]
        cur.execute(
            f"""SELECT a.id, a.correo, a.id_establecimiento, e.nombre, e.rbd, a.rol, a.es_principal, a.activo,
                       s.ultimo_ingreso
                FROM acceso_establecimiento a
                LEFT JOIN establecimiento e ON e.id_establecimiento = a.id_establecimiento
                LEFT JOIN usuario_seguridad s ON lower(s.correo) = lower(a.correo)
                {where}
                ORDER BY e.nombre NULLS LAST, a.correo
                LIMIT %s OFFSET %s""",
            params + [page_size, (page - 1) * page_size],
        )
        filas = cur.fetchall()
        cursos = _cursos_por_acceso(cur, [f[0] for f in filas])
        items = [{
            "id": f[0], "correo": f[1], "id_establecimiento": f[2], "establecimiento": f[3], "rbd": f[4],
            "rol": roles.canonico(f[5]) or f[5], "es_principal": bool(f[6]), "activo": bool(f[7]),
            "ultimo_ingreso": f[8].isoformat() if f[8] else None, "cursos": cursos.get(f[0], []),
        } for f in filas]
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    return _con_conexion(_op)


def crear_acceso(actor: dict, datos: dict, cur=None) -> dict:
    """Con cur externo se ejecuta en la transaccion del llamador (sin commit); quien llama invalida la cache."""
    correo = normalizar_correo(datos.get("correo"))
    rol = validar_rol_colegio(actor.get("rol"), datos.get("rol"))
    cursos = datos.get("cursos") or []
    validar_cursos_para_rol(rol, cursos)
    id_est = datos["id_establecimiento"]

    def _op(cur):
        cur.execute("SELECT 1 FROM establecimiento WHERE id_establecimiento = %s", (id_est,))
        if not cur.fetchone():
            raise HTTPException(status_code=422, detail="El establecimiento no existe.")
        cur.execute("SELECT rol FROM usuario WHERE lower(email_institucional) = %s", (correo,))
        fila_usuario = cur.fetchone()
        validar_correo_no_es_slep(fila_usuario[0] if fila_usuario else None)
        cur.execute(
            "SELECT 1 FROM acceso_establecimiento WHERE lower(correo) = %s AND id_establecimiento = %s",
            (correo, id_est),
        )
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Ese correo ya tiene acceso a este establecimiento; edítelo.")
        cur.execute(
            "INSERT INTO acceso_establecimiento (correo, id_establecimiento, rol, es_principal, activo) "
            "VALUES (%s, %s, %s, %s, true) RETURNING id",
            (correo, id_est, rol, bool(datos.get("es_principal", False))),
        )
        id_acceso = cur.fetchone()[0]
        if cursos:
            _reemplazar_cursos(cur, id_acceso, id_est, cursos)
        return {"id": id_acceso, "correo": correo, "rol": rol, "id_establecimiento": id_est}

    if cur is not None:
        return _op(cur)
    resultado = _con_conexion(_op)
    invalidar_cache(correo, id_est)
    return resultado


def actualizar_acceso(actor: dict, id_acceso: int, datos: dict) -> dict:
    actor_correo = actor.get("sub")

    def _op(cur):
        acceso = _fila_acceso(cur, id_acceso)
        rol_actual = roles.canonico(acceso["rol"]) or acceso["rol"]
        rol_nuevo = rol_actual
        if datos.get("rol") is not None:
            rol_nuevo = validar_rol_colegio(actor.get("rol"), datos["rol"])
        validar_no_autoedicion(actor_correo, acceso["correo"], cambia_rol=rol_nuevo != rol_actual)
        cursos = datos.get("cursos")
        anios_vaciar = datos.get("anios_vaciar") or []
        validar_cursos_para_rol(rol_nuevo, cursos, exigir_si_docente=False)
        if anios_vaciar and not roles.acepta_alcance_curso(rol_nuevo):
            raise HTTPException(status_code=422, detail="Este perfil no se limita por cursos.")
        sets, params = [], []
        if rol_nuevo != rol_actual:
            sets.append("rol = %s")
            params.append(rol_nuevo)
        if datos.get("es_principal") is not None:
            sets.append("es_principal = %s")
            params.append(bool(datos["es_principal"]))
        if sets:
            cur.execute(f"UPDATE acceso_establecimiento SET {', '.join(sets)} WHERE id = %s", params + [id_acceso])
        if rol_nuevo != rol_actual and not roles.acepta_alcance_curso(rol_nuevo) and _tabla_cursos_existe(cur):
            cur.execute("DELETE FROM acceso_curso WHERE id_acceso = %s", (id_acceso,))  # el nuevo perfil no se acota por curso
        tenia_cursos = _total_cursos(cur, id_acceso) > 0 if (anios_vaciar and rol_nuevo == rol_actual) else False
        if cursos or anios_vaciar:
            _reemplazar_cursos(cur, id_acceso, acceso["id_establecimiento"], cursos or [], anios_vaciar)
        if tenia_cursos and _total_cursos(cur, id_acceso) == 0:
            # quitar todos los cursos ampliaría el acceso a todo el colegio: no se permite en silencio
            raise HTTPException(status_code=422, detail="Quitar todos los cursos dejaría el acceso abierto a todo el colegio. Cambie el perfil o desactive el acceso.")
        if rol_nuevo == roles.DOCENTE_JEFE and _total_cursos(cur, id_acceso) == 0:
            raise HTTPException(status_code=422, detail="El profesor jefe debe tener al menos un curso asignado.")
        return {"id": id_acceso, "correo": acceso["correo"], "rol": rol_nuevo,
                "id_establecimiento": acceso["id_establecimiento"]}

    resultado = _con_conexion(_op)
    invalidar_cache(resultado["correo"], resultado["id_establecimiento"])
    return resultado


def cambiar_estado_acceso(actor: dict, id_acceso: int, activo: bool) -> dict:
    def _op(cur):
        acceso = _fila_acceso(cur, id_acceso)
        rol = roles.canonico(acceso["rol"])
        if rol not in roles.ROLES_COLEGIO_ASIGNABLES or rol not in roles.roles_asignables_por(actor.get("rol")):
            raise HTTPException(status_code=403, detail="Su perfil no puede modificar ese acceso.")
        validar_no_autoedicion(actor.get("sub"), acceso["correo"], desactiva=not activo)
        cur.execute("UPDATE acceso_establecimiento SET activo = %s WHERE id = %s", (bool(activo), id_acceso))
        if not activo:
            _desactivar_usuario_sin_accesos(cur, acceso["correo"])
        return {"id": id_acceso, "activo": bool(activo), "correo": acceso["correo"],
                "id_establecimiento": acceso["id_establecimiento"]}

    resultado = _con_conexion(_op)
    invalidar_cache(resultado["correo"], resultado["id_establecimiento"])
    return resultado


def listar_cursos(id_establecimiento: int, anio: int) -> list:
    def _op(cur):
        cur.execute(
            "SELECT DISTINCT curso, cod_tipo_ensenanza FROM matricula "
            "WHERE id_establecimiento = %s AND anio_escolar = %s AND curso IS NOT NULL AND estado <> 'Anulada'",
            (id_establecimiento, anio),
        )
        filas = list(cur.fetchall()) + [(c[1], c[2]) for c in _cursos_oferta(cur, id_establecimiento, [anio])]
        return deduplicar_cursos(filas)

    return _con_conexion(_op)


def obtener_cursos_alcance(usuario: dict) -> dict:
    """Cursos permitidos del propio usuario ({'cursos': None} = todo el colegio)."""
    if usuario.get("alcance_cursos") is None:
        return {"cursos": None}
    correo, id_est = str(usuario.get("sub") or "").lower(), usuario.get("id_establecimiento")

    def _op(cur):
        if not _tabla_cursos_existe(cur):
            return []
        cur.execute(
            "SELECT c.anio_escolar, c.curso_etiqueta FROM acceso_curso c "
            "JOIN acceso_establecimiento a ON a.id = c.id_acceso "
            "WHERE lower(a.correo) = %s AND a.id_establecimiento = %s ORDER BY c.anio_escolar, c.curso_etiqueta",
            (correo, id_est),
        )
        return [{"anio": r[0], "curso": r[1]} for r in cur.fetchall()]

    return {"cursos": _con_conexion(_op)}


# ---------------------------------------------------------------------------
# Usuarios de nivel central (solo TI)
# ---------------------------------------------------------------------------
def _usuario_dict(f) -> dict:
    return {"id_usuario": f[0], "correo": f[1], "nombre": f[2], "rol": roles.canonico(f[3]) or f[3],
            "activo": bool(f[4]), "ultimo_ingreso": f[5].isoformat() if f[5] else None}


def listar_usuarios_slep(q=None) -> list:
    def _op(cur):
        cur.execute(
            """SELECT u.id_usuario, u.email_institucional, u.nombre, u.rol, u.activo, s.ultimo_ingreso
               FROM usuario u LEFT JOIN usuario_seguridad s ON lower(s.correo) = lower(u.email_institucional)
               ORDER BY u.nombre, u.email_institucional"""
        )
        return [_usuario_dict(f) for f in cur.fetchall() if roles.es_slep(f[3])]

    usuarios = _con_conexion(_op)
    if q:
        texto = q.strip().lower()
        usuarios = [u for u in usuarios if texto in (u["correo"] or "").lower() or texto in (u["nombre"] or "").lower()]
    return usuarios


def _admins_activos_otros(cur, id_usuario) -> list:
    cur.execute("SELECT rol FROM usuario WHERE activo = true AND id_usuario <> %s", (id_usuario,))
    return [r[0] for r in cur.fetchall()]


def crear_usuario_slep(actor: dict, datos: dict) -> dict:
    rol = validar_rol_slep(actor.get("rol"), datos.get("rol"))
    correo = normalizar_correo(datos.get("correo"))
    nombre = str(datos.get("nombre") or "").strip()
    if len(nombre) < 3:
        raise HTTPException(status_code=422, detail="Indique el nombre de la persona.")

    def _op(cur):
        cur.execute("SELECT 1 FROM usuario WHERE lower(email_institucional) = %s", (correo,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Ya existe un usuario con ese correo.")
        cur.execute("SELECT 1 FROM acceso_establecimiento WHERE lower(correo) = %s AND activo = true", (correo,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Ese correo tiene un acceso de colegio activo; desactívelo primero.")
        cur.execute(
            "INSERT INTO usuario (email_institucional, nombre, rol, id_establecimiento, activo) "
            "VALUES (%s, %s, %s, NULL, true) RETURNING id_usuario",
            (correo, nombre, rol),
        )
        return {"id_usuario": cur.fetchone()[0], "correo": correo, "nombre": nombre, "rol": rol, "activo": True}

    return _con_conexion(_op)


def _usuario_slep(cur, id_usuario):
    cur.execute("SELECT id_usuario, email_institucional, nombre, rol, activo FROM usuario WHERE id_usuario = %s", (id_usuario,))
    fila = cur.fetchone()
    if not fila or not roles.es_slep(fila[3]):
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    return fila


def actualizar_usuario_slep(actor: dict, id_usuario: int, datos: dict) -> dict:
    if not roles.puede_gestionar_usuarios_slep(actor.get("rol")):
        raise HTTPException(status_code=403, detail="Esta acción es exclusiva de Informática.")

    def _op(cur):
        fila = _usuario_slep(cur, id_usuario)
        rol_actual = roles.canonico(fila[3])
        rol_nuevo = validar_rol_slep(actor.get("rol"), datos["rol"]) if datos.get("rol") is not None else rol_actual
        validar_no_autoedicion(actor.get("sub"), fila[1], cambia_rol=rol_nuevo != rol_actual)
        if rol_actual == roles.ADMIN_SLEP and rol_nuevo != roles.ADMIN_SLEP and fila[4]:
            validar_no_ultimo_admin(_admins_activos_otros(cur, id_usuario))
        nombre = fila[2]
        if datos.get("nombre") is not None:
            nombre = str(datos["nombre"]).strip()
            if len(nombre) < 3:
                raise HTTPException(status_code=422, detail="Indique el nombre de la persona.")
        cur.execute("UPDATE usuario SET rol = %s, nombre = %s WHERE id_usuario = %s", (rol_nuevo, nombre, id_usuario))
        return {"id_usuario": id_usuario, "correo": fila[1], "nombre": nombre, "rol": rol_nuevo, "activo": bool(fila[4])}

    return _con_conexion(_op)


def cambiar_estado_usuario_slep(actor: dict, id_usuario: int, activo: bool) -> dict:
    if not roles.puede_gestionar_usuarios_slep(actor.get("rol")):
        raise HTTPException(status_code=403, detail="Esta acción es exclusiva de Informática.")

    def _op(cur):
        fila = _usuario_slep(cur, id_usuario)
        validar_no_autoedicion(actor.get("sub"), fila[1], desactiva=not activo)
        if not activo and fila[4] and roles.canonico(fila[3]) == roles.ADMIN_SLEP:
            validar_no_ultimo_admin(_admins_activos_otros(cur, id_usuario))
        cur.execute("UPDATE usuario SET activo = %s WHERE id_usuario = %s", (bool(activo), id_usuario))
        return {"id_usuario": id_usuario, "activo": bool(activo)}

    return _con_conexion(_op)


# ---------------------------------------------------------------------------
# Historial (desde auditoria_registro, alimentada por los triggers de la migración)
# ---------------------------------------------------------------------------
_CAMPOS_VISIBLES = {"rol", "activo", "es_principal", "id_establecimiento", "curso_etiqueta", "anio_escolar"}


def obtener_historial(correo: str, limite: int = 50) -> list:
    correo = str(correo or "").strip().lower()
    if not correo:
        raise HTTPException(status_code=422, detail="Indique el correo.")
    limite = min(max(int(limite), 1), 200)

    def _op(cur):
        cur.execute("SELECT to_regclass('auditoria_registro') IS NOT NULL")
        if not cur.fetchone()[0]:
            return []
        cur.execute("SELECT id FROM acceso_establecimiento WHERE lower(correo) = %s", (correo,))
        ids = [str(r[0]) for r in cur.fetchall()]
        cur.execute(
            """SELECT fecha, tabla, accion, antes, despues, correo
               FROM auditoria_registro
               WHERE (tabla = 'acceso_establecimiento'
                      AND (lower(coalesce(despues->>'correo', antes->>'correo', '')) = %s))
                  OR (tabla = 'acceso_curso' AND coalesce(despues->>'id_acceso', antes->>'id_acceso') = ANY(%s))
                  OR (tabla = 'usuario' AND lower(coalesce(despues->>'email_institucional', antes->>'email_institucional', '')) = %s)
               ORDER BY fecha DESC LIMIT %s""",
            (correo, ids, correo, limite),
        )
        eventos = []
        for fecha, tabla, accion, antes, despues, actor in cur.fetchall():
            campos = campos_cambiados(antes, despues)
            if tabla == "usuario":
                campos = [c for c in campos if c != "password_hash"]
            fuente = despues or antes or {}
            detalle = {k: fuente[k] for k in campos if k in _CAMPOS_VISIBLES and k in fuente} if tabla != "usuario" else {}
            eventos.append({"fecha": fecha.isoformat() if fecha else None, "tabla": tabla, "accion": accion,
                            "actor": actor, "campos": campos, "detalle": detalle})
        return eventos

    return _con_conexion(_op)
