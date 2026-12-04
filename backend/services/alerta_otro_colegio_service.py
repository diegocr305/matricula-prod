# services/alerta_otro_colegio_service.py
"""Alerta al colegio de ORIGEN cuando otro colegio matricula a un alumno con matrícula vigente del mismo año (steering 26).
No anula ni modifica ninguna matrícula: el traspaso automático de crear_nueva_matricula_db no cambia.
Sin la migración: registrar no hace nada, los listados de alertas salen vacíos y resolver responde 503.
El listado de doble matrícula vigente es una consulta directa y funciona sin migración."""
from fastapi import HTTPException
import roles
from database import get_db_connection
from reglas_alerta_otro_colegio import (
    ESTADOS_ALERTA, ESTADOS_VIGENTES, ESTADO_RESUELTA, detectar_origenes, estado_inicial,
)
from services import aviso_service
from services.modulo_academico import existe_tabla

TABLA = "alerta_matricula_otro_colegio"
MIGRACION = "apply_alerta_otro_colegio_migration.py"
ENLACE_ADMISION = "/matriculas"
NOTA_MIN = 5
NOTA_MAX = 500


def registrar_alertas(cur, matriculas_previas, anio, id_est_destino, id_estudiante, id_matricula_destino,
                      curso_destino, nombre_colegio_destino, id_usuario, origen_cerrado_por_traslado=True) -> list:
    """Se llama dentro de la transacción de crear_nueva_matricula_db, con la matrícula nueva ya insertada.
    Una alerta por matrícula de origen (idempotente). Nunca rompe la matrícula: usa un savepoint y degrada a []."""
    origenes = detectar_origenes(matriculas_previas, anio, id_est_destino)
    if not origenes:
        return []
    cur.execute("SAVEPOINT alerta_otro_colegio")
    try:
        if not existe_tabla(cur, TABLA):
            cur.execute("RELEASE SAVEPOINT alerta_otro_colegio")
            return []
        cur.execute("SELECT nombres, apellido_paterno FROM estudiante WHERE id_estudiante = %s", (id_estudiante,))
        f = cur.fetchone()
        alumno = f"{(f[0] or '') if f else ''} {(f[1] or '') if f else ''}".strip() or "Estudiante"
        estado = estado_inicial(origen_cerrado_por_traslado)
        salida = []
        for mp in origenes:
            cur.execute(
                "INSERT INTO alerta_matricula_otro_colegio (anio_escolar, id_estudiante, id_matricula_origen, "
                "id_matricula_destino, id_establecimiento_origen, id_establecimiento_destino, id_usuario_registra, estado) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id_matricula_origen, id_matricula_destino) DO NOTHING "
                "RETURNING id",
                (anio, id_estudiante, mp[0], id_matricula_destino, mp[6], id_est_destino, id_usuario, estado),
            )
            fila = cur.fetchone()
            if fila:
                salida.append({
                    "id_alerta": fila[0], "anio": anio, "estado": estado, "id_establecimiento_origen": mp[6],
                    "colegio_origen": mp[7], "id_establecimiento_destino": id_est_destino,
                    "colegio_destino": nombre_colegio_destino, "curso_destino": curso_destino,
                    "nombre_alumno": alumno, "id_matricula_origen": mp[0],
                })
        cur.execute("RELEASE SAVEPOINT alerta_otro_colegio")
        return salida
    except Exception as e:  # la alerta es accesoria: nunca debe impedir la matrícula
        print(f"[ALERTA] No se pudo registrar la alerta de otro colegio: {e}")
        try:
            cur.execute("ROLLBACK TO SAVEPOINT alerta_otro_colegio")
        except Exception:
            pass
        return []


def notificar_origen(alertas) -> None:
    """Después del commit: aviso interno al Director/a y matriculadores del colegio de origen y correo solo al Director/a.
    Sin RUN en los textos. Nunca lanza."""
    try:
        if not alertas:
            return
        from services.email_service import enviar_aviso_alerta_otro_colegio
        conn = get_db_connection()
        cur = conn.cursor()
        correos_por_alerta = []
        try:
            tiene_avisos = existe_tabla(cur, aviso_service.TABLA)
            for a in alertas:
                destinos = aviso_service.destinatarios_colegio(
                    cur, a["id_establecimiento_origen"], [roles.COLEGIO, roles.MATRICULADOR])
                titulo = "Matrícula en otro establecimiento"
                mensaje = (f"{a['nombre_alumno']} fue matriculado/a para {a['anio']} en {a['colegio_destino']} "
                           f"({a['curso_destino']}) teniendo matrícula vigente en su establecimiento. "
                           "Revise el caso en Admisión Escolar.")
                if tiene_avisos:
                    for d in destinos:
                        aviso_service.crear_aviso(cur, d["id_usuario"], "matricula_otro_colegio", titulo, mensaje,
                                                  id_matricula=a.get("id_matricula_origen"), enlace=ENLACE_ADMISION)
                correos = [d["correo"] for d in destinos if d["correo"] and roles.canonico(d["rol"]) == roles.COLEGIO]
                correos_por_alerta.append((a, correos))
            conn.commit()
        finally:
            cur.close()
            conn.close()
        for a, correos in correos_por_alerta:
            enviar_aviso_alerta_otro_colegio(correos, a["nombre_alumno"], a["colegio_destino"], a["curso_destino"], a["anio"])
    except Exception as e:
        print(f"[ALERTA] Error al notificar al colegio de origen: {e}")


