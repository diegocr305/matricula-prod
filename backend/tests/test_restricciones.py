"""Restricciones de personas sobre un estudiante: reglas puras, permisos por rol y colegio, y servicio con cursor simulado (sin BD)."""
from datetime import date, datetime

import psycopg2
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import apply_restriccion_persona_migration as mig
import reglas_restriccion as reglas
import roles
import security
from services import restriccion_service as svc

ANIO = date.today().year
HOY = date.today()
TODOS = ["admin_slep", "Admision_SLEP", "UATP", "Visualizador_SLEP", "Planificacion_SLEP",
         "Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio"]


def usuario(rol, id_est=17, alcance=None):
    return {"rol": rol, "id_usuario": 5, "sub": "x@slepvalparaiso.cl", "id_establecimiento": id_est, "alcance_cursos": alcance}


# ------------------------------ roles ----------------------------------------
def test_matriz_de_roles():
    ven = {r for r in TODOS if roles.puede_ver_restricciones(r)}
    gestionan = {r for r in TODOS if roles.puede_gestionar_restricciones(r)}
    assert ven == {"admin_slep", "Admision_SLEP", "Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio"}
    assert gestionan == {"admin_slep", "Admision_SLEP", "Colegio"}
    for central in ("UATP", "Visualizador_SLEP", "Planificacion_SLEP"):
        assert not roles.puede_ver_restricciones(central)


# ------------------------------ reglas puras ---------------------------------
def test_tipo_y_descripcion():
    assert reglas.validar_tipo(" No_Retirar ") == "no_retirar"
    with pytest.raises(HTTPException) as e:
        reglas.validar_tipo("otro_tipo")
    assert e.value.status_code == 422
    assert reglas.validar_descripcion("x" * 10) == "x" * 10
    assert reglas.validar_descripcion("x" * 500)
    for malo in ("corto", "x" * 501, "", None):
        with pytest.raises(HTTPException):
            reglas.validar_descripcion(malo)
    with pytest.raises(HTTPException):
        reglas.validar_motivo("breve")


def test_run_persona_normalizado():
    assert reglas.validar_run_persona("12.345.678-5") == "12345678-5"
    assert reglas.validar_run_persona("12345678-5") == "12345678-5"
    assert reglas.validar_run_persona("ab123456") == "AB12345-6"  # documento de extranjero
    for malo in ("", "12-3", "12.345.678-9", "ñandú"):
        with pytest.raises(HTTPException):
            reglas.validar_run_persona(malo)
    assert reglas.coincide_persona("12.345.678-5", "123456785")
    assert not reglas.coincide_persona("", "")


def test_vigencia():
    d, h = reglas.validar_vigencia(None, None, HOY)
    assert d == HOY and h is None
    d, h = reglas.validar_vigencia("2026-01-01", f"{ANIO + 1}-12-31", HOY)
    assert h == date(ANIO + 1, 12, 31)
    with pytest.raises(HTTPException):
        reglas.validar_vigencia("2026-05-10", "2026-05-01", HOY)
    with pytest.raises(HTTPException):
        reglas.validar_vigencia(None, "2001-01-01", HOY)
    with pytest.raises(HTTPException):
        reglas.validar_vigencia("no-fecha", None, HOY)


def test_estado_efectivo():
    assert reglas.estado_efectivo("vigente", date(2020, 1, 1), None, HOY) == "vigente"
    assert reglas.estado_efectivo("vigente", date(2020, 1, 1), date(2021, 1, 1), HOY) == "vencida"
    assert reglas.estado_efectivo("vigente", date(ANIO + 1, 1, 1), None, HOY) == "futura"
    assert reglas.estado_efectivo("revocada", date(2020, 1, 1), None, HOY) == "revocada"
    assert reglas.estado_efectivo("vigente", datetime(2020, 1, 1), HOY, HOY) == "vigente"


def test_respaldo_y_lista_ruts():
    assert reglas.extension_respaldo("orden.PDF") == ".pdf"
    with pytest.raises(HTTPException):
        reglas.extension_respaldo("orden.docx")
    assert reglas.lista_ruts(["12.345.678-5", "123456785", "", None]) == ["123456785"]
    with pytest.raises(HTTPException):
        reglas.lista_ruts([str(i) for i in range(501)])


