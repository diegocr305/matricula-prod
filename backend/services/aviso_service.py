# services/aviso_service.py
"""Avisos internos por usuario (campana del sistema, steering 26).
Un usuario solo ve y marca sus propios avisos. Sin la tabla (migración no aplicada) listar y contar devuelven vacío
y marcar responde 503 nombrando el script."""
from fastapi import HTTPException
import roles
from database import get_db_connection
from services.modulo_academico import existe_tabla

TABLA = "aviso_usuario"
MIGRACION = "apply_anulacion_matricula_migration.py"
LIMITE_LISTA = 50


def _503():
    return HTTPException(status_code=503, detail=f"Avisos no disponibles: falta aplicar la migración {MIGRACION}.")


def crear_aviso(cur, id_usuario, tipo, titulo, mensaje, id_matricula=None, enlace=None) -> None:
    """Inserta un aviso con el cursor de quien llama (misma transacción). No hace nada sin destinatario."""
    if not id_usuario:
        return
    cur.execute(
        "INSERT INTO aviso_usuario (id_usuario, tipo, titulo, mensaje, id_matricula, enlace) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (int(id_usuario), tipo, titulo[:200], mensaje, id_matricula, enlace),
    )


_COLUMNA_RESUELTO_OK = set()
def tiene_columna_resuelto(cur) -> bool:
    """True si aviso_usuario tiene resuelto_en y la tabla existe (apply_aviso_resuelto_migration.py). Solo cachea el positivo."""
    if "resuelto_en" in _COLUMNA_RESUELTO_OK:
        return True
    if not existe_tabla(cur, TABLA):
        return False
    cur.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = 'matriculas' "
                "AND table_name = 'aviso_usuario' AND column_name = 'resuelto_en'")
    if cur.fetchone():
        _COLUMNA_RESUELTO_OK.add("resuelto_en")
        return True
    return False
def abrir_aviso_unico(cur, id_usuario, tipo, titulo, mensaje, enlace) -> bool:
    """Aviso de paso o alerta sin duplicados: el indice unico parcial (usuario, tipo, enlace) abierto lo impide. Devuelve
    True si se creo. Sin la columna resuelto_en (migracion pendiente) no hace nada: asi nunca se acumulan duplicados."""
    if not id_usuario or not tiene_columna_resuelto(cur):
        return False
    cur.execute(
        "INSERT INTO aviso_usuario (id_usuario, tipo, titulo, mensaje, enlace) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT DO NOTHING",
        (int(id_usuario), tipo, titulo[:200], mensaje, enlace))
    return cur.rowcount > 0
def resolver_avisos(cur, sufijo_enlace: str, enlaces_vigentes) -> int:
    """Marca como resueltos (y leidos) los avisos de pasos y alertas del colegio y anio dados (enlace termina en
    sufijo_enlace) cuyo enlace ya no esta entre los vigentes. Devuelve cuantos resolvio."""
    if not tiene_columna_resuelto(cur):
        return 0
    cur.execute(
        "UPDATE aviso_usuario SET resuelto_en = now(), leido_en = COALESCE(leido_en, now()) "
        "WHERE resuelto_en IS NULL AND (tipo LIKE 'proceso_anual_paso%%' OR tipo LIKE 'proceso_anual_alerta%%') "
        "AND enlace LIKE %s AND NOT (enlace = ANY(%s))",
        ("%" + sufijo_enlace, list(enlaces_vigentes or [])))
    return max(cur.rowcount, 0)
def destinatarios_colegio(cur, id_establecimiento, roles_destino) -> list:
    """Usuarios activos del colegio cuyo rol (el de acceso_establecimiento manda sobre el de usuario) está en roles_destino.
    Devuelve [{'id_usuario', 'correo', 'rol'}]."""
    permitidos = {roles.canonico(r) for r in roles_destino}
    cur.execute(
        "SELECT u.id_usuario, u.email_institucional, COALESCE(a.rol, u.rol) "
        "FROM usuario u "
        "LEFT JOIN acceso_establecimiento a ON lower(a.correo) = lower(u.email_institucional) AND a.id_establecimiento = %s "
        "WHERE u.activo = true AND ((a.id IS NOT NULL AND a.activo = true) OR (a.id IS NULL AND u.id_establecimiento = %s))",
        (id_establecimiento, id_establecimiento),
    )
    salida = []
    for id_u, correo, rol in cur.fetchall():
        if roles.canonico(rol) in permitidos:
            salida.append({"id_usuario": id_u, "correo": correo, "rol": rol})
    return salida


def listar_avisos(usuario: dict, solo_no_leidos: bool = False) -> list:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, TABLA):
            return []
        con_resuelto = tiene_columna_resuelto(cur)
        sql = ("SELECT id, tipo, titulo, mensaje, id_matricula, enlace, creado_en, leido_en"
               + (", resuelto_en" if con_resuelto else "") + " FROM aviso_usuario WHERE id_usuario = %s")
        if solo_no_leidos:
            sql += " AND leido_en IS NULL"
        sql += (" ORDER BY (resuelto_en IS NOT NULL), creado_en DESC LIMIT %s" if con_resuelto
                else " ORDER BY creado_en DESC LIMIT %s")
        cur.execute(sql, (usuario.get("id_usuario"), LIMITE_LISTA))
        return [{
            "id": f[0], "tipo": f[1], "titulo": f[2], "mensaje": f[3], "id_matricula": f[4], "enlace": f[5],
            "creado_en": f[6].isoformat() if f[6] else None, "leido": f[7] is not None,
            "resuelto": bool(con_resuelto and f[8] is not None),
        } for f in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def contar_no_leidos(usuario: dict) -> int:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, TABLA):
            return 0
        cur.execute("SELECT count(*) FROM aviso_usuario WHERE id_usuario = %s AND leido_en IS NULL"
                    + (" AND resuelto_en IS NULL" if tiene_columna_resuelto(cur) else ""),
                    (usuario.get("id_usuario"),))
        return int(cur.fetchone()[0])
    finally:
        cur.close()
        conn.close()


def marcar_leido(id_aviso: int, usuario: dict) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, TABLA):
            raise _503()
        cur.execute("UPDATE aviso_usuario SET leido_en = now() WHERE id = %s AND id_usuario = %s RETURNING id",
                    (id_aviso, usuario.get("id_usuario")))
        if not cur.fetchone():
            conn.rollback()
            raise HTTPException(status_code=404, detail="Aviso no encontrado.")
        conn.commit()
        return {"ok": True}
    finally:
        cur.close()
        conn.close()


def marcar_todos_leidos(usuario: dict) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, TABLA):
            raise _503()
        cur.execute("UPDATE aviso_usuario SET leido_en = now() WHERE id_usuario = %s AND leido_en IS NULL",
                    (usuario.get("id_usuario"),))
        n = cur.rowcount
        conn.commit()
        return {"ok": True, "marcados": n}
    finally:
        cur.close()
        conn.close()