def listar_duplicados_vigentes(anio=None, id_establecimiento=None) -> list:
    """Solo lectura: alumnos con matrícula vigente el mismo año en más de un establecimiento."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        sql = (
            "WITH dup AS (SELECT id_estudiante, anio_escolar FROM matricula "
            "WHERE estado = ANY(%s) AND (%s::int IS NULL OR anio_escolar = %s::int) "
            "GROUP BY id_estudiante, anio_escolar HAVING COUNT(DISTINCT id_establecimiento) > 1) "
            "SELECT m.id_estudiante, m.anio_escolar, e.run_ipe, e.nombres, e.apellido_paterno, "
            "m.id_matricula, m.id_establecimiento, est.nombre, m.curso, m.estado, m.fecha_matricula "
            "FROM dup JOIN matricula m ON m.id_estudiante = dup.id_estudiante AND m.anio_escolar = dup.anio_escolar "
            "AND m.estado = ANY(%s) "
            "JOIN estudiante e ON e.id_estudiante = m.id_estudiante "
            "LEFT JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento "
            "ORDER BY m.anio_escolar DESC, m.id_estudiante, m.fecha_matricula"
        )
        vigentes = list(ESTADOS_VIGENTES)
        cur.execute(sql, (vigentes, anio, anio, vigentes))
        grupos = {}
        for f in cur.fetchall():
            g = grupos.setdefault((f[0], f[1]), {
                "id_estudiante": f[0], "anio": f[1], "run": f[2],
                "alumno": f"{f[3] or ''} {f[4] or ''}".strip(), "matriculas": [],
            })
            g["matriculas"].append({
                "id_matricula": f[5], "id_establecimiento": f[6], "colegio": f[7], "curso": f[8], "estado": f[9],
                "fecha_matricula": f[10].isoformat() if f[10] else None,
            })
        lista = list(grupos.values())
        if id_establecimiento is not None:
            lista = [g for g in lista if any(m["id_establecimiento"] == id_establecimiento for m in g["matriculas"])]
        return lista
    finally:
        cur.close()
        conn.close()


def listar_alertas(estado=None, anio=None, id_establecimiento=None) -> list:
    """Alertas con filtros. id_establecimiento filtra por colegio de ORIGEN. Sin migración devuelve []."""
    if estado is not None and estado not in ESTADOS_ALERTA:
        raise HTTPException(status_code=422, detail="Estado de alerta no válido.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, TABLA):
            return []
        sql = (
            "SELECT a.id, a.anio_escolar, a.estado, a.creada_en, a.id_establecimiento_origen, eo.nombre, "
            "a.id_establecimiento_destino, ed.nombre, e.nombres, e.apellido_paterno, md.curso, a.id_matricula_origen, "
            "a.id_matricula_destino, a.resuelta_en, a.nota_resolucion "
            "FROM alerta_matricula_otro_colegio a "
            "JOIN estudiante e ON e.id_estudiante = a.id_estudiante "
            "LEFT JOIN establecimiento eo ON eo.id_establecimiento = a.id_establecimiento_origen "
            "LEFT JOIN establecimiento ed ON ed.id_establecimiento = a.id_establecimiento_destino "
            "LEFT JOIN matricula md ON md.id_matricula = a.id_matricula_destino "
            "WHERE (%s::text IS NULL OR a.estado = %s::text) AND (%s::int IS NULL OR a.anio_escolar = %s::int) "
            "AND (%s::int IS NULL OR a.id_establecimiento_origen = %s::int) "
            "ORDER BY a.creada_en DESC LIMIT 500"
        )
        cur.execute(sql, (estado, estado, anio, anio, id_establecimiento, id_establecimiento))
        return [{
            "id": f[0], "anio": f[1], "estado": f[2], "creada_en": f[3].isoformat() if f[3] else None,
            "id_establecimiento_origen": f[4], "colegio_origen": f[5],
            "id_establecimiento_destino": f[6], "colegio_destino": f[7],
            "alumno": f"{f[8] or ''} {f[9] or ''}".strip(), "curso_destino": f[10],
            "id_matricula_origen": f[11], "id_matricula_destino": f[12],
            "resuelta_en": f[13].isoformat() if f[13] else None, "nota_resolucion": f[14],
        } for f in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def resolver(id_alerta: int, nota: str, usuario: dict) -> dict:
    """Marca la alerta como gestionada. Solo el Director/a del colegio de origen o TI. Nota obligatoria (422)."""
    rol = roles.canonico(usuario.get("rol"))
    if rol not in (roles.COLEGIO, roles.ADMIN_SLEP):
        raise HTTPException(status_code=403, detail="Solo el Director/a del establecimiento de origen o TI pueden marcarla como gestionada.")
    nota = (nota or "").strip()
    if len(nota) < NOTA_MIN or len(nota) > NOTA_MAX:
        raise HTTPException(status_code=422, detail=f"Indique una nota de gestión de {NOTA_MIN} a {NOTA_MAX} caracteres.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, TABLA):
            raise HTTPException(status_code=503, detail=f"Alertas no disponibles: falta aplicar la migración {MIGRACION}.")
        cur.execute("SELECT id_establecimiento_origen, estado FROM alerta_matricula_otro_colegio WHERE id = %s FOR UPDATE", (id_alerta,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Alerta no encontrada.")
        if rol == roles.COLEGIO and (not usuario.get("id_establecimiento") or int(usuario["id_establecimiento"]) != int(f[0])):
            raise HTTPException(status_code=403, detail="La alerta pertenece a otro establecimiento.")
        if f[1] == ESTADO_RESUELTA:
            raise HTTPException(status_code=409, detail="La alerta ya fue gestionada.")
        cur.execute(
            "UPDATE alerta_matricula_otro_colegio SET estado = 'resuelta', resuelta_por = %s, resuelta_en = now(), "
            "nota_resolucion = %s WHERE id = %s",
            (usuario.get("id_usuario"), nota, id_alerta),
        )
        conn.commit()
        return {"ok": True, "estado": ESTADO_RESUELTA}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