def test_matricula_visible_y_vigente():
    assert reglas.matricula_visible("Retirado", ANIO, ANIO)
    assert not reglas.matricula_visible("Anulada", ANIO, ANIO)
    assert not reglas.matricula_visible("Activa", ANIO - 2, ANIO)
    assert reglas.matricula_vigente("Activa", ANIO + 1, ANIO)
    assert not reglas.matricula_vigente("Retirado", ANIO, ANIO)
    assert not reglas.matricula_vigente("Activa", ANIO - 1, ANIO)


# ------------------------------ autorización por colegio ---------------------
def _mat(id_est, estado="Activa", anio=ANIO, curso="8° Básico A"):
    return (id_est, anio, curso, estado)


def test_autorizar_colegio_propio_y_ajeno():
    svc._autorizar(usuario("Colegio", 17), [_mat(17)], gestionar=True)
    for gestionar in (True, False):
        with pytest.raises(HTTPException) as e:
            svc._autorizar(usuario("Colegio", 17), [_mat(18)], gestionar=gestionar)
        assert e.value.status_code == 404 and e.value.detail == svc.NO_ENCONTRADO
    with pytest.raises(HTTPException) as e:
        svc._autorizar(usuario("Colegio", None), [_mat(17)], gestionar=False)
    assert e.value.status_code == 404


def test_autorizar_central_opera_en_cualquier_colegio():
    for rol in ("admin_slep", "Admision_SLEP"):
        svc._autorizar(usuario(rol, None), [_mat(99)], gestionar=True)


def test_autorizar_ver_incluye_retirados_pero_gestionar_exige_vigente():
    svc._autorizar(usuario("Matriculador", 17), [_mat(17, "Retirado")], gestionar=False)
    with pytest.raises(HTTPException):
        svc._autorizar(usuario("Colegio", 17), [_mat(17, "Retirado")], gestionar=True)
    with pytest.raises(HTTPException):
        svc._autorizar(usuario("Colegio", 17), [_mat(17, "Anulada")], gestionar=False)


def test_autorizar_respeta_alcance_por_curso():
    from alcance_cursos import clave_curso
    alcance = frozenset({(ANIO, clave_curso("8° Básico A"))})
    svc._autorizar(usuario("Docente_Jefe", 17, alcance), [_mat(17, curso="8° Básico A")], gestionar=False)
    with pytest.raises(HTTPException) as e:
        svc._autorizar(usuario("Docente_Jefe", 17, alcance), [_mat(17, curso="8° Básico B")], gestionar=False)
    assert e.value.status_code == 404
    with pytest.raises(HTTPException):
        svc._autorizar(usuario("Docente_Jefe", 17, frozenset()), [_mat(17)], gestionar=False)

# ------------------------------ permisos de entrada del servicio -------------
class _Llego(Exception):
    """El permiso pasó y el servicio intentó abrir la BD."""


@pytest.fixture
def sin_bd(monkeypatch):
    def falsa(*a, **k):
        raise _Llego()
    monkeypatch.setattr(svc, "get_db_connection", falsa)


@pytest.mark.parametrize("rol", ["UATP", "Visualizador_SLEP", "Planificacion_SLEP"])
def test_nivel_central_sin_restricciones_403(sin_bd, rol):
    for llamada in (lambda: svc.listar_estudiante("12345678-5", usuario(rol)),
                    lambda: svc.marcas(["1"], usuario(rol)),
                    lambda: svc.obtener_documento(1, usuario(rol))):
        with pytest.raises(HTTPException) as e:
            llamada()
        assert e.value.status_code == 403


@pytest.mark.parametrize("rol", ["Matriculador", "Docente_Jefe", "Visualizador_Colegio", "UATP", "Visualizador_SLEP"])
def test_no_gestionan_403(sin_bd, rol):
    llamadas = (
        lambda: svc.crear("12345678-5", "9876543-3", "Persona Prueba", "no_retirar", "Orden del tribunal de familia", None, None, b"", None, usuario(rol)),
        lambda: svc.editar_vigencia(1, None, None, usuario(rol)),
        lambda: svc.revocar(1, "Se levantó la medida por resolución", usuario(rol)),
        lambda: svc.adjuntar_documento(1, b"x", "a.pdf", usuario(rol)),
    )
    for llamada in llamadas:
        with pytest.raises(HTTPException) as e:
            llamada()
        assert e.value.status_code == 403


@pytest.mark.parametrize("rol", ["Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio", "admin_slep", "Admision_SLEP"])
def test_quienes_ven_pasan_el_permiso(sin_bd, rol):
    with pytest.raises(_Llego):
        svc.listar_estudiante("12345678-5", usuario(rol))


