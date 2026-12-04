"""Capa de datos SAE: migracion, carga con reemplazo, permisos, resumen y exportacion (BD simulada, sin red)."""
import io
import hashlib

import pytest
from fastapi import HTTPException
from openpyxl import Workbook, load_workbook

import apply_sae_admision_migration as mig
import roles
from services import sae_service as svc

NOMBRE = "ListaResultadoAdmision1520_Año_2027 (6).xlsx"
GRADO = "7° básico - mañana tarde - no definido"
COLEGIO = {"rol": "Colegio", "id_usuario": 5, "sub": "dir@slepvalparaiso.cl", "id_establecimiento": 17}


def _xlsx(alumnos):
    wb = Workbook()
    ws = wb.active
    ws.append(["LISTA DE RESULTADOS\nLICEO DE PRUEBA"] + [None] * 8)
    ws.append(["Ens.", "Nom. Gr./Jornada/Especialidad", "SEDE", "RUT", "Nombre", "Estado", "Nombre", "Contactos", None])
    for rut, estado in alumnos:
        ws.append([110, GRADO, None, rut, "JUAN PEREZ SOTO", estado, "MARIA SOTO", "Celular: 5490", None])
        ws.append([None] * 7 + ["Email: a@b.cl", None])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


ARCHIVO = _xlsx([("24550424-1", "ALUMNO NUEVO"), ("24584542-1", "ALUMNO CONTINUA"), ("24596053-0", "ALUMNO SE VA")])


class BD:
    def __init__(self, vigente_sha=None, tablas=True, rbd="1520", mats=None):
        self.sqls, self.params, self.commits, self.rollbacks = [], [], 0, 0
        self.vigente_sha, self.tablas, self.rbd, self.mats = vigente_sha, tablas, rbd, mats or []
        self.insertados = []


class Cur:
    def __init__(self, bd):
        self.bd, self._res = bd, []

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        self.bd.sqls.append(s)
        self.bd.params.append(params)
        if "pg_proc" in s:
            self._res = [(1,)]
        elif "FROM establecimiento WHERE id_establecimiento" in s:
            self._res = [(self.bd.rbd, "Liceo de Prueba")]
        elif s.startswith("SELECT id, archivo, sha256"):
            self._res = [(9, "a.xlsx", self.bd.vigente_sha, 3, 1, 1, 1, 0, 0, "2026-12-01")] if self.bd.vigente_sha else []
        elif s.startswith("INSERT INTO sae_carga"):
            self._res = [(42,)]
        elif "FROM sae_resultado WHERE anio" in s and s.startswith("SELECT run"):
            self._res = [("24550424-1", "JUAN", "nuevo", "ALUMNO NUEVO", 110, 7, GRADO, "mt"),
                         ("24584542-1", "ANA", "continua", "ALUMNO CONTINUA", 110, 7, GRADO, "mt"),
                         ("24596053-0", "LUIS", "se_va", "ALUMNO SE VA", 110, 7, GRADO, "mt"),
                         ("11111111-1", "PEDRO", "continua", "ALUMNO CONTINUA", 110, 7, GRADO, "mt")]
        elif "FROM matricula m JOIN estudiante" in s:
            self._res = self.bd.mats
        else:
            self._res = []

    def executemany(self, sql, filas):
        self.bd.sqls.append(" ".join(sql.split()))
        self.bd.insertados = list(filas)

    def fetchone(self):
        return self._res[0] if self._res else None

    def fetchall(self):
        return self._res

    def close(self):
        pass


class Conn:
    def __init__(self, bd):
        self.bd = bd

    def cursor(self):
        return Cur(self.bd)

    def commit(self):
        self.bd.commits += 1

    def rollback(self):
        self.bd.rollbacks += 1

    def close(self):
        pass


@pytest.fixture
def bd(monkeypatch):
    def montar(**kw):
        b = BD(**kw)
        monkeypatch.setattr(svc, "get_db_connection", lambda: Conn(b))
        monkeypatch.setattr(svc, "existe_tabla", lambda cur, t: b.tablas)
        return b
    return montar


def _codigo(exc):
    return exc.value.status_code


# --- migracion ---
TODO = "\n".join(sql for _n, sql in mig.SQL)


def test_migracion_idempotente_aditiva_y_con_rls():
    assert TODO.count("CREATE TABLE IF NOT EXISTS") == TODO.count("CREATE TABLE") == 3
    assert TODO.count("CREATE INDEX") + TODO.count("CREATE UNIQUE INDEX") == TODO.count("INDEX IF NOT EXISTS")
    for prohibido in ("INSERT INTO", "DELETE FROM", "DROP TABLE", "TRUNCATE", "PUBLIC."):
        assert prohibido not in TODO.upper()
    assert TODO.count("ENABLE ROW LEVEL SECURITY") == 3
    assert TODO.count("fn_auditoria_registro('id', 'ocultar')") == 2
    assert TODO.count("fn_auditoria_registro('id')") == 1
    assert "uq_sae_resultado_run UNIQUE (anio, id_establecimiento, run)" in TODO
    assert "WHERE estado IN ('solicitada','autorizada')" in TODO
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA


