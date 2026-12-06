"""Servicio de gestion documental: actas y memorandum con firma OTP (steering 25).

Orquesta las reglas puras (reglas_documental.py) y el acceso a datos (services/documento_repo.py, que los tests
reemplazan por un repositorio en memoria). Reglas de fondo:
  - id_usuario siempre del JWT, nunca del cliente.
  - Documento ajeno u oculto: 404 uniforme (no revela que existe). Visible pero sin permiso para la accion: 403.
  - Un codigo de firma incorrecto responde 422 (firma_service); jamas 401, que cerraria la sesion en el frontend.
  - El codigo de firma se verifica FUERA de la transaccion de escritura (steering 24, decision 6).
  - Sin migracion aplicada: 503 nombrando apply_gestion_documental_migration.py.
"""
import hashlib
import re
from datetime import datetime
from typing import Optional

from fastapi import HTTPException

import reglas_documental as reglas
import roles
from config import FRONTEND_URL
from services import documento_repo as repo
from services import firma_service, pdf_documento_service, storage_service, texto_rico

_RE_CORREO = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
NO_ENCONTRADO = "Documento no encontrado."


def _uid(usuario: dict) -> int:
    v = usuario.get("id_usuario")
    if v is None:
        raise HTTPException(status_code=403, detail="Sesión sin identificador de usuario.")
    return int(v)


def _colegio(usuario: dict) -> int:
    v = usuario.get("id_establecimiento")
    if not v:
        raise HTTPException(status_code=403, detail="Su usuario no tiene un establecimiento asignado.")
    return int(v)


# --------------------------------------------------------------------------- carga con visibilidad
def _cargar(usuario: dict, id_documento: int, registrar_ver: bool = False) -> dict:
    """Documento + relaciones, o 404 uniforme si no existe o el usuario no puede verlo."""
    repo.exigir_tablas()
    doc = repo.obtener(id_documento)
    if not doc:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    fm, ds, ac = repo.firmantes(id_documento), repo.destinatarios(id_documento), repo.accesos(id_documento)
    if not reglas.puede_ver(usuario, doc, fm, ds, ac):
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    if registrar_ver and doc["estado"] != reglas.BORRADOR:
        repo.registrar_evento(id_documento, "ver", _uid(usuario))
    return {"doc": doc, "firmantes": fm, "destinatarios": ds, "accesos": ac}


def _exigir_redactor(usuario: dict, doc: dict) -> None:
    if doc["id_redactor"] != _uid(usuario):
        raise HTTPException(status_code=403, detail="Solo el redactor puede hacer esto.")


def _exigir_estado(doc: dict, *estados: str, detalle: str = None) -> None:
    if doc["estado"] not in estados:
        raise HTTPException(status_code=409, detail=detalle or f"El documento está {doc['estado'].replace('_', ' ')}.")


def _permisos(usuario: dict, c: dict) -> dict:
    doc, fm, ds = c["doc"], c["firmantes"], c["destinatarios"]
    uid = _uid(usuario)
    es_redactor = doc["id_redactor"] == uid
    pendiente = any(f["id_usuario"] == uid and f["estado"] == reglas.FIRMANTE_PENDIENTE for f in fm)
    nadie_firmo = all(f["estado"] == reglas.FIRMANTE_PENDIENTE for f in fm)
    return {
        "editar": es_redactor and doc["estado"] == reglas.BORRADOR,
        "eliminar": es_redactor and doc["estado"] == reglas.BORRADOR and not doc["folio_texto"],
        "enviar_a_firma": es_redactor and doc["estado"] == reglas.BORRADOR,
        "retirar_de_firma": es_redactor and doc["estado"] == reglas.EN_FIRMA and nadie_firmo,
        "firmar": pendiente and doc["estado"] == reglas.EN_FIRMA and reglas.puede_firmar(usuario),
        "rechazar": pendiente and doc["estado"] == reglas.EN_FIRMA,
        "anular": reglas.puede_anular(usuario) and reglas.puede_transicionar(doc["estado"], reglas.ANULADO)
                  and int(usuario.get("id_establecimiento") or 0) == doc["id_establecimiento"],
        "adenda": doc["estado"] == reglas.FIRMADO and reglas.puede_crear(usuario)
                  and int(usuario.get("id_establecimiento") or 0) == doc["id_establecimiento"],
        "compartir": reglas.puede_compartir(usuario, doc, ds),
        "distribuir": reglas.familia(doc["tipo"]) == "memorandum" and doc["estado"] == reglas.FIRMADO
                      and (es_redactor or reglas.puede_anular(usuario)) and bool(ds),
        "ver_bitacora": es_redactor or reglas.puede_anular(usuario),
    }