@pytest.mark.parametrize("rol", ["Colegio", "admin_slep", "Admision_SLEP"])
def test_quienes_gestionan_pasan_el_permiso(sin_bd, rol):
    with pytest.raises(_Llego):
        svc.revocar(1, "Se levantó la medida por resolución", usuario(rol))


# ------------------------------ servicio con cursor simulado -----------------
class Cursor:
    """Responde por fragmento de SQL. reglas: lista de (fragmento, filas). Registra las sentencias."""
    def __init__(self, reglas_sql, falla_insert=None):
        self.reglas_sql, self.sql, self._res, self.falla_insert = reglas_sql, [], [], falla_insert

    def execute(self, sql, params=None):
        self.sql.append((sql, params))
        if self.falla_insert and sql.startswith("INSERT INTO restriccion_persona ("):
            raise self.falla_insert
        self._res = []
        for frag, filas in self.reglas_sql:
            if frag in sql:
                self._res = list(filas)
                break

    def fetchone(self):
        return self._res[0] if self._res else None

    def fetchall(self):
        return list(self._res)

    def close(self):
        pass


class Conexion:
    def __init__(self, cur):
        self.cur, self.commits, self.rollbacks = cur, 0, 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


def _fila(id_=1, estado="vigente", desde=date(2020, 1, 1), hasta=None, colegio=17, doc="restricciones/a.pdf"):
    return (id_, "no_retirar", "9876543-3", "Persona Prueba", "Orden del tribunal de familia", doc, desde, hasta,
            colegio, datetime(2026, 1, 1), estado, None, None)


@pytest.fixture
def montar(monkeypatch):
    def _montar(reglas_sql, tablas=True, falla_insert=None):
        cur = Cursor(reglas_sql, falla_insert)
        con = Conexion(cur)
        monkeypatch.setattr(svc, "get_db_connection", lambda: con)
        monkeypatch.setattr(svc, "existe_tabla", lambda c, t: tablas)
        return cur, con
    return _montar


BASE = [("FROM estudiante WHERE", [(10, "12345678-5")]), ("FROM matricula WHERE id_estudiante", [(17, ANIO, "8° Básico A", "Activa")])]


def test_listar_devuelve_vigentes_y_registra_acceso(montar):
    cur, con = montar(BASE + [("FROM restriccion_persona WHERE id_estudiante", [_fila(1), _fila(2, hasta=date(2021, 1, 1)), _fila(3, estado="revocada")])])
    out = svc.listar_estudiante("12.345.678-5", usuario("Colegio", 17))
    assert [r["id"] for r in out["restricciones"]] == [1]
    assert out["puede_gestionar"] is True and out["no_disponible"] is False
    inserciones = [s for s, _ in cur.sql if "INSERT INTO restriccion_persona_acceso" in s]
    assert len(inserciones) == 1 and con.commits == 1


def test_listar_historial_incluye_vencidas_y_revocadas(montar):
    cur, _ = montar(BASE + [("FROM restriccion_persona WHERE id_estudiante", [_fila(1), _fila(2, hasta=date(2021, 1, 1)), _fila(3, estado="revocada")])])
    out = svc.listar_estudiante("12345678-5", usuario("Visualizador_Colegio", 17), historial=True)
    assert [r["estado_efectivo"] for r in out["restricciones"]] == ["vigente", "vencida", "revocada"]
    assert out["puede_gestionar"] is False


def test_listar_sin_restricciones_no_registra_acceso(montar):
    cur, _ = montar(BASE + [("FROM restriccion_persona WHERE id_estudiante", [])])
    assert svc.listar_estudiante("12345678-5", usuario("Matriculador", 17))["restricciones"] == []
    assert not [s for s, _ in cur.sql if "INSERT INTO restriccion_persona_acceso" in s]


def test_listar_alumno_de_otro_colegio_es_404_uniforme(montar):
    montar([("FROM estudiante WHERE", [(10, "12345678-5")]), ("FROM matricula WHERE id_estudiante", [(18, ANIO, "8° Básico A", "Activa")])])
    with pytest.raises(HTTPException) as ajeno:
        svc.listar_estudiante("12345678-5", usuario("Colegio", 17))
    montar([("FROM estudiante WHERE", [])])
    with pytest.raises(HTTPException) as inexistente:
        svc.listar_estudiante("12345678-5", usuario("Colegio", 17))
    assert (ajeno.value.status_code, ajeno.value.detail) == (inexistente.value.status_code, inexistente.value.detail) == (404, svc.NO_ENCONTRADO)