def test_migracion_dry_run_deshace(monkeypatch):
    b = BD()
    monkeypatch.setattr(mig, "get_db_connection", lambda: Conn(b))
    monkeypatch.setattr(mig.sys, "argv", ["x"])
    mig.main()
    assert b.commits == 0 and b.rollbacks == 1


# --- carga ---
def test_vista_previa_no_escribe(bd):
    b = bd()
    r = svc.cargar_lista(COLEGIO, None, ARCHIVO, NOMBRE, aplicar=False)
    assert r["resumen"]["total"] == 3 and r["aplicado"] is False and r["anio"] == 2027
    assert b.commits == 0 and not b.insertados


def test_carga_reemplaza_y_deja_bitacora(bd):
    b = bd(vigente_sha="otro")
    r = svc.cargar_lista(COLEGIO, 17, ARCHIVO, NOMBRE, aplicar=True)
    assert r["aplicado"] is True and r["id_carga"] == 42 and r["reemplaza_lista"] is True
    sqls = " | ".join(b.sqls)
    assert sqls.index("UPDATE sae_carga SET estado = 'reemplazada'") < sqls.index("DELETE FROM sae_resultado") < sqls.index("INSERT INTO sae_carga")
    assert b.commits == 1 and len(b.insertados) == 3
    carga = next(p for s, p in zip(b.sqls, b.params) if s.startswith("INSERT INTO sae_carga"))
    assert carga[3] == hashlib.sha256(ARCHIVO).hexdigest() and carga[-1] == 5


def test_mismo_sha_es_sin_cambios(bd):
    b = bd(vigente_sha=hashlib.sha256(ARCHIVO).hexdigest())
    r = svc.cargar_lista(COLEGIO, None, ARCHIVO, NOMBRE, aplicar=True)
    assert r["sin_cambios"] is True and r["aplicado"] is False and b.commits == 0


def test_sin_migracion_503_al_aplicar_y_preview_ok(bd):
    bd(tablas=False)
    assert svc.cargar_lista(COLEGIO, None, ARCHIVO, NOMBRE, aplicar=False)["resumen"]["total"] == 3
    with pytest.raises(HTTPException) as e:
        svc.cargar_lista(COLEGIO, None, ARCHIVO, NOMBRE, aplicar=True)
    assert _codigo(e) == 503 and "apply_sae_admision_migration.py" in e.value.detail


def test_rbd_distinto_es_422(bd):
    bd(rbd="1506")
    with pytest.raises(HTTPException) as e:
        svc.cargar_lista(COLEGIO, None, ARCHIVO, NOMBRE, aplicar=False)
    assert _codigo(e) == 422 and "1506" in e.value.detail


def test_nombre_sin_rbd_422_y_todas_invalidas_422(bd):
    bd()
    with pytest.raises(HTTPException) as e:
        svc.cargar_lista(COLEGIO, None, ARCHIVO, "lista.xlsx", aplicar=False, anio=2027)
    assert _codigo(e) == 422
    malo = _xlsx([("11111111-2", "ALUMNO NUEVO")])
    with pytest.raises(HTTPException) as e:
        svc.cargar_lista(COLEGIO, None, malo, NOMBRE, aplicar=False)
    assert _codigo(e) == 422


def test_permisos_de_carga(bd):
    bd()
    for rol in ("Matriculador", "Docente_Jefe", "Visualizador_Colegio", "Visualizador_SLEP", "Planificacion_SLEP"):
        with pytest.raises(HTTPException) as e:
            svc.cargar_lista({"rol": rol, "id_establecimiento": 17}, None, ARCHIVO, NOMBRE, aplicar=False)
        assert _codigo(e) == 403
    with pytest.raises(HTTPException) as e:  # Colegio no opera en otro colegio
        svc.cargar_lista(COLEGIO, 99, ARCHIVO, NOMBRE, aplicar=False)
    assert _codigo(e) == 403
    with pytest.raises(HTTPException) as e:  # acotado por curso
        svc.cargar_lista({**COLEGIO, "alcance_cursos": []}, None, ARCHIVO, NOMBRE, aplicar=False)
    assert _codigo(e) == 403
    with pytest.raises(HTTPException) as e:  # nivel central debe indicar colegio
        svc.cargar_lista({"rol": "UATP"}, None, ARCHIVO, NOMBRE, aplicar=False)
    assert _codigo(e) == 422
    assert svc.cargar_lista({"rol": "UATP"}, 17, ARCHIVO, NOMBRE, aplicar=False)["id_establecimiento"] == 17
    assert svc.cargar_lista({"rol": "admin_slep"}, 17, ARCHIVO, NOMBRE, aplicar=True)["aplicado"] is True


