"""Folio atomico: sin duplicados ni huecos bajo concurrencia, y solo se asigna al enviar a firma.

Dos niveles: (1) el SQL real de documento_repo.enviar_a_firma contra una conexion simulada que serializa el contador
como lo hace la fila bloqueada de Postgres; (2) el servicio completo sobre el repositorio en memoria.
"""
import re
import threading

import pytest

import reglas_documental as reglas
from fake_documental import COLEGIO, mundo, usuario  # noqa: F401  (fixture)
from services import documento_gestion_service as svc
from services import documento_repo as repo

N = 40


class _BD:
    """Estado compartido: contadores y folios escritos. La fila del contador se bloquea hasta el commit."""

    def __init__(self):
        self.contadores = {}
        self.fila_bloqueada = threading.Lock()
        self.folios = []  # (id_documento, numero, texto)
        self.sql = []
        self.lock = threading.Lock()


class _Cursor:
    def __init__(self, bd, id_doc):
        self.bd, self.id_doc, self._res, self.tiene_lock = bd, id_doc, None, False
        self.rowcount = 1

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        with self.bd.lock:
            self.bd.sql.append(s)
        if s.startswith("SELECT") and "FOR UPDATE OF d" in s:
            fila = (self.id_doc, "acta_compromiso", COLEGIO, "1520", "Liceo", 2027, "borrador", None, None, False, 1, "t", {}, 7, "Redactor",
                    None, False, None, None, None, None, None, None, None, None, None, None)
            self._res = fila
        elif s.startswith("INSERT INTO matriculas.documento_folio_contador"):
            assert "ON CONFLICT (id_establecimiento, anio, tipo) DO UPDATE SET ultimo = matriculas.documento_folio_contador.ultimo + 1 RETURNING ultimo" in s
            self.bd.fila_bloqueada.acquire()  # el segundo escritor espera al commit del primero
            self.tiene_lock = True
            clave = tuple(params[:3])
            self.bd.contadores[clave] = self.bd.contadores.get(clave, 0) + 1
            self._res = (self.bd.contadores[clave],)
        elif s.startswith("UPDATE matriculas.documento SET estado = 'en_firma'"):
            numero, texto = params[0], params[1]
            with self.bd.lock:
                self.bd.folios.append((self.id_doc, numero, texto))

    def fetchone(self):
        return self._res

    def close(self):
        pass


class _Conexion:
    def __init__(self, bd, id_doc):
        self.bd, self.cur_ = bd, _Cursor(bd, id_doc)

    def cursor(self):
        return self.cur_

    def commit(self):
        self._soltar()

    def rollback(self):
        self._soltar()

    def _soltar(self):
        if self.cur_.tiene_lock:
            self.cur_.tiene_lock = False
            self.bd.fila_bloqueada.release()

    def close(self):
        pass


def test_sql_del_contador_sin_duplicados_ni_huecos_con_hilos(monkeypatch):
    bd = _BD()
    ids = iter(range(1, N + 1))
    monkeypatch.setattr(repo, "get_db_connection", lambda: _Conexion(bd, next(ids)))
    resultados, errores = [], []

    def hilo(i):
        try:
            resultados.append(repo.enviar_a_firma(i, 7, [{"id_usuario": 7, "correo": "a@b.cl", "rol_firma": "Director/a"}], "h" * 64, "ACT-COM"))
        except Exception as e:  # pragma: no cover
            errores.append(e)

    # cada hilo toma su conexion (y su id de documento) al abrir la transaccion
    hilos = [threading.Thread(target=hilo, args=(i,)) for i in range(1, N + 1)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert not errores
    numeros = sorted(r["folio_numero"] for r in resultados)
    assert numeros == list(range(1, N + 1))  # sin duplicados ni huecos
    textos = {r["folio_texto"] for r in resultados}
    assert len(textos) == N
    assert reglas.formato_folio("ACT-COM", "1520", 2027, 1) in textos
    assert reglas.formato_folio("ACT-COM", "1520", 2027, N) in textos


def test_el_sql_usa_un_solo_insert_on_conflict_returning_y_no_select_max():
    fuente = open(repo.__file__, encoding="utf-8").read()
    bloque = fuente[fuente.index("def enviar_a_firma"):fuente.index("def retirar_de_firma")]
    assert "ON CONFLICT (id_establecimiento, anio, tipo)" in bloque and "RETURNING ultimo" in bloque
    assert not re.search(r"SELECT\s+(COALESCE\()?\s*MAX\(folio_numero", bloque)  # nunca "max + 1" (carrera)
    assert "FOR UPDATE OF d" in bloque  # bloquea la fila del documento


def test_el_folio_solo_se_asigna_al_enviar_a_firma(mundo):
    u = usuario(2, "Docente_Jefe")
    a = svc.crear_borrador(u, "acta_compromiso", mundo.acta_valida(), anio=2027)
    b = svc.crear_borrador(u, "acta_compromiso", mundo.acta_valida(), anio=2027)
    assert a["folio_texto"] is None and b["folio_texto"] is None and mundo.contadores == {}
    assert svc.enviar_a_firma(u, b["id"])["folio_texto"] == "ACT-COM-1520-2027-0001"  # el segundo borrador creado, primero enviado
    assert svc.enviar_a_firma(u, a["id"])["folio_texto"] == "ACT-COM-1520-2027-0002"


def test_un_borrador_eliminado_no_deja_huecos(mundo):
    u = usuario(2, "Docente_Jefe")
    a = svc.crear_borrador(u, "memorandum", mundo.memo_valido(), anio=2027)
    svc.eliminar_borrador(u, a["id"])
    d = mundo.crear_y_enviar(u, "memorandum")
    assert d["folio_texto"] == "MEM-1520-2027-0001"


def test_contadores_independientes_por_tipo_y_anio(mundo):
    u = usuario(2, "Docente_Jefe")
    assert mundo.crear_y_enviar(u, "memorandum")["folio_texto"] == "MEM-1520-2027-0001"
    assert mundo.crear_y_enviar(u, "acta_compromiso")["folio_texto"] == "ACT-COM-1520-2027-0001"
    assert mundo.crear_y_enviar(u, "memorandum")["folio_texto"] == "MEM-1520-2027-0002"
    d = svc.crear_borrador(u, "memorandum", mundo.memo_valido(), destinatarios=[{"correo": "a@b.cl"}], anio=2028)
    assert svc.enviar_a_firma(u, d["id"])["folio_texto"] == "MEM-1520-2028-0001"


def test_servicio_concurrente_sin_duplicados(mundo):
    u = usuario(2, "Docente_Jefe")
    ids = [svc.crear_borrador(u, "acta_compromiso", mundo.acta_valida(), anio=2027)["id"] for _ in range(N)]
    folios, errores = [], []

    def hilo(i):
        try:
            folios.append(svc.enviar_a_firma(u, i)["folio_texto"])
        except Exception as e:  # pragma: no cover
            errores.append(e)

    hilos = [threading.Thread(target=hilo, args=(i,)) for i in ids]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert not errores and len(set(folios)) == N
    assert sorted(int(f.rsplit("-", 1)[1]) for f in folios) == list(range(1, N + 1))
