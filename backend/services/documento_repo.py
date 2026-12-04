"""Acceso a datos del motor documental (SQL crudo, schema matriculas). Steering 25.

Todo el SQL del modulo vive aqui; documento_gestion_service.py solo orquesta reglas y llama a estas funciones
(los tests lo reemplazan por un repositorio en memoria). Cada operacion abre su conexion y confirma o deshace.
Las operaciones de escritura que deben ser atomicas (folio, firma y cierre, anulacion) usan una sola transaccion
con bloqueo de la fila del documento (SELECT ... FOR UPDATE).
"""
import json
from datetime import datetime, timezone
from typing import Callable, Optional

from fastapi import HTTPException

import reglas_documental as reglas
from database import get_db_connection
from services.modulo_academico import existe_tabla

TABLAS = ("documento", "documento_firmante", "documento_destinatario", "documento_acceso", "documento_evento",
          "documento_acuerdo", "documento_folio_contador", "documento_verificacion")
MIGRACION = "apply_gestion_documental_migration.py"

_COLS_DOC = ("d.id, d.tipo, d.id_establecimiento, e.rbd, e.nombre, d.anio, d.estado, d.folio_numero, d.folio_texto, "
             "d.sensible, d.version, d.titulo, d.contenido, d.id_redactor, ur.nombre, d.id_documento_origen, "
             "d.es_adenda, d.numero_adenda, d.huella_contenido, d.huella_pdf, d.ruta_pdf, d.codigo_verificacion, "
             "d.motivo_rechazo, d.motivo_anulacion, d.firmado_en, d.creado_en, d.actualizado_en")
_FROM_DOC = ("FROM matriculas.documento d JOIN matriculas.establecimiento e ON e.id_establecimiento = d.id_establecimiento "
             "JOIN matriculas.usuario ur ON ur.id_usuario = d.id_redactor")


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _doc(f) -> dict:
    return {
        "id": f[0], "tipo": f[1], "id_establecimiento": f[2], "rbd": f[3], "nombre_establecimiento": f[4], "anio": f[5],
        "estado": f[6], "folio_numero": f[7], "folio_texto": f[8], "sensible": f[9], "version": f[10], "titulo": f[11],
        "contenido": f[12] if isinstance(f[12], dict) else (json.loads(f[12]) if f[12] else {}),
        "id_redactor": f[13], "nombre_redactor": f[14], "id_documento_origen": f[15], "es_adenda": f[16],
        "numero_adenda": f[17], "huella_contenido": (f[18] or "").strip() or None, "huella_pdf": (f[19] or "").strip() or None,
        "ruta_pdf": f[20], "codigo_verificacion": f[21], "motivo_rechazo": f[22], "motivo_anulacion": f[23],
        "firmado_en": f[24], "creado_en": f[25], "actualizado_en": f[26],
    }


def _firmante(f) -> dict:
    return {"id": f[0], "id_documento": f[1], "id_usuario": f[2], "nombre": f[3], "correo": f[4], "rol_firma": f[5],
            "orden": f[6], "estado": f[7], "via": f[8], "run": f[9], "firmado_en": f[10], "motivo_rechazo": f[11]}


_COLS_FIRMANTE = ("f.id, f.id_documento, f.id_usuario, u.nombre, COALESCE(f.correo, u.email_institucional), f.rol_firma, "
                  "f.orden, f.estado, f.via, f.run, f.firmado_en, f.motivo_rechazo")


class _Tx:
    """Conexion + cursor con commit/rollback."""

    def __enter__(self):
        self.conn = get_db_connection()
        self.cur = self.conn.cursor()
        return self.cur

    def __exit__(self, tipo, valor, tb):
        try:
            if tipo is None:
                self.conn.commit()
            else:
                self.conn.rollback()
        finally:
            self.cur.close()
            self.conn.close()
        return False