def _doc_publico(doc: dict) -> dict:
    salida = {k: doc[k] for k in ("id", "tipo", "id_establecimiento", "nombre_establecimiento", "anio", "estado", "folio_texto",
                                "sensible", "version", "titulo", "id_redactor", "nombre_redactor",
                                "id_documento_origen", "es_adenda", "huella_contenido", "huella_pdf", "codigo_verificacion",
                                "motivo_rechazo", "motivo_anulacion", "firmado_en", "creado_en", "actualizado_en")}
    # El texto enriquecido se vuelve a sanitizar al entregarlo (idempotente: no cambia la huella guardada).
    salida["contenido"] = texto_rico.sanitizar_contenido(doc.get("contenido"))
    return salida


def _detalle(usuario: dict, c: dict) -> dict:
    out = _doc_publico(c["doc"])
    out["etiqueta_tipo"] = reglas.etiqueta_tipo(c["doc"]["tipo"])
    out["firmantes"] = [{k: f[k] for k in ("id_usuario", "nombre", "rol_firma", "orden", "estado", "via", "firmado_en", "motivo_rechazo")}
                        for f in c["firmantes"]]
    out["destinatarios"] = [{k: d[k] for k in ("id", "id_usuario", "correo", "nombre", "tipo", "enviado_en", "error")}
                            for d in c["destinatarios"]]
    perm = _permisos(usuario, c)
    out["permisos"] = perm
    if perm["compartir"]:
        out["accesos"] = [a for a in c["accesos"] if not a.get("revocado_en")]
    return out


# --------------------------------------------------------------------------- catalogo y listados
def tipos() -> list:
    return [{"tipo": t, "sigla": d["sigla"], "etiqueta": d["etiqueta"], "familia": d["familia"]} for t, d in reglas.TIPOS.items()]


def listar(usuario: dict, filtros: dict) -> list:
    repo.exigir_tablas()
    colegio = None if roles.es_slep(usuario.get("rol")) else _colegio(usuario)
    candidatos = repo.listar(colegio, _uid(usuario), roles.canonico(usuario.get("rol")) or "", filtros or {})
    rel = repo.relaciones([d["id"] for d in candidatos])
    visibles = []
    for d in candidatos:
        fm, ds, ac = rel.get(d["id"], ([], [], []))
        if reglas.puede_ver(usuario, d, fm, ds, ac):
            visibles.append({k: d[k] for k in ("id", "tipo", "titulo", "estado", "folio_texto", "anio", "sensible", "es_adenda",
                                               "id_redactor", "nombre_redactor", "nombre_establecimiento", "firmado_en",
                                               "actualizado_en")} | {"etiqueta_tipo": reglas.etiqueta_tipo(d["tipo"])})
    return visibles


def obtener(usuario: dict, id_documento: int) -> dict:
    return _detalle(usuario, _cargar(usuario, id_documento, registrar_ver=True))


