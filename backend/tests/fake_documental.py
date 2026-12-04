"""Repositorio documental en memoria para probar el servicio sin BD ni red (steering 25).

Replica la semantica del SQL de services/documento_repo.py: folio atomico, firma y cierre en una operacion,
retiro de firma solo si nadie firmo, anulacion que actualiza el registro de verificacion, etc.
"""
import hashlib
import threading
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

import reglas_documental as reglas
from services import documento_gestion_service as svc
from services import documento_repo as repo
from services import firma_service, storage_service

RBD = "1520"
COLEGIO = 17


def usuario(id_usuario, rol="Colegio", colegio=COLEGIO, nombre=None, correo=None):
    return {"id_usuario": id_usuario, "sub": correo or f"u{id_usuario}@slepvalparaiso.cl", "rol": rol,
            "id_establecimiento": colegio, "alcance_cursos": None, "nombre": nombre or f"Usuario {id_usuario}"}


class Mundo:
    def __init__(self, monkeypatch):
        self.lock = threading.Lock()
        self.docs, self.firmantes_, self.dests, self.accs, self.evs, self.acuerdos_ = {}, {}, {}, {}, [], {}
        self.contadores, self.verificacion, self.archivos = {}, {}, {}
        self.siguiente_id = 1
        self.siguiente_acceso = 1
        self.tablas_ok = True
        self.verificaciones = []  # (usuario, via, codigo)
        self.firma_error = None
        self.perfiles_run = set()
        self.usuarios = {}  # id -> dict(nombre, correo, rol, id_establecimiento, activo)
        self.director = None
        self.correos = []
        self.envios = {}
        for u in (1, 2, 3, 4):
            self.agregar_usuario(u, "Colegio" if u == 1 else "Docente_Jefe" if u == 2 else "Matriculador" if u == 3 else "Visualizador_Colegio",
                                 con_run=u != 4)
        self.director = 1
        self.agregar_usuario(50, "UATP", colegio=None)
        self.agregar_usuario(60, "Colegio", colegio=99, con_run=True)  # otro colegio
        for nombre in ("exigir_tablas", "obtener", "firmantes", "destinatarios", "accesos", "relaciones", "listar", "eventos",
                       "usuarios_colegio", "usuario_por_id", "registrar_evento", "crear_borrador", "actualizar_borrador",
                       "eliminar_borrador", "perfiles_con_run", "director_del_colegio", "enviar_a_firma", "retirar_de_firma",
                       "registrar_firma", "rechazar", "anular", "agregar_acceso", "revocar_acceso", "marcar_envio",
                       "acuerdos_pendientes", "acuerdo", "marcar_cumplido"):
            monkeypatch.setattr(repo, nombre, getattr(self, "r_" + nombre))
        monkeypatch.setattr(firma_service, "verificar_firma", self.verificar_firma)
        monkeypatch.setattr(storage_service, "guardar_archivo", self.guardar_archivo)
        monkeypatch.setattr(storage_service, "obtener_archivo_bytes", self.obtener_archivo_bytes)

    # ---- apoyo
    def agregar_usuario(self, i, rol, colegio=COLEGIO, con_run=True):
        self.usuarios[i] = {"id_usuario": i, "nombre": f"Usuario {i}", "correo": f"u{i}@slepvalparaiso.cl", "rol": rol,
                            "id_establecimiento": colegio, "activo": True}
        if con_run:
            self.perfiles_run.add(i)

    def guardar_archivo(self, contenido, clave, content_type="application/pdf"):
        self.archivos[clave] = contenido
        return clave

    def obtener_archivo_bytes(self, clave):
        return self.archivos[clave], "application/pdf", clave.split("/")[-1]

    def verificar_firma(self, usuario_, via, codigo):
        self.verificaciones.append((usuario_["id_usuario"], via, codigo))
        if self.firma_error:
            raise self.firma_error
        if codigo != "123456":
            raise HTTPException(status_code=422, detail="El código no es válido. Revíselo y reintente.")
        return {"via": via, "run": "12345678-5"}

    def _ev(self, id_doc, evento, id_usuario, detalle=None):
        self.evs.append({"id": len(self.evs) + 1, "id_documento": id_doc, "evento": evento, "id_usuario": id_usuario,
                         "detalle": detalle or {}, "usuario": None, "creado_en": datetime.now(timezone.utc)})

    def eventos_de(self, id_doc, evento=None):
        return [e for e in self.evs if e["id_documento"] == id_doc and (evento is None or e["evento"] == evento)]

    # ---- repo
    def r_exigir_tablas(self):
        if not self.tablas_ok:
            raise HTTPException(status_code=503, detail=f"Gestión documental no disponible: falta aplicar la migración {repo.MIGRACION}.")

    def r_obtener(self, id_doc):
        d = self.docs.get(id_doc)
        return dict(d) if d else None

    def r_firmantes(self, id_doc):
        return [dict(f) for f in self.firmantes_.get(id_doc, [])]

    def r_destinatarios(self, id_doc):
        return [dict(x) for x in self.dests.get(id_doc, [])]

    def r_accesos(self, id_doc):
        return [dict(x) for x in self.accs.get(id_doc, [])]

    def r_relaciones(self, ids):
        return {i: ([{"id_usuario": f["id_usuario"]} for f in self.firmantes_.get(i, [])],
                    [{"id_usuario": x["id_usuario"]} for x in self.dests.get(i, []) if x["id_usuario"] is not None],
                    [dict(a) for a in self.accs.get(i, []) if not a["revocado_en"]]) for i in ids}

    def r_listar(self, id_establecimiento, usuario_id, rol_canonico, filtros, limite=300):
        out = []
        for d in self.docs.values():
            if id_establecimiento is not None:
                if d["id_establecimiento"] != id_establecimiento:
                    continue
            else:
                if not any(not a["revocado_en"] and (a["id_usuario"] == usuario_id or (a["rol"] or "").lower() == rol_canonico.lower())
                           for a in self.accs.get(d["id"], [])):
                    continue
            if filtros.get("estado") and d["estado"] != filtros["estado"]:
                continue
            out.append(dict(d))
        return out

    def r_eventos(self, id_doc, limite=500):
        return list(reversed(self.eventos_de(id_doc)))

    def r_usuarios_colegio(self, id_est, ids=None):
        return [{"id_usuario": u["id_usuario"], "nombre": u["nombre"], "correo": u["correo"], "rol": u["rol"],
                 "tiene_run": u["id_usuario"] in self.perfiles_run}
                for u in self.usuarios.values() if u["id_establecimiento"] == id_est and u["activo"]
                and (ids is None or u["id_usuario"] in ids)]

    def r_usuario_por_id(self, i):
        return dict(self.usuarios[i]) if i in self.usuarios else None

    def r_registrar_evento(self, id_doc, evento, id_usuario, detalle=None):
        self._ev(id_doc, evento, id_usuario, detalle)

    def r_crear_borrador(self, d):
        with self.lock:
            i = self.siguiente_id
            self.siguiente_id += 1
        ahora = datetime.now(timezone.utc)
        self.docs[i] = {
            "id": i, "tipo": d["tipo"], "id_establecimiento": d["id_establecimiento"], "rbd": RBD, "nombre_establecimiento": "Liceo Marítimo",
            "anio": d["anio"], "estado": "borrador", "folio_numero": None, "folio_texto": None, "sensible": d["sensible"], "version": 1,
            "titulo": d["titulo"], "contenido": d["contenido"], "id_redactor": d["id_redactor"], "nombre_redactor": f"Usuario {d['id_redactor']}",
            "id_documento_origen": d.get("id_documento_origen"), "es_adenda": bool(d.get("es_adenda")), "numero_adenda": None,
            "huella_contenido": None, "huella_pdf": None, "ruta_pdf": None, "codigo_verificacion": None, "motivo_rechazo": None,
            "motivo_anulacion": None, "firmado_en": None, "creado_en": ahora, "actualizado_en": ahora}
        self.firmantes_[i] = []
        self.dests[i] = [dict(x, id=k + 1, id_documento=i, enviado_en=None, error=None) for k, x in enumerate(d.get("destinatarios") or [])]
        self.accs[i] = []
        self._ev(i, "crear", d["id_redactor"])
        return i

    def r_actualizar_borrador(self, id_doc, id_usuario, d):
        doc = self.docs[id_doc]
        if doc["estado"] != "borrador" or doc["id_redactor"] != id_usuario:
            return False
        doc.update(contenido=d["contenido"], sensible=d["sensible"], titulo=d["titulo"], version=doc["version"] + 1)
        self.dests[id_doc] = [dict(x, id=k + 1, id_documento=id_doc, enviado_en=None, error=None) for k, x in enumerate(d.get("destinatarios") or [])]
        return True

    def r_eliminar_borrador(self, id_doc, id_usuario):
        doc = self.docs.get(id_doc)
        if not doc or doc["estado"] != "borrador" or doc["id_redactor"] != id_usuario or doc["folio_texto"]:
            return False
        del self.docs[id_doc]
        return True

    def r_perfiles_con_run(self, ids):
        return {i for i in ids if i in self.perfiles_run}

    def r_director_del_colegio(self, id_est):
        return self.director

    def r_enviar_a_firma(self, id_doc, id_usuario, firmantes_nuevos, huella, sigla):
        with self.lock:  # equivale al bloqueo de fila + contador atomico del SQL
            doc = self.docs[id_doc]
            if doc["estado"] != "borrador" or doc["id_redactor"] != id_usuario:
                raise HTTPException(status_code=409, detail="El documento ya no está en borrador.")
            if not doc["folio_texto"]:
                if doc["es_adenda"]:
                    origen = self.docs[doc["id_documento_origen"]]
                    n = 1 + max([x["numero_adenda"] or 0 for x in self.docs.values()
                                 if x["es_adenda"] and x["id_documento_origen"] == origen["id"]] + [0])
                    doc["numero_adenda"], doc["folio_texto"] = n, reglas.folio_adenda(origen["folio_texto"], n)
                else:
                    clave = (doc["id_establecimiento"], doc["anio"], doc["tipo"])
                    self.contadores[clave] = self.contadores.get(clave, 0) + 1
                    doc["folio_numero"] = self.contadores[clave]
                    doc["folio_texto"] = reglas.formato_folio(sigla, RBD, doc["anio"], doc["folio_numero"])
            doc.update(estado="en_firma", huella_contenido=huella)
            self.firmantes_[id_doc] = [{"id": k, "id_documento": id_doc, "id_usuario": f["id_usuario"], "nombre": f"Usuario {f['id_usuario']}",
                                        "correo": f.get("correo"), "rol_firma": f.get("rol_firma"), "orden": k, "estado": "pendiente",
                                        "via": None, "run": None, "firmado_en": None, "motivo_rechazo": None}
                                       for k, f in enumerate(firmantes_nuevos, start=1)]
            self._ev(id_doc, "enviar_a_firma", id_usuario, {"folio": doc["folio_texto"]})
            return {"folio_numero": doc["folio_numero"], "folio_texto": doc["folio_texto"]}

    def r_retirar_de_firma(self, id_doc, id_usuario):
        doc = self.docs[id_doc]
        if doc["estado"] != "en_firma" or doc["id_redactor"] != id_usuario:
            return False
        if any(f["estado"] != "pendiente" for f in self.firmantes_[id_doc]):
            return False
        self.firmantes_[id_doc] = []
        doc.update(estado="borrador", huella_contenido=None)
        return True

    def r_registrar_firma(self, id_doc, id_usuario, via, run, cierre):
        with self.lock:
            doc = self.docs[id_doc]
            if doc["estado"] != "en_firma":
                raise HTTPException(status_code=409, detail="El documento no está en firma.")
            if reglas.huella_contenido(doc["contenido"]) != doc["huella_contenido"]:
                raise HTTPException(status_code=409, detail="El contenido cambió después de enviarlo a firma.")
            mio = [f for f in self.firmantes_[id_doc] if f["id_usuario"] == id_usuario and f["estado"] == "pendiente"]
            if not mio:
                raise HTTPException(status_code=409, detail="Usted no tiene una firma pendiente en este documento.")
            mio[0].update(estado="firmado", via=via, run=run, firmado_en=datetime.now(timezone.utc))
            self._ev(id_doc, "firmar", id_usuario, {"via": via})
            if any(f["estado"] != "firmado" for f in self.firmantes_[id_doc]):
                return {"cerrado": False, "estado": "en_firma"}
            res = cierre(dict(doc), [dict(f) for f in self.firmantes_[id_doc]])
            doc.update(estado="firmado", huella_pdf=res["huella_pdf"], ruta_pdf=res["ruta_pdf"], codigo_verificacion=res["codigo"],
                       firmado_en=datetime.now(timezone.utc))
            self.verificacion[res["codigo"]] = {"estado": "vigente", "ref_id": id_doc}
            for a in doc["contenido"].get("acuerdos") or []:
                k = len(self.acuerdos_) + 1
                self.acuerdos_[k] = {"id": k, "id_documento": id_doc, "descripcion": a["descripcion"], "responsable_texto": a.get("responsable"),
                                     "id_usuario_responsable": a.get("id_usuario_responsable"), "plazo": a.get("plazo"), "estado": "pendiente",
                                     "folio_texto": doc["folio_texto"], "titulo": doc["titulo"], "id_establecimiento": doc["id_establecimiento"]}
            self._ev(id_doc, "cerrar", id_usuario, {"codigo": res["codigo"]})
            return {"cerrado": True, "estado": "firmado", "codigo": res["codigo"], "folio_texto": doc["folio_texto"]}

    def r_rechazar(self, id_doc, id_usuario, motivo):
        doc = self.docs[id_doc]
        mio = [f for f in self.firmantes_[id_doc] if f["id_usuario"] == id_usuario and f["estado"] == "pendiente"]
        if doc["estado"] != "en_firma" or not mio:
            return False
        mio[0].update(estado="rechazado", motivo_rechazo=motivo)
        doc.update(estado="rechazado", motivo_rechazo=motivo)
        self._ev(id_doc, "rechazar", id_usuario, {"motivo": motivo})
        return True

    def r_anular(self, id_doc, id_usuario, motivo):
        doc = self.docs[id_doc]
        if not reglas.puede_transicionar(doc["estado"], "anulado"):
            return False
        doc.update(estado="anulado", motivo_anulacion=motivo)
        if doc["codigo_verificacion"]:
            self.verificacion[doc["codigo_verificacion"]]["estado"] = "anulado"
        self._ev(id_doc, "anular", id_usuario, {"motivo": motivo})
        return True

    def r_agregar_acceso(self, id_doc, concedido_por, id_usuario, rol, motivo):
        with self.lock:
            i = self.siguiente_acceso
            self.siguiente_acceso += 1
        self.accs[id_doc].append({"id": i, "id_documento": id_doc, "id_usuario": id_usuario, "rol": rol, "concedido_por": concedido_por,
                                  "motivo": motivo, "creado_en": datetime.now(timezone.utc), "revocado_en": None, "nombre": None})
        self._ev(id_doc, "compartir", concedido_por, {"id_usuario": id_usuario, "rol": rol})
        return i

    def r_revocar_acceso(self, id_doc, id_acceso, id_usuario):
        for a in self.accs.get(id_doc, []):
            if a["id"] == id_acceso and not a["revocado_en"]:
                a["revocado_en"] = datetime.now(timezone.utc)
                self._ev(id_doc, "revocar_acceso", id_usuario, {"id_acceso": id_acceso})
                return True
        return False

    def r_marcar_envio(self, id_dest, error):
        self.envios[id_dest] = error

    def r_acuerdos_pendientes(self, id_usuario, id_establecimiento):
        return [dict(a) for a in self.acuerdos_.values() if a["estado"] == "pendiente"
                and ((id_establecimiento is not None and a["id_establecimiento"] == id_establecimiento)
                     or (id_establecimiento is None and a["id_usuario_responsable"] == id_usuario))]

    def r_acuerdo(self, i):
        return dict(self.acuerdos_[i]) if i in self.acuerdos_ else None

    def r_marcar_cumplido(self, i, id_usuario):
        if self.acuerdos_[i]["estado"] != "pendiente":
            return False
        self.acuerdos_[i]["estado"] = "cumplido"
        return True

    # ---- atajos de prueba
    def acta_valida(self):
        return {"fecha": "2027-05-10", "lugar": "Sala de reuniones", "asistentes": ["Ana Pérez", "Luis Soto"],
                "temas": ["Rendimiento del curso"], "acuerdos": [{"descripcion": "Citar a reunión", "responsable": "Ana", "plazo": "2027-06-01",
                                                                   "id_usuario_responsable": 2}]}

    def memo_valido(self):
        return {"remitente": "Dirección", "materia": "Suspensión de clases", "cuerpo": "Se informa que...", "fecha": "2027-05-10"}

    def crear_y_enviar(self, u, tipo="acta_consejo_profesores", contenido=None, **kw):
        contenido = contenido if contenido is not None else (self.memo_valido() if tipo == "memorandum" else self.acta_valida())
        if tipo == "memorandum" and "destinatarios" not in kw:
            kw["destinatarios"] = [{"id_usuario": 2, "tipo": "para"}, {"correo": "externo@dominio.cl", "nombre": "Proveedor", "tipo": "copia"}]
        d = svc.crear_borrador(u, tipo, contenido, anio=2027, **kw)
        return svc.enviar_a_firma(u, d["id"])

    def firmar_todos(self, id_doc):
        for f in self.r_firmantes(id_doc):
            u = self.usuarios[f["id_usuario"]]
            svc.firmar(usuario(f["id_usuario"], u["rol"]), id_doc, "mineduc", "123456")
        return self.docs[id_doc]


@pytest.fixture
def mundo(monkeypatch):
    return Mundo(monkeypatch)