def exigir_tablas() -> None:
    """503 nombrando la migracion si falta alguna tabla del modulo."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        faltan = [t for t in TABLAS if not existe_tabla(cur, t)]
    finally:
        cur.close()
        conn.close()
    if faltan:
        raise HTTPException(status_code=503, detail=f"Gestión documental no disponible: falta aplicar la migración {MIGRACION}.")


# --------------------------------------------------------------------------- lectura
def obtener(id_documento: int) -> Optional[dict]:
    with _Tx() as cur:
        cur.execute(f"SELECT {_COLS_DOC} {_FROM_DOC} WHERE d.id = %s", (id_documento,))
        f = cur.fetchone()
    return _doc(f) if f else None


def firmantes(id_documento: int) -> list:
    with _Tx() as cur:
        cur.execute(f"SELECT {_COLS_FIRMANTE} FROM matriculas.documento_firmante f "
                    "JOIN matriculas.usuario u ON u.id_usuario = f.id_usuario WHERE f.id_documento = %s ORDER BY f.orden, f.id",
                    (id_documento,))
        return [_firmante(f) for f in cur.fetchall()]


def destinatarios(id_documento: int) -> list:
    with _Tx() as cur:
        cur.execute("SELECT id, id_documento, id_usuario, correo, nombre, tipo, enviado_en, error "
                    "FROM matriculas.documento_destinatario WHERE id_documento = %s ORDER BY id", (id_documento,))
        return [{"id": f[0], "id_documento": f[1], "id_usuario": f[2], "correo": f[3], "nombre": f[4], "tipo": f[5],
                 "enviado_en": f[6], "error": f[7]} for f in cur.fetchall()]


def accesos(id_documento: int) -> list:
    with _Tx() as cur:
        cur.execute("SELECT a.id, a.id_documento, a.id_usuario, a.rol, a.concedido_por, a.motivo, a.creado_en, a.revocado_en, u.nombre "
                    "FROM matriculas.documento_acceso a LEFT JOIN matriculas.usuario u ON u.id_usuario = a.id_usuario "
                    "WHERE a.id_documento = %s ORDER BY a.id", (id_documento,))
        return [{"id": f[0], "id_documento": f[1], "id_usuario": f[2], "rol": f[3], "concedido_por": f[4], "motivo": f[5],
                 "creado_en": f[6], "revocado_en": f[7], "nombre": f[8]} for f in cur.fetchall()]


def relaciones(ids: list) -> dict:
    """{id_documento: (firmantes, destinatarios, accesos)} en 3 consultas, para filtrar un listado con puede_ver."""
    res = {i: ([], [], []) for i in ids}
    if not ids:
        return res
    with _Tx() as cur:
        cur.execute("SELECT id_documento, id_usuario FROM matriculas.documento_firmante WHERE id_documento = ANY(%s)", (ids,))
        for d, u in cur.fetchall():
            res[d][0].append({"id_usuario": u})
        cur.execute("SELECT id_documento, id_usuario FROM matriculas.documento_destinatario "
                    "WHERE id_documento = ANY(%s) AND id_usuario IS NOT NULL", (ids,))
        for d, u in cur.fetchall():
            res[d][1].append({"id_usuario": u})
        cur.execute("SELECT id_documento, id_usuario, rol, revocado_en FROM matriculas.documento_acceso "
                    "WHERE id_documento = ANY(%s) AND revocado_en IS NULL", (ids,))
        for d, u, r, rv in cur.fetchall():
            res[d][2].append({"id_usuario": u, "rol": r, "revocado_en": rv})
    return res


def listar(id_establecimiento: Optional[int], usuario_id: int, rol_canonico: str, filtros: dict, limite: int = 300) -> list:
    """Candidatos del listado. Con id_establecimiento: documentos del colegio. Sin el (nivel central): solo los que
    tienen un acceso explicito vigente para el usuario o su rol. El filtro final lo aplica puede_ver."""
    where, params = [], []
    if id_establecimiento is not None:
        where.append("d.id_establecimiento = %s")
        params.append(id_establecimiento)
    else:
        where.append("EXISTS (SELECT 1 FROM matriculas.documento_acceso a WHERE a.id_documento = d.id AND a.revocado_en IS NULL "
                     "AND (a.id_usuario = %s OR lower(a.rol) = lower(%s)))")
        params += [usuario_id, rol_canonico]
    for clave, col in (("tipo", "d.tipo"), ("estado", "d.estado"), ("anio", "d.anio")):
        if filtros.get(clave):
            where.append(f"{col} = %s")
            params.append(filtros[clave])
    if filtros.get("texto"):
        where.append("(d.titulo ILIKE %s OR d.folio_texto ILIKE %s)")
        params += [f"%{filtros['texto']}%"] * 2
    with _Tx() as cur:
        cur.execute(f"SELECT {_COLS_DOC} {_FROM_DOC} WHERE " + " AND ".join(where) +
                    " ORDER BY d.actualizado_en DESC, d.id DESC LIMIT %s", (*params, limite))
        return [_doc(f) for f in cur.fetchall()]


def eventos(id_documento: int, limite: int = 500) -> list:
    with _Tx() as cur:
        cur.execute("SELECT v.id, v.evento, v.id_usuario, u.nombre, v.detalle, v.creado_en FROM matriculas.documento_evento v "
                    "LEFT JOIN matriculas.usuario u ON u.id_usuario = v.id_usuario WHERE v.id_documento = %s "
                    "ORDER BY v.id DESC LIMIT %s", (id_documento, limite))
        return [{"id": f[0], "evento": f[1], "id_usuario": f[2], "usuario": f[3], "detalle": f[4], "creado_en": f[5]}
                for f in cur.fetchall()]


def usuarios_colegio(id_establecimiento: int, ids: Optional[list] = None) -> list:
    """Usuarios activos del colegio con su rol vigente (acceso_establecimiento manda sobre usuario) y si tienen RUN de firma."""
    sql = ("SELECT u.id_usuario, u.nombre, u.email_institucional, COALESCE(a.rol, u.rol), "
           "(p.run IS NOT NULL) FROM matriculas.usuario u "
           "LEFT JOIN matriculas.acceso_establecimiento a ON lower(a.correo) = lower(u.email_institucional) "
           "AND a.id_establecimiento = u.id_establecimiento "
           "LEFT JOIN matriculas.firma_docente_perfil p ON p.id_usuario = u.id_usuario "
           "WHERE u.id_establecimiento = %s AND COALESCE(u.activo, true) AND (a.id IS NULL OR a.activo)")
    params = [id_establecimiento]
    if ids is not None:
        sql += " AND u.id_usuario = ANY(%s)"
        params.append(list(ids))
    with _Tx() as cur:
        cur.execute(sql + " ORDER BY u.nombre", tuple(params))
        return [{"id_usuario": f[0], "nombre": f[1], "correo": f[2], "rol": f[3], "tiene_run": bool(f[4])} for f in cur.fetchall()]


def usuario_por_id(id_usuario: int) -> Optional[dict]:
    with _Tx() as cur:
        cur.execute("SELECT id_usuario, nombre, email_institucional, rol, id_establecimiento, COALESCE(activo, true) "
                    "FROM matriculas.usuario WHERE id_usuario = %s", (id_usuario,))
        f = cur.fetchone()
    return ({"id_usuario": f[0], "nombre": f[1], "correo": f[2], "rol": f[3], "id_establecimiento": f[4], "activo": f[5]}
            if f else None)


# --------------------------------------------------------------------------- escritura simple
def _evento(cur, id_documento: int, evento: str, id_usuario: Optional[int], detalle: Optional[dict] = None) -> None:
    cur.execute("INSERT INTO matriculas.documento_evento (id_documento, evento, id_usuario, detalle) VALUES (%s, %s, %s, %s::jsonb)",
                (id_documento, evento, id_usuario, json.dumps(detalle or {}, ensure_ascii=False, default=str)))


def registrar_evento(id_documento: int, evento: str, id_usuario: Optional[int], detalle: Optional[dict] = None) -> None:
    with _Tx() as cur:
        _evento(cur, id_documento, evento, id_usuario, detalle)


def _guardar_destinatarios(cur, id_documento: int, dests: list) -> None:
    cur.execute("DELETE FROM matriculas.documento_destinatario WHERE id_documento = %s", (id_documento,))
    for d in dests:
        cur.execute("INSERT INTO matriculas.documento_destinatario (id_documento, id_usuario, correo, nombre, tipo) "
                    "VALUES (%s, %s, %s, %s, %s)", (id_documento, d.get("id_usuario"), d.get("correo"), d.get("nombre"), d.get("tipo", "para")))


def crear_borrador(d: dict) -> int:
    """d: tipo, id_establecimiento, anio, sensible, titulo, contenido, id_redactor, destinatarios,
    id_documento_origen, es_adenda."""
    with _Tx() as cur:
        cur.execute("INSERT INTO matriculas.documento (tipo, id_establecimiento, anio, sensible, titulo, contenido, id_redactor, "
                    "id_documento_origen, es_adenda) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s) RETURNING id",
                    (d["tipo"], d["id_establecimiento"], d["anio"], d["sensible"], d["titulo"],
                     reglas.json_canonico(d["contenido"]), d["id_redactor"], d.get("id_documento_origen"), bool(d.get("es_adenda"))))
        nuevo = cur.fetchone()[0]
        _guardar_destinatarios(cur, nuevo, d.get("destinatarios") or [])
        _evento(cur, nuevo, "crear", d["id_redactor"], {"tipo": d["tipo"], "adenda": bool(d.get("es_adenda"))})
    return nuevo


def actualizar_borrador(id_documento: int, id_usuario: int, d: dict) -> bool:
    """Solo si sigue en borrador y es del redactor (condicion en el UPDATE)."""
    with _Tx() as cur:
        cur.execute("UPDATE matriculas.documento SET contenido = %s::jsonb, sensible = %s, titulo = %s, actualizado_en = now(), "
                    "version = version + 1 WHERE id = %s AND estado = 'borrador' AND id_redactor = %s",
                    (reglas.json_canonico(d["contenido"]), d["sensible"], d["titulo"], id_documento, id_usuario))
        if cur.rowcount != 1:
            return False
        _guardar_destinatarios(cur, id_documento, d.get("destinatarios") or [])
        _evento(cur, id_documento, "editar", id_usuario)
    return True


def eliminar_borrador(id_documento: int, id_usuario: int) -> bool:
    with _Tx() as cur:
        cur.execute("DELETE FROM matriculas.documento WHERE id = %s AND estado = 'borrador' AND id_redactor = %s "
                    "AND folio_texto IS NULL", (id_documento, id_usuario))
        return cur.rowcount == 1


def perfiles_con_run(ids: list) -> set:
    if not ids:
        return set()
    with _Tx() as cur:
        cur.execute("SELECT id_usuario FROM matriculas.firma_docente_perfil WHERE id_usuario = ANY(%s) AND run IS NOT NULL", (list(ids),))
        return {f[0] for f in cur.fetchall()}


def director_del_colegio(id_establecimiento: int) -> Optional[int]:
    """id_usuario del Director/a activo (rol Colegio con es_principal primero); None si no hay."""
    with _Tx() as cur:
        cur.execute("SELECT u.id_usuario FROM matriculas.usuario u "
                    "JOIN matriculas.acceso_establecimiento a ON lower(a.correo) = lower(u.email_institucional) "
                    "AND a.id_establecimiento = u.id_establecimiento "
                    "WHERE u.id_establecimiento = %s AND a.activo AND lower(a.rol) = 'colegio' AND COALESCE(u.activo, true) "
                    "ORDER BY a.es_principal DESC, a.id LIMIT 1", (id_establecimiento,))
        f = cur.fetchone()
    return f[0] if f else None


# --------------------------------------------------------------------------- flujo de firma
def enviar_a_firma(id_documento: int, id_usuario: int, firmantes_nuevos: list, huella: str, sigla: str) -> dict:
    """Transaccion unica: asigna el folio (contador atomico; una adenda toma el siguiente -A{n} de su original y no
    consume folio de tipo), fija la huella, pasa a en_firma y crea los firmantes. Si el documento ya tenia folio
    (volvio a borrador al retirarlo de firma) lo conserva: no hay huecos ni duplicados."""
    with _Tx() as cur:
        cur.execute(f"SELECT {_COLS_DOC} {_FROM_DOC} WHERE d.id = %s FOR UPDATE OF d", (id_documento,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Documento no encontrado.")
        doc = _doc(f)
        if doc["estado"] != reglas.BORRADOR or doc["id_redactor"] != id_usuario:
            raise HTTPException(status_code=409, detail="El documento ya no está en borrador.")
        folio_n, folio_t = doc["folio_numero"], doc["folio_texto"]
        if not folio_t:
            if doc["es_adenda"]:
                cur.execute("SELECT folio_texto FROM matriculas.documento WHERE id = %s FOR UPDATE", (doc["id_documento_origen"],))
                origen_folio = cur.fetchone()[0]
                cur.execute("SELECT COALESCE(MAX(numero_adenda), 0) + 1 FROM matriculas.documento "
                            "WHERE id_documento_origen = %s AND es_adenda", (doc["id_documento_origen"],))
                n_adenda = cur.fetchone()[0]
                folio_t = reglas.folio_adenda(origen_folio, n_adenda)
                cur.execute("UPDATE matriculas.documento SET numero_adenda = %s WHERE id = %s", (n_adenda, id_documento))
            else:
                cur.execute("INSERT INTO matriculas.documento_folio_contador (id_establecimiento, anio, tipo, ultimo) "
                            "VALUES (%s, %s, %s, 1) ON CONFLICT (id_establecimiento, anio, tipo) "
                            "DO UPDATE SET ultimo = matriculas.documento_folio_contador.ultimo + 1 RETURNING ultimo",
                            (doc["id_establecimiento"], doc["anio"], doc["tipo"]))
                folio_n = cur.fetchone()[0]
                folio_t = reglas.formato_folio(sigla, doc["rbd"], doc["anio"], folio_n)
        cur.execute("UPDATE matriculas.documento SET estado = 'en_firma', folio_numero = %s, folio_texto = %s, "
                    "huella_contenido = %s, actualizado_en = now() WHERE id = %s", (folio_n, folio_t, huella, id_documento))
        cur.execute("DELETE FROM matriculas.documento_firmante WHERE id_documento = %s", (id_documento,))
        for orden, fm in enumerate(firmantes_nuevos, start=1):
            cur.execute("INSERT INTO matriculas.documento_firmante (id_documento, id_usuario, correo, rol_firma, orden) "
                        "VALUES (%s, %s, %s, %s, %s)", (id_documento, fm["id_usuario"], fm.get("correo"), fm.get("rol_firma"), orden))
        _evento(cur, id_documento, "enviar_a_firma", id_usuario, {"folio": folio_t, "firmantes": [x["id_usuario"] for x in firmantes_nuevos]})
    return {"folio_numero": folio_n, "folio_texto": folio_t}


def retirar_de_firma(id_documento: int, id_usuario: int) -> bool:
    """en_firma -> borrador solo si nadie firmo; conserva el folio."""
    with _Tx() as cur:
        cur.execute("SELECT estado, id_redactor FROM matriculas.documento WHERE id = %s FOR UPDATE", (id_documento,))
        f = cur.fetchone()
        if not f or f[0] != reglas.EN_FIRMA or f[1] != id_usuario:
            return False
        cur.execute("SELECT count(*) FROM matriculas.documento_firmante WHERE id_documento = %s AND estado <> 'pendiente'", (id_documento,))
        if cur.fetchone()[0]:
            return False
        cur.execute("DELETE FROM matriculas.documento_firmante WHERE id_documento = %s", (id_documento,))
        cur.execute("UPDATE matriculas.documento SET estado = 'borrador', huella_contenido = NULL, actualizado_en = now() WHERE id = %s",
                    (id_documento,))
        _evento(cur, id_documento, "retirar_de_firma", id_usuario)
    return True


def registrar_firma(id_documento: int, id_usuario: int, via: str, run: str, cierre: Callable[[dict, list], dict]) -> dict:
    """Una transaccion: bloquea el documento, verifica que siga en_firma, que la huella del contenido no cambio y que el
    usuario sea firmante pendiente; registra la firma; si fue la ultima llama a cierre(doc, firmantes) (genera PDF y
    codigo) y deja el documento firmado, la verificacion publica y los acuerdos."""
    with _Tx() as cur:
        cur.execute(f"SELECT {_COLS_DOC} {_FROM_DOC} WHERE d.id = %s FOR UPDATE OF d", (id_documento,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Documento no encontrado.")
        doc = _doc(f)
        if doc["estado"] != reglas.EN_FIRMA:
            raise HTTPException(status_code=409, detail="El documento no está en firma.")
        if reglas.huella_contenido(doc["contenido"]) != doc["huella_contenido"]:
            raise HTTPException(status_code=409, detail="El contenido cambió después de enviarlo a firma.")
        ahora = _ahora()
        cur.execute("UPDATE matriculas.documento_firmante SET estado = 'firmado', via = %s, run = %s, firmado_en = %s, "
                    "huella_firmada = %s WHERE id_documento = %s AND id_usuario = %s AND estado = 'pendiente'",
                    (via, run, ahora, doc["huella_contenido"], id_documento, id_usuario))
        if cur.rowcount != 1:
            raise HTTPException(status_code=409, detail="Usted no tiene una firma pendiente en este documento.")
        _evento(cur, id_documento, "firmar", id_usuario, {"via": via})
        cur.execute(f"SELECT {_COLS_FIRMANTE} FROM matriculas.documento_firmante f JOIN matriculas.usuario u ON u.id_usuario = f.id_usuario "
                    "WHERE f.id_documento = %s ORDER BY f.orden, f.id", (id_documento,))
        todos = [_firmante(x) for x in cur.fetchall()]
        if any(x["estado"] != reglas.FIRMANTE_FIRMADO for x in todos):
            return {"cerrado": False, "estado": reglas.EN_FIRMA, "pendientes": sum(1 for x in todos if x["estado"] == "pendiente")}
        res = cierre(doc, todos)
        cur.execute("UPDATE matriculas.documento SET estado = 'firmado', huella_pdf = %s, ruta_pdf = %s, codigo_verificacion = %s, "
                    "firmado_en = %s, actualizado_en = now() WHERE id = %s",
                    (res["huella_pdf"], res["ruta_pdf"], res["codigo"], ahora, id_documento))
        cur.execute("INSERT INTO matriculas.documento_verificacion (codigo, tipo, id_establecimiento, fecha_emision, estado, huella, "
                    "sensible, ref_tipo, ref_id) VALUES (%s, %s, %s, %s, 'vigente', %s, %s, 'documento', %s)",
                    (res["codigo"], doc["tipo"], doc["id_establecimiento"], ahora.date(), res["huella_pdf"], doc["sensible"], id_documento))
        for a in (doc["contenido"].get("acuerdos") or []):
            if isinstance(a, dict) and (a.get("descripcion") or "").strip():
                resp = a.get("id_usuario_responsable")
                cur.execute("INSERT INTO matriculas.documento_acuerdo (id_documento, descripcion, responsable_texto, "
                            "id_usuario_responsable, plazo) VALUES (%s, %s, %s, %s, %s)",
                            (id_documento, a["descripcion"].strip(), a.get("responsable"), resp if isinstance(resp, int) else None,
                             a.get("plazo") or None))
        _evento(cur, id_documento, "cerrar", id_usuario, {"codigo": res["codigo"], "folio": doc["folio_texto"]})
        return {"cerrado": True, "estado": reglas.FIRMADO, "codigo": res["codigo"], "folio_texto": doc["folio_texto"]}


def rechazar(id_documento: int, id_usuario: int, motivo: str) -> bool:
    with _Tx() as cur:
        cur.execute("SELECT estado FROM matriculas.documento WHERE id = %s FOR UPDATE", (id_documento,))
        f = cur.fetchone()
        if not f or f[0] != reglas.EN_FIRMA:
            return False
        cur.execute("UPDATE matriculas.documento_firmante SET estado = 'rechazado', motivo_rechazo = %s, firmado_en = now() "
                    "WHERE id_documento = %s AND id_usuario = %s AND estado = 'pendiente'", (motivo, id_documento, id_usuario))
        if cur.rowcount != 1:
            return False
        cur.execute("UPDATE matriculas.documento SET estado = 'rechazado', motivo_rechazo = %s, actualizado_en = now() WHERE id = %s",
                    (motivo, id_documento))
        _evento(cur, id_documento, "rechazar", id_usuario, {"motivo": motivo})
    return True


def anular(id_documento: int, id_usuario: int, motivo: str) -> bool:
    with _Tx() as cur:
        cur.execute("SELECT estado, codigo_verificacion FROM matriculas.documento WHERE id = %s FOR UPDATE", (id_documento,))
        f = cur.fetchone()
        if not f or not reglas.puede_transicionar(f[0], reglas.ANULADO):
            return False
        cur.execute("UPDATE matriculas.documento SET estado = 'anulado', motivo_anulacion = %s, anulado_por = %s, anulado_en = now(), "
                    "actualizado_en = now() WHERE id = %s", (motivo, id_usuario, id_documento))
        if f[1]:
            cur.execute("UPDATE matriculas.documento_verificacion SET estado = 'anulado' WHERE codigo = %s", (f[1],))
        _evento(cur, id_documento, "anular", id_usuario, {"motivo": motivo, "estado_previo": f[0]})
    return True


# --------------------------------------------------------------------------- accesos, distribucion y acuerdos
def agregar_acceso(id_documento: int, concedido_por: int, id_usuario: Optional[int], rol: Optional[str], motivo: Optional[str]) -> int:
    with _Tx() as cur:
        cur.execute("INSERT INTO matriculas.documento_acceso (id_documento, id_usuario, rol, concedido_por, motivo) "
                    "VALUES (%s, %s, %s, %s, %s) RETURNING id", (id_documento, id_usuario, rol, concedido_por, motivo))
        nuevo = cur.fetchone()[0]
        _evento(cur, id_documento, "compartir", concedido_por, {"id_usuario": id_usuario, "rol": rol, "motivo": motivo})
    return nuevo


def revocar_acceso(id_documento: int, id_acceso: int, id_usuario: int) -> bool:
    with _Tx() as cur:
        cur.execute("UPDATE matriculas.documento_acceso SET revocado_en = now() WHERE id = %s AND id_documento = %s "
                    "AND revocado_en IS NULL", (id_acceso, id_documento))
        if cur.rowcount != 1:
            return False
        _evento(cur, id_documento, "revocar_acceso", id_usuario, {"id_acceso": id_acceso})
    return True


def marcar_envio(id_destinatario: int, error: Optional[str]) -> None:
    with _Tx() as cur:
        cur.execute("UPDATE matriculas.documento_destinatario SET enviado_en = CASE WHEN %s::text IS NULL THEN now() ELSE NULL END, "
                    "error = %s WHERE id = %s", (error, error, id_destinatario))


def acuerdos_pendientes(id_usuario: int, id_establecimiento: Optional[int]) -> list:
    """Acuerdos pendientes cuyo responsable es el usuario; con id_establecimiento (Director/a) todos los del colegio."""
    sql = ("SELECT a.id, a.id_documento, a.descripcion, a.responsable_texto, a.id_usuario_responsable, a.plazo, a.estado, "
           "d.folio_texto, d.titulo FROM matriculas.documento_acuerdo a JOIN matriculas.documento d ON d.id = a.id_documento "
           "WHERE a.estado = 'pendiente' AND d.estado = 'firmado' AND ")
    if id_establecimiento is not None:
        sql += "d.id_establecimiento = %s"
        params = (id_establecimiento,)
    else:
        sql += "a.id_usuario_responsable = %s"
        params = (id_usuario,)
    with _Tx() as cur:
        cur.execute(sql + " ORDER BY a.plazo NULLS LAST, a.id", params)
        return [{"id": f[0], "id_documento": f[1], "descripcion": f[2], "responsable_texto": f[3], "id_usuario_responsable": f[4],
                 "plazo": f[5], "estado": f[6], "folio_texto": f[7], "titulo": f[8]} for f in cur.fetchall()]


def acuerdo(id_acuerdo: int) -> Optional[dict]:
    with _Tx() as cur:
        cur.execute("SELECT a.id, a.id_documento, a.id_usuario_responsable, a.estado, d.id_establecimiento "
                    "FROM matriculas.documento_acuerdo a JOIN matriculas.documento d ON d.id = a.id_documento WHERE a.id = %s",
                    (id_acuerdo,))
        f = cur.fetchone()
    return {"id": f[0], "id_documento": f[1], "id_usuario_responsable": f[2], "estado": f[3], "id_establecimiento": f[4]} if f else None


def marcar_cumplido(id_acuerdo: int, id_usuario: int) -> bool:
    with _Tx() as cur:
        cur.execute("UPDATE matriculas.documento_acuerdo SET estado = 'cumplido', cumplido_en = now(), cumplido_por = %s "
                    "WHERE id = %s AND estado = 'pendiente' RETURNING id_documento", (id_usuario, id_acuerdo))
        f = cur.fetchone()
        if not f:
            return False
        _evento(cur, f[0], "acuerdo_cumplido", id_usuario, {"id_acuerdo": id_acuerdo})
    return True