# --------------------------------------------------------------------------- borradores
def _normalizar_destinatarios(id_establecimiento: int, brutos: list, familia: str) -> list:
    """Valida y completa los destinatarios (solo memorandum). Internos: del mismo colegio, nombre y correo del sistema.
    Externos: correo con formato valido."""
    if familia != "memorandum":
        return []
    if not isinstance(brutos, list) or len(brutos) > reglas.MAX_ITEMS:
        raise HTTPException(status_code=422, detail="Lista de destinatarios no válida.")
    ids = [int(b["id_usuario"]) for b in brutos if isinstance(b, dict) and b.get("id_usuario") is not None]
    internos = {u["id_usuario"]: u for u in repo.usuarios_colegio(id_establecimiento, ids)} if ids else {}
    salida, errores, vistos = [], [], set()
    for b in brutos:
        if not isinstance(b, dict):
            errores.append("Destinatario no válido.")
            continue
        tipo = "copia" if b.get("tipo") == "copia" else "para"
        if b.get("id_usuario") is not None:
            u = internos.get(int(b["id_usuario"]))
            if not u:
                errores.append("Un destinatario interno no pertenece a su establecimiento.")
                continue
            clave = ("u", u["id_usuario"])
            fila = {"id_usuario": u["id_usuario"], "correo": u["correo"], "nombre": u["nombre"], "tipo": tipo}
        else:
            correo = str(b.get("correo") or "").strip().lower()
            if not _RE_CORREO.match(correo) or len(correo) > 200:
                errores.append(f"Correo no válido: {correo or '(vacío)'}.")
                continue
            clave = ("c", correo)
            fila = {"id_usuario": None, "correo": correo, "nombre": str(b.get("nombre") or "").strip()[:200] or correo, "tipo": tipo}
        if clave in vistos:
            continue
        vistos.add(clave)
        salida.append(fila)
    if errores:
        raise HTTPException(status_code=422, detail=" ".join(errores))
    return salida


def _contenido_con_destinatarios(tipo: str, contenido: dict, dests: list) -> dict:
    """En el memorandum los destinatarios impresos salen de la lista validada (quedan en la huella)."""
    if reglas.familia(tipo) != "memorandum":
        return contenido
    c = dict(contenido)
    c["destinatarios"] = [d["nombre"] for d in dests if d["tipo"] == "para"]
    c["copias"] = [d["nombre"] for d in dests if d["tipo"] == "copia"]
    return c


def _validar_borrador(tipo: str, contenido) -> dict:
    errores = reglas.validar_contenido(tipo, contenido, estricto=False)
    if errores:
        raise HTTPException(status_code=422, detail=" ".join(errores))
    # Lista blanca del texto enriquecido (Tiptap): se reescribe en el servidor antes de guardar (steering 25).
    contenido = texto_rico.sanitizar_contenido(contenido)
    errores = texto_rico.errores_largo_sanitizado(contenido)
    if errores:
        raise HTTPException(status_code=422, detail=" ".join(errores))
    return contenido


def crear_borrador(usuario: dict, tipo: str, contenido: dict, sensible: bool = False, destinatarios: Optional[list] = None,
                   anio: Optional[int] = None) -> dict:
    repo.exigir_tablas()
    if not reglas.tipo_valido(tipo):
        raise HTTPException(status_code=422, detail="Tipo de documento no válido.")
    if not reglas.puede_crear(usuario):
        raise HTTPException(status_code=403, detail="Su perfil no puede crear documentos.")
    colegio = _colegio(usuario)
    contenido = _validar_borrador(tipo, contenido)
    dests = _normalizar_destinatarios(colegio, destinatarios or [], reglas.familia(tipo))
    contenido = _contenido_con_destinatarios(tipo, contenido, dests)
    nuevo = repo.crear_borrador({
        "tipo": tipo, "id_establecimiento": colegio, "anio": int(anio or datetime.now().year), "sensible": bool(sensible),
        "titulo": reglas.titulo_de(tipo, contenido), "contenido": contenido, "id_redactor": _uid(usuario), "destinatarios": dests})
    return _detalle(usuario, _cargar(usuario, nuevo))