def test_archivo_grande_413(bd):
    bd()
    with pytest.raises(HTTPException) as e:
        svc.cargar_lista(COLEGIO, None, b"0" * (2 * 1024 * 1024 + 1), NOMBRE, aplicar=False)
    assert _codigo(e) == 413


def test_helpers_de_roles():
    assert roles.puede_cargar_lista_sae("Colegio") and roles.puede_cargar_lista_sae("UATP") and roles.puede_cargar_lista_sae("admin_slep")
    assert not roles.puede_cargar_lista_sae("Matriculador") and not roles.puede_cargar_lista_sae("Visualizador_SLEP")
    assert roles.puede_ver_resumen_sae("Planificacion_SLEP") and not roles.puede_ver_resumen_sae("Docente_Jefe")
    assert roles.puede_autorizar_excepcion_sae("Colegio") and not roles.puede_autorizar_excepcion_sae("UATP")
    assert roles.puede_solicitar_excepcion_sae("Matriculador") and roles.puede_solicitar_excepcion_sae("Docente_Jefe")


# --- resumen y exportacion ---
MATS = [
    ("24550424-1", "Juan", "Perez", "Activa", None),            # nuevo ya matriculado
    ("24596053-0", "Luis", "Rojas", "Pendiente Firma", "Por renovar"),  # se_va con pre-matricula abierta
    ("33333333-3", "Eva", "Diaz", "Activa", "Por renovar"),      # pre-matricula fuera de la lista
]


def test_resumen_colegio(bd):
    bd(vigente_sha="x", mats=MATS)
    r = svc.resumen_colegio(COLEGIO, 2027)
    c = r["conteos"]
    assert r["lista_no_cargada"] is False
    assert (c["continua"], c["nuevo"], c["se_va"]) == (2, 1, 1)
    assert c["ya_matriculados_o_renovados"] == 1 and c["nuevos_pendientes"] == 0
    assert c["se_va_con_prematricula_abierta"] == 1
    assert c["continua_sin_prematricula"] == 2
    assert [i["run"] for i in r["listas"]["prematriculas_fuera_de_lista"]] == ["33333333-3"]
    assert "apoderado" not in str(r)


def test_resumen_sin_lista_o_sin_tabla(bd):
    bd()
    assert svc.resumen_colegio(COLEGIO, 2027)["lista_no_cargada"] is True
    bd(tablas=False)
    assert svc.resumen_colegio(COLEGIO, 2027)["lista_no_cargada"] is True
    assert svc.resumen_slep({"rol": "UATP"}, 2027)["lista_no_cargada"] is True
    assert svc.listar_cargas(COLEGIO, 2027)["lista_no_cargada"] is True


def test_permisos_de_resumen(bd):
    bd(vigente_sha="x")
    for rol in ("Docente_Jefe",):
        with pytest.raises(HTTPException) as e:
            svc.resumen_colegio({"rol": rol, "id_establecimiento": 17}, 2027)
        assert _codigo(e) == 403
    with pytest.raises(HTTPException) as e:
        svc.resumen_colegio({"rol": "Matriculador", "id_establecimiento": 17, "alcance_cursos": [("2027", "x")]}, 2027)
    assert _codigo(e) == 403
    with pytest.raises(HTTPException) as e:
        svc.resumen_slep(COLEGIO, 2027)
    assert _codigo(e) == 403
    assert svc.resumen_colegio({"rol": "Matriculador", "id_establecimiento": 17}, 2027)["lista_no_cargada"] is False


def test_exportacion_sin_contactos_y_auditada(bd, monkeypatch):
    bd(vigente_sha="x", mats=MATS)
    registros = []
    monkeypatch.setattr(svc, "registrar_exportacion", lambda *a: registros.append(a))
    contenido = svc.exportar_resumen_xlsx(COLEGIO, 2027)
    libro = load_workbook(io.BytesIO(contenido))
    texto = " ".join(str(c.value) for h in libro.worksheets for fila in h.iter_rows() for c in fila if c.value)
    assert "a@b.cl" not in texto and "5490" not in texto and "Resumen" in libro.sheetnames
    assert registros and registros[0][1] == "resumen_sae" and registros[0][2] == "xlsx" and registros[0][3] == 17