def test_sin_migracion_lee_vacio_y_escribe_503(montar):
    montar([], tablas=False)
    out = svc.listar_estudiante("12345678-5", usuario("Colegio", 17))
    assert out["restricciones"] == [] and out["no_disponible"] is True
    assert svc.marcas(["12345678-5"], usuario("Colegio", 17)) == {"ruts": []}
    with pytest.raises(HTTPException) as e:
        svc.revocar(1, "Se levantó la medida por resolución", usuario("Colegio", 17))
    assert e.value.status_code == 503 and "apply_restriccion_persona_migration.py" in e.value.detail
    with pytest.raises(HTTPException) as e:
        svc.crear("12345678-5", "9876543-3", "Persona Prueba", "otra", "Medida de protección vigente", None, None, b"", None, usuario("Colegio", 17))
    assert e.value.status_code == 503


def test_crear_registra_en_el_colegio_del_director(montar):
    cur, con = montar(BASE + [("RETURNING id", [(77,)])])
    out = svc.crear("12345678-5", "9.876.543-3", "  Persona   Prueba ", "no_retirar", "Orden del tribunal de familia", None, None, b"", None, usuario("Colegio", 17))
    assert out == {"ok": True, "id": 77, "tiene_documento": False}
    sql, params = [x for x in cur.sql if x[0].startswith("INSERT INTO restriccion_persona (")][0]
    assert params[1] == "9876543-3" and params[2] == "Persona Prueba" and params[8] == 17 and params[9] == 5
    assert con.commits == 1


def test_crear_central_usa_colegio_de_la_matricula_mas_reciente(montar):
    cur, _ = montar([("FROM estudiante WHERE", [(10, "12345678-5")]),
                     ("FROM matricula WHERE id_estudiante", [(5, ANIO - 1, "7° Básico A", "Promovido"), (9, ANIO, "8° Básico A", "Activa")]),
                     ("RETURNING id", [(78,)])])
    svc.crear("12345678-5", "9876543-3", "Persona Prueba", "otra", "Medida de protección vigente", None, None, b"", None, usuario("Admision_SLEP", None))
    params = [x for x in cur.sql if x[0].startswith("INSERT INTO restriccion_persona (")][0][1]
    assert params[8] == 9


def test_crear_colegio_ajeno_404_y_no_escribe(montar):
    cur, con = montar([("FROM estudiante WHERE", [(10, "12345678-5")]), ("FROM matricula WHERE id_estudiante", [(18, ANIO, "8° Básico A", "Activa")])])
    with pytest.raises(HTTPException) as e:
        svc.crear("12345678-5", "9876543-3", "Persona Prueba", "otra", "Medida de protección vigente", None, None, b"", None, usuario("Colegio", 17))
    assert e.value.status_code == 404
    assert not [s for s, _ in cur.sql if s.startswith("INSERT")] and con.rollbacks == 1


def test_crear_duplicada_409_y_el_propio_alumno_422(montar):
    montar(BASE, falla_insert=psycopg2.errors.UniqueViolation())
    with pytest.raises(HTTPException) as e:
        svc.crear("12345678-5", "9876543-3", "Persona Prueba", "otra", "Medida de protección vigente", None, None, b"", None, usuario("Colegio", 17))
    assert e.value.status_code == 409
    montar(BASE)
    with pytest.raises(HTTPException) as e:
        svc.crear("12345678-5", "12345678-5", "Persona Prueba", "otra", "Medida de protección vigente", None, None, b"", None, usuario("Colegio", 17))
    assert e.value.status_code == 422


def test_revocar_y_editar(montar):
    cur, con = montar(BASE + [("SELECT id_estudiante, estado", [(10, "vigente", None, date(2020, 1, 1))])])
    assert svc.revocar(3, "Se levantó la medida por resolución", usuario("Colegio", 17))["estado"] == "revocada"
    assert any(s.startswith("UPDATE restriccion_persona SET estado = 'revocada'") for s, _ in cur.sql)
    cur, _ = montar(BASE + [("SELECT id_estudiante, estado", [(10, "vigente", None, date(2020, 1, 1))])])
    assert svc.editar_vigencia(3, None, f"{ANIO + 1}-12-31", usuario("Colegio", 17))["ok"]