def editar_borrador(usuario: dict, id_documento: int, contenido: dict, sensible: bool = False, destinatarios: Optional[list] = None) -> dict:
    c = _cargar(usuario, id_documento)
    doc = c["doc"]
    _exigir_redactor(usuario, doc)
    _exigir_estado(doc, reglas.BORRADOR, detalle="Solo un borrador se puede editar. Si está en firma, retírelo de firma primero.")
    if doc["es_adenda"]:
        contenido = {**contenido, "adenda_motivo": contenido.get("adenda_motivo", doc["contenido"].get("adenda_motivo", ""))}
    contenido = _validar_borrador(doc["tipo"], contenido)
    dests = _normalizar_destinatarios(doc["id_establecimiento"], destinatarios or [], reglas.familia(doc["tipo"]))
    contenido = _contenido_con_destinatarios(doc["tipo"], contenido, dests)
    ok = repo.actualizar_borrador(id_documento, _uid(usuario), {
        "contenido": contenido, "sensible": bool(sensible), "titulo": reglas.titulo_de(doc["tipo"], contenido), "destinatarios": dests})
    if not ok:
        raise HTTPException(status_code=409, detail="El documento ya no está en borrador.")
    return _detalle(usuario, _cargar(usuario, id_documento))


def eliminar_borrador(usuario: dict, id_documento: int) -> dict:
    c = _cargar(usuario, id_documento)
    doc = c["doc"]
    _exigir_redactor(usuario, doc)
    _exigir_estado(doc, reglas.BORRADOR, detalle="Solo se elimina un borrador. Un documento con folio se anula.")
    if doc["folio_texto"]:
        raise HTTPException(status_code=409, detail="El documento ya tiene folio: no se elimina, se anula.")
    if not repo.eliminar_borrador(id_documento, _uid(usuario)):
        raise HTTPException(status_code=409, detail="No se pudo eliminar el borrador.")
    return {"ok": True}


def crear_adenda(usuario: dict, id_origen: int, motivo: str, contenido: Optional[dict] = None, destinatarios: Optional[list] = None) -> dict:
    """Nueva version corregida de un documento firmado, con su propio flujo de firma. El original no se modifica."""
    c = _cargar(usuario, id_origen)
    origen = c["doc"]
    if not reglas.puede_crear(usuario) or int(usuario.get("id_establecimiento") or 0) != origen["id_establecimiento"]:
        raise HTTPException(status_code=403, detail="Su perfil no puede crear adendas de este documento.")
    _exigir_estado(origen, reglas.FIRMADO, detalle="Solo un documento firmado admite adenda.")
    if not str(motivo or "").strip():
        raise HTTPException(status_code=422, detail="Indique el motivo de la adenda.")
    base = dict(contenido) if contenido else dict(origen["contenido"])
    base["adenda_motivo"] = str(motivo).strip()[:reglas.MAX_TEXTO]
    base = _validar_borrador(origen["tipo"], base)
    if destinatarios is None:
        destinatarios = [{k: d[k] for k in ("id_usuario", "correo", "nombre", "tipo")} for d in c["destinatarios"]]
    dests = _normalizar_destinatarios(origen["id_establecimiento"], destinatarios, reglas.familia(origen["tipo"]))
    base = _contenido_con_destinatarios(origen["tipo"], base, dests)
    nuevo = repo.crear_borrador({
        "tipo": origen["tipo"], "id_establecimiento": origen["id_establecimiento"], "anio": origen["anio"], "sensible": origen["sensible"],
        "titulo": ("Adenda: " + (origen["titulo"] or ""))[:200], "contenido": base, "id_redactor": _uid(usuario), "destinatarios": dests,
        "id_documento_origen": id_origen, "es_adenda": True})
    return _detalle(usuario, _cargar(usuario, nuevo))


# --------------------------------------------------------------------------- firmantes y envio a firma
def firmantes_posibles(usuario: dict) -> list:
    repo.exigir_tablas()
    if not reglas.puede_crear(usuario):
        raise HTTPException(status_code=403, detail="Su perfil no puede crear documentos.")
    lista = repo.usuarios_colegio(_colegio(usuario))
    return [u for u in lista if roles.puede_tomar_asistencia(u["rol"])]


def destinatarios_internos(usuario: dict) -> list:
    repo.exigir_tablas()
    if not reglas.puede_crear(usuario):
        raise HTTPException(status_code=403, detail="Su perfil no puede crear documentos.")
    return [{"id_usuario": u["id_usuario"], "nombre": u["nombre"], "correo": u["correo"], "rol": roles.etiqueta_rol(u["rol"])}
            for u in repo.usuarios_colegio(_colegio(usuario))]


def _armar_firmantes(usuario: dict, doc: dict, extras: list) -> list:
    """Redactor + Director/a (si es otra persona) + extras. 422 con la lista de quienes no pueden firmar."""
    ids = [doc["id_redactor"]]
    director = repo.director_del_colegio(doc["id_establecimiento"])
    if director and director not in ids:
        ids.append(director)
    for x in extras or []:
        if int(x) not in ids:
            ids.append(int(x))
    candidatos = {u["id_usuario"]: u for u in repo.usuarios_colegio(doc["id_establecimiento"], ids)}
    con_run = repo.perfiles_con_run(ids)
    sin_acceso, sin_run, salida = [], [], []
    for i in ids:
        u = candidatos.get(i)
        if not u or not roles.puede_tomar_asistencia(u["rol"]):
            sin_acceso.append(u["nombre"] if u else f"usuario {i}")
        elif i not in con_run:
            sin_run.append(u["nombre"])
        else:
            salida.append({"id_usuario": i, "correo": u["correo"], "rol_firma": roles.etiqueta_rol(u["rol"])})
    if sin_acceso or sin_run:
        partes = []
        if sin_run:
            partes.append("No han registrado su RUN para firmar (Mi firma): " + ", ".join(sin_run) + ".")
        if sin_acceso:
            partes.append("No pueden firmar en este colegio: " + ", ".join(sin_acceso) + ".")
        raise HTTPException(status_code=422, detail={"mensaje": " ".join(partes), "sin_run": sin_run, "sin_permiso": sin_acceso})
    return salida


def enviar_a_firma(usuario: dict, id_documento: int, firmantes_extra: Optional[list] = None) -> dict:
    c = _cargar(usuario, id_documento)
    doc = c["doc"]
    _exigir_redactor(usuario, doc)
    _exigir_estado(doc, reglas.BORRADOR, detalle="El documento ya no está en borrador.")
    errores = reglas.validar_contenido(doc["tipo"], doc["contenido"], estricto=True)
    if errores:
        raise HTTPException(status_code=422, detail=" ".join(errores))
    firmantes = _armar_firmantes(usuario, doc, firmantes_extra or [])
    huella = reglas.huella_contenido(doc["contenido"])
    repo.enviar_a_firma(id_documento, _uid(usuario), firmantes, huella, reglas.sigla(doc["tipo"]))
    return _detalle(usuario, _cargar(usuario, id_documento))


def retirar_de_firma(usuario: dict, id_documento: int) -> dict:
    c = _cargar(usuario, id_documento)
    _exigir_redactor(usuario, c["doc"])
    _exigir_estado(c["doc"], reglas.EN_FIRMA, detalle="El documento no está en firma.")
    if not repo.retirar_de_firma(id_documento, _uid(usuario)):
        raise HTTPException(status_code=409, detail="No se puede retirar: alguien ya firmó.")
    return _detalle(usuario, _cargar(usuario, id_documento))