def test_revocada_no_se_modifica_409_y_otro_colegio_404(montar):
    montar(BASE + [("SELECT id_estudiante, estado", [(10, "revocada", None, date(2020, 1, 1))])])
    with pytest.raises(HTTPException) as e:
        svc.revocar(3, "Se levantó la medida por resolución", usuario("Colegio", 17))
    assert e.value.status_code == 409
    montar([("SELECT id_estudiante, estado", [(10, "vigente", None, date(2020, 1, 1))]),
            ("FROM matricula WHERE id_estudiante", [(18, ANIO, "8° Básico A", "Activa")])])
    with pytest.raises(HTTPException) as e:
        svc.revocar(3, "Se levantó la medida por resolución", usuario("Colegio", 17))
    assert e.value.status_code == 404


def test_documento_registra_acceso(montar, monkeypatch):
    cur, con = montar(BASE + [("SELECT id_estudiante, documento_ruta", [(10, "restricciones/a.pdf")])])
    monkeypatch.setattr(svc.storage_service, "obtener_archivo_bytes", lambda r: (b"%PDF", "application/pdf", "a.pdf"))
    assert svc.obtener_documento(3, usuario("Matriculador", 17))[0] == b"%PDF"
    assert [p for s, p in cur.sql if "INSERT INTO restriccion_persona_acceso" in s][0][6] == "ver_documento"


def test_documento_404_uniforme_inexistente_y_colegio_ajeno(montar):
    montar([("SELECT id_estudiante, documento_ruta", [(10, "restricciones/a.pdf")]),
            ("FROM matricula WHERE id_estudiante", [(18, ANIO, "8° Básico A", "Activa")])])
    with pytest.raises(HTTPException) as ajeno:
        svc.obtener_documento(3, usuario("Colegio", 17))
    montar([("SELECT id_estudiante, documento_ruta", [])])
    with pytest.raises(HTTPException) as inexistente:
        svc.obtener_documento(999, usuario("Colegio", 17))
    assert (ajeno.value.status_code, ajeno.value.detail) == (inexistente.value.status_code, inexistente.value.detail) == (404, svc.RESTRICCION_NO_ENCONTRADA)


def test_marcas_filtra_por_colegio(montar):
    montar([("FROM restriccion_persona r", [(10, "123456785"), (11, "222222222")]),
            ("FROM matricula WHERE id_estudiante", [(17, ANIO, "8° Básico A", "Activa")])])
    assert svc.marcas(["12345678-5", "22222222-2"], usuario("Colegio", 17)) == {"ruts": ["123456785", "222222222"]}
    montar([("FROM restriccion_persona r", [(10, "123456785")]),
            ("FROM matricula WHERE id_estudiante", [(18, ANIO, "8° Básico A", "Activa")])])
    assert svc.marcas(["12345678-5"], usuario("Colegio", 17)) == {"ruts": []}


# ------------------------------ router: nunca 401 ----------------------------
@pytest.fixture
def cliente():
    from main import app
    c = TestClient(app)

    def como(rol, id_est=17):
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario(rol, id_est)
        return c
    c.como = como
    yield c
    app.dependency_overrides.clear()


@pytest.mark.parametrize("rol", ["UATP", "Visualizador_SLEP", "Planificacion_SLEP"])
def test_router_nivel_central_403(cliente, rol):
    c = cliente.como(rol, None)
    for r in (c.get("/restricciones/estudiante?rut=12345678-5"), c.post("/restricciones/marcas", json={"ruts": ["1"]}),
              c.get("/restricciones/1/documento")):
        assert r.status_code == 403
        assert "12345678" not in r.text


def test_router_matriculador_no_registra(cliente):
    r = cliente.como("Matriculador").post("/restricciones", data={
        "rut_estudiante": "12345678-5", "run_persona": "9876543-3", "nombre_persona": "Persona Prueba",
        "tipo": "otra", "descripcion": "Medida de protección vigente"})
    assert r.status_code == 403
    assert cliente.como("Docente_Jefe").post("/restricciones/1/revocar", json={"motivo": "Se levantó la medida"}).status_code == 403


def test_migracion_es_idempotente_y_con_rls():
    sql = " ".join(s for _, s in mig.SQL)
    assert sql.count("CREATE TABLE IF NOT EXISTS") == 2 and "ENABLE ROW LEVEL SECURITY" in sql
    assert "fn_auditoria_registro('id', 'ocultar')" in sql
    assert "'no_retirar','no_informar','prohibicion_acercamiento','otra'" in sql
    assert "BETWEEN 10 AND 500" in sql and "WHERE estado = 'vigente'" in sql