# --------------------------------------------------------------------------- firma, rechazo, anulacion
def _cierre(doc: dict, firmantes: list) -> dict:
    """Se ejecuta dentro de la transaccion de la ultima firma: codigo publico, PDF final, huella y almacenamiento."""
    codigo = reglas.generar_codigo_publico()
    origen = None
    if doc.get("es_adenda") and doc.get("id_documento_origen"):
        o = repo.obtener(doc["id_documento_origen"])
        if o:
            origen = {"folio_texto": o["folio_texto"], "codigo_verificacion": o["codigo_verificacion"], "huella_contenido": o["huella_contenido"]}
    pdf = pdf_documento_service.generar_pdf_documento(doc, firmantes, codigo=codigo, origen=origen)
    huella_pdf = hashlib.sha256(pdf).hexdigest()
    ruta = storage_service.guardar_archivo(pdf, f"documentos/{doc['rbd']}/{doc['anio']}/{doc['folio_texto']}.pdf", "application/pdf")
    return {"codigo": codigo, "huella_pdf": huella_pdf, "ruta_pdf": ruta}


def firmar(usuario: dict, id_documento: int, via: str, codigo: str) -> dict:
    c = _cargar(usuario, id_documento)
    doc, fm = c["doc"], c["firmantes"]
    _exigir_estado(doc, reglas.EN_FIRMA, detalle="El documento no está en firma.")
    if not reglas.puede_firmar(usuario):
        raise HTTPException(status_code=403, detail="Su perfil no firma documentos.")
    if not any(f["id_usuario"] == _uid(usuario) and f["estado"] == reglas.FIRMANTE_PENDIENTE for f in fm):
        raise HTTPException(status_code=409, detail="Usted no tiene una firma pendiente en este documento.")
    # El respaldo TOTP no firma documentos: el cierre es inmutable y no hay ratificacion (steering 25).
    if via != "mineduc":
        raise HTTPException(status_code=422, detail="Los documentos se firman solo con el código del verificador OTP del Mineduc.")
    # Fuera de la transaccion de escritura. Un codigo incorrecto es 422 (nunca 401).
    ok = firma_service.verificar_firma(usuario, via, codigo)
    res = repo.registrar_firma(id_documento, _uid(usuario), ok["via"], ok["run"], _cierre)
    out = _detalle(usuario, _cargar(usuario, id_documento))
    out["resultado_firma"] = {"cerrado": res["cerrado"], "via": ok["via"]}
    return out


def rechazar(usuario: dict, id_documento: int, motivo: str) -> dict:
    c = _cargar(usuario, id_documento)
    _exigir_estado(c["doc"], reglas.EN_FIRMA, detalle="El documento no está en firma.")
    if not str(motivo or "").strip():
        raise HTTPException(status_code=422, detail="Indique el motivo del rechazo.")
    if not repo.rechazar(id_documento, _uid(usuario), str(motivo).strip()[:2000]):
        raise HTTPException(status_code=409, detail="Usted no tiene una firma pendiente en este documento.")
    return _detalle(usuario, _cargar(usuario, id_documento))


def anular(usuario: dict, id_documento: int, motivo: str) -> dict:
    c = _cargar(usuario, id_documento)
    doc = c["doc"]
    if not reglas.puede_anular(usuario) or int(usuario.get("id_establecimiento") or 0) != doc["id_establecimiento"]:
        raise HTTPException(status_code=403, detail="Solo el Director/a del establecimiento puede anular documentos.")
    if not reglas.puede_transicionar(doc["estado"], reglas.ANULADO):
        raise HTTPException(status_code=409, detail="Este documento ya no se puede anular.")
    if not str(motivo or "").strip():
        raise HTTPException(status_code=422, detail="Indique el motivo de la anulación.")
    if not repo.anular(id_documento, _uid(usuario), str(motivo).strip()[:2000]):
        raise HTTPException(status_code=409, detail="Este documento ya no se puede anular.")
    return _detalle(usuario, _cargar(usuario, id_documento))


# --------------------------------------------------------------------------- acceso compartido
def compartir(usuario: dict, id_documento: int, id_usuario_destino: Optional[int], rol: Optional[str], motivo: Optional[str]) -> dict:
    c = _cargar(usuario, id_documento)
    doc = c["doc"]
    if not reglas.puede_compartir(usuario, doc, c["destinatarios"]):
        raise HTTPException(status_code=403, detail="Solo el Director/a o un destinatario del documento pueden compartirlo.")
    if (id_usuario_destino is None) == (not rol):
        raise HTTPException(status_code=422, detail="Indique un usuario o un rol del nivel central.")
    if rol:
        if not reglas.rol_central_valido(rol):
            raise HTTPException(status_code=422, detail="Solo se puede compartir con un rol del nivel central.")
        rol = roles.canonico(rol)
    else:
        u = repo.usuario_por_id(int(id_usuario_destino))
        if not u or not u["activo"]:
            raise HTTPException(status_code=422, detail="Usuario no válido.")
        if not roles.es_slep(u["rol"]) and u["id_establecimiento"] != doc["id_establecimiento"]:
            raise HTTPException(status_code=422, detail="Solo puede compartir con personas del nivel central o de su establecimiento.")
        if not roles.puede_ver_pestana(u["rol"], roles.TAB_DOCUMENTOS):
            raise HTTPException(status_code=422, detail="Ese usuario no tiene acceso al módulo de documentos.")
    nuevo = repo.agregar_acceso(id_documento, _uid(usuario), None if rol else int(id_usuario_destino), rol or None,
                                str(motivo or "").strip()[:500] or None)
    return {"id": nuevo, "ok": True}


def revocar_acceso(usuario: dict, id_documento: int, id_acceso: int) -> dict:
    c = _cargar(usuario, id_documento)
    if not reglas.puede_compartir(usuario, c["doc"], c["destinatarios"]):
        raise HTTPException(status_code=403, detail="Solo el Director/a o un destinatario del documento pueden revocar accesos.")
    if not repo.revocar_acceso(id_documento, id_acceso, _uid(usuario)):
        raise HTTPException(status_code=404, detail="Acceso no encontrado.")
    return {"ok": True}


# --------------------------------------------------------------------------- PDF y bitacora
def descargar_pdf(usuario: dict, id_documento: int) -> tuple:
    """(bytes, nombre). Firmado/anulado: el PDF almacenado, verificando su huella. Antes de firmar: vista previa."""
    c = _cargar(usuario, id_documento)
    doc = c["doc"]
    if doc["ruta_pdf"]:
        contenido, _tipo, _nombre = storage_service.obtener_archivo_bytes(doc["ruta_pdf"])
        if doc["huella_pdf"] and hashlib.sha256(contenido).hexdigest() != doc["huella_pdf"]:
            raise HTTPException(status_code=500, detail="La integridad del PDF almacenado no coincide con su huella.")
    else:
        contenido = pdf_documento_service.generar_pdf_documento(doc, c["firmantes"], codigo=None)
    repo.registrar_evento(id_documento, "descargar", _uid(usuario), {"vista_previa": not doc["ruta_pdf"]})
    return contenido, f"{doc['folio_texto'] or 'borrador-' + str(doc['id'])}.pdf"


def eventos(usuario: dict, id_documento: int) -> list:
    c = _cargar(usuario, id_documento)
    if not _permisos(usuario, c)["ver_bitacora"]:
        raise HTTPException(status_code=403, detail="Solo el redactor o el Director/a ven la bitácora del documento.")
    return repo.eventos(id_documento)


# --------------------------------------------------------------------------- distribucion del memorandum
def _enviar_correos(doc: dict, destinatarios: list, pdf: Optional[bytes]) -> None:
    from services.email_service import enviar_memorandum
    # Documento sensible: el correo no lleva materia ni codigo, solo folio, remitente y el enlace al sistema.
    materia = "" if (doc["sensible"] or pdf is None) else ((doc["contenido"] or {}).get("materia") or doc["titulo"] or "")
    codigo = "" if (doc["sensible"] or pdf is None) else (doc["codigo_verificacion"] or "")
    for d in destinatarios:
        if not d.get("correo"):
            repo.marcar_envio(d["id"], "Sin correo registrado.")
            continue
        ok, msg = enviar_memorandum([d["correo"]], doc["folio_texto"], materia, doc["nombre_redactor"], doc["nombre_establecimiento"],
                                    pdf_bytes=pdf, url_sistema=f"{FRONTEND_URL}/documentos/{doc['id']}",
                                    codigo=codigo)
        repo.marcar_envio(d["id"], None if ok else (msg or "Error de envío.")[:300])


def distribuir_memorandum(usuario: dict, id_documento: int, background_tasks=None) -> dict:
    """Decision 11. Sensible: solo internos y sin adjunto. No sensible: PDF adjunto (<= 5 MB) a internos y externos."""
    c = _cargar(usuario, id_documento)
    doc, ds = c["doc"], c["destinatarios"]
    if reglas.familia(doc["tipo"]) != "memorandum":
        raise HTTPException(status_code=422, detail="Solo los memorándum se distribuyen por correo.")
    _exigir_estado(doc, reglas.FIRMADO, detalle="Solo un memorándum firmado se distribuye.")
    if not (doc["id_redactor"] == _uid(usuario) or reglas.puede_anular(usuario)) or \
            int(usuario.get("id_establecimiento") or 0) != doc["id_establecimiento"]:
        raise HTTPException(status_code=403, detail="Solo el redactor o el Director/a distribuyen el memorándum.")
    if not ds:
        raise HTTPException(status_code=422, detail="El memorándum no tiene destinatarios.")
    if doc["sensible"] and any(d["id_usuario"] is None for d in ds):
        raise HTTPException(status_code=422, detail="Un documento sensible solo se distribuye a destinatarios internos.")
    pdf = None
    if not doc["sensible"]:
        pdf, _ = descargar_pdf(usuario, id_documento)
        try:
            storage_service.validar_tamano_archivo(pdf, f"{doc['folio_texto']}.pdf")
        except HTTPException:
            raise HTTPException(status_code=422, detail="El PDF excede el tamaño máximo permitido para adjuntar.")
    repo.registrar_evento(id_documento, "distribuir", _uid(usuario), {"destinatarios": len(ds), "adjunto": pdf is not None})
    if background_tasks is not None:
        background_tasks.add_task(_enviar_correos, doc, ds, pdf)
    else:
        _enviar_correos(doc, ds, pdf)
    return {"ok": True, "encolados": len(ds), "adjunto": pdf is not None}


# --------------------------------------------------------------------------- acuerdos
def acuerdos_pendientes(usuario: dict) -> list:
    repo.exigir_tablas()
    colegio = None if roles.es_slep(usuario.get("rol")) else _colegio(usuario)
    if colegio is None:
        return []
    return repo.acuerdos_pendientes(_uid(usuario), colegio if reglas.puede_anular(usuario) else None)


def marcar_cumplido(usuario: dict, id_acuerdo: int) -> dict:
    repo.exigir_tablas()
    a = repo.acuerdo(id_acuerdo)
    if not a or roles.es_slep(usuario.get("rol")) or a["id_establecimiento"] != int(usuario.get("id_establecimiento") or 0):
        raise HTTPException(status_code=404, detail="Acuerdo no encontrado.")
    if not (a["id_usuario_responsable"] == _uid(usuario) or reglas.puede_anular(usuario)):
        raise HTTPException(status_code=403, detail="Solo el responsable o el Director/a marcan un acuerdo como cumplido.")
    if not repo.marcar_cumplido(id_acuerdo, _uid(usuario)):
        raise HTTPException(status_code=409, detail="El acuerdo ya estaba cumplido.")
    return {"ok": True}
