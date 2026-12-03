"""Permisos de /firma y firma en el guardado de asistencia. Sin BD ni red (servicios simulados + TestClient)."""
from datetime import date

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import security
from services import asistencia_diaria_service as ads
from services import firma_service

PUEDEN = ["Colegio", "Matriculador", "Docente_Jefe"]
NO_PUEDEN = ["Visualizador_Colegio", "UATP", "Visualizador_SLEP", "Planificacion_SLEP"]


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    monkeypatch.setattr(firma_service, "estado_firma", lambda u: {"migracion_aplicada": False})
    monkeypatch.setattr(firma_service, "registrar_run", lambda u, run: {"ok": True})
    monkeypatch.setattr(firma_service, "cambiar_run_ti", lambda u, i, run: {"ok": True})
    monkeypatch.setattr(firma_service, "enrolar_totp_iniciar", lambda u: {"secreto": "X"})
    monkeypatch.setattr(firma_service, "enrolar_totp_confirmar", lambda u, c: {"ok": True})
    monkeypatch.setattr(firma_service, "revocar_totp", lambda u, i=None: {"ok": True})
    monkeypatch.setattr(firma_service, "firmas_provisorias", lambda u: [])
    monkeypatch.setattr(firma_service, "ratificar_firma", lambda u, i, c: {"ok": True, "estado": "ratificada"})
    c = TestClient(app)

    def como(rol):
        usuario = {"sub": "a@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": 17, "alcance_cursos": None}
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
        return c
    c.como = como
    yield c
    app.dependency_overrides.clear()


@pytest.mark.parametrize("rol", PUEDEN)
def test_quienes_toman_asistencia_pueden_firmar(cliente, rol):
    c = cliente.como(rol)
    assert c.get("/firma/estado").status_code == 200
    assert c.post("/firma/run", json={"run": "1-9"}).status_code == 200
    assert c.post("/firma/totp/iniciar").status_code == 200
    assert c.post("/firma/totp/confirmar", json={"codigo": "123456"}).status_code == 200
    assert c.delete("/firma/totp").status_code == 200


@pytest.mark.parametrize("rol", NO_PUEDEN)
def test_los_demas_reciben_403(cliente, rol):
    c = cliente.como(rol)
    assert c.get("/firma/estado").status_code == 403
    assert c.post("/firma/run", json={"run": "1-9"}).status_code == 403
    assert c.post("/firma/totp/iniciar").status_code == 403
    assert c.post("/firma/totp/confirmar", json={"codigo": "123456"}).status_code == 403
    assert c.delete("/firma/totp").status_code == 403


@pytest.mark.parametrize("rol", PUEDEN + NO_PUEDEN)
def test_solo_ti_cambia_run_o_revoca_ajeno(cliente, rol):
    c = cliente.como(rol)
    assert c.put("/firma/run/3", json={"run": "1-9"}).status_code == 403
    assert c.delete("/firma/totp/3").status_code == 403


def test_ti_gestiona_run_y_revoca_ajeno(cliente):
    c = cliente.como("admin_slep")
    assert c.put("/firma/run/3", json={"run": "1-9"}).status_code == 200
    assert c.delete("/firma/totp/3").status_code == 200
    assert c.get("/firma/estado").status_code == 403  # TI no firma


# ------------------------------------------------------------------ guardar_asistencia con firma
class _Cur:
    def __init__(self):
        self.sql = []
        self.rowcount = 0

    def execute(self, sql, params=None):
        self.sql.append(sql)

    def fetchone(self):
        return None

    def fetchall(self):
        return []

    def close(self):
        pass


class _Conn:
    def __init__(self):
        self.cur = _Cur()
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


CURSO = {"id_curso": 7, "id_establecimiento": 17, "anio": 2027}
LISTA = [{"id_estudiante": 1, "estado": "P"}, {"id_estudiante": 2, "estado": "A"}]
HOY = date(2027, 5, 10)
USUARIO = {"id_usuario": 9, "rol": "Docente_Jefe", "sub": "p@slepvalparaiso.cl"}


@pytest.fixture
def guardado(monkeypatch):
    conn = _Conn()
    estado = {"vigente": None, "disponible": False, "registrada": [], "verificada": None}
    monkeypatch.setattr(ads, "get_db_connection", lambda: conn)
    monkeypatch.setattr(ads, "exigir_tablas", lambda cur, *t: (_ for _ in ()).throw(HTTPException(503, "falta apply_firma_docente_migration.py"))
                        if ("firma_asistencia" in t and not estado["disponible"]) else None)
    monkeypatch.setattr(ads, "_contexto", lambda cur, curso: {})
    monkeypatch.setattr(ads, "_motivo", lambda ctx, curso, fecha: None)
    monkeypatch.setattr(ads, "_lectivos_previos", lambda ctx, curso, hoy: [])
    monkeypatch.setattr(ads.reglas, "razon_no_editable", lambda *a, **k: None)
    monkeypatch.setattr(ads, "alumnos_del_curso_en_fecha", lambda cur, curso, fecha: [{"id_estudiante": 1}, {"id_estudiante": 2}])
    monkeypatch.setattr("psycopg2.extras.execute_values", lambda cur, sql, filas: None)
    monkeypatch.setattr(ads.firma_service, "firma_vigente", lambda cur, i, f, b=0: estado["vigente"])
    monkeypatch.setattr(ads.firma_service, "verificar_firma",
                        lambda u, via, codigo: estado.__setitem__("verificada", (via, codigo)) or {"via": via, "run": "1-9"})
    monkeypatch.setattr(ads.firma_service, "registrar_firma",
                        lambda cur, curso, fecha, bloque, lista, u, via, run: estado["registrada"].append((via, run)))
    monkeypatch.delenv("FIRMA_OBLIGATORIA", raising=False)
    return conn, estado


def test_sin_codigo_y_sin_migracion_guarda_como_antes(guardado):
    conn, estado = guardado
    r = ads.guardar_asistencia(CURSO, HOY, LISTA, USUARIO, HOY)
    assert r["ok"] and r["firmada"] is False and conn.commits == 1 and not estado["registrada"]


def test_sin_codigo_con_obligatoria_false_guarda(guardado):
    conn, estado = guardado
    estado["disponible"] = True
    assert ads.guardar_asistencia(CURSO, HOY, LISTA, USUARIO, HOY)["firmada"] is False


def test_sin_codigo_con_obligatoria_true_responde_422(guardado, monkeypatch):
    conn, estado = guardado
    estado["disponible"] = True
    monkeypatch.setenv("FIRMA_OBLIGATORIA", "true")
    with pytest.raises(HTTPException) as e:
        ads.guardar_asistencia(CURSO, HOY, LISTA, USUARIO, HOY)
    assert e.value.status_code == 422 and conn.commits == 0 and conn.rollbacks == 1


def test_editar_asistencia_firmada_sin_codigo_responde_409(guardado, monkeypatch):
    conn, estado = guardado
    estado["disponible"] = True
    estado["vigente"] = {"firmante": "Ana", "via": "mineduc"}
    for obligatoria in ("false", "true"):
        monkeypatch.setenv("FIRMA_OBLIGATORIA", obligatoria)
        with pytest.raises(HTTPException) as e:
            ads.guardar_asistencia(CURSO, HOY, LISTA, USUARIO, HOY)
        assert e.value.status_code == 409 and "firmar de nuevo" in e.value.detail
    assert conn.commits == 0


def test_con_codigo_verifica_y_firma_en_la_misma_transaccion(guardado):
    conn, estado = guardado
    estado["disponible"] = True
    estado["vigente"] = {"firmante": "Ana", "via": "mineduc"}  # reemplazo: con código se permite
    r = ads.guardar_asistencia(CURSO, HOY, LISTA, USUARIO, HOY, firma={"via": "mineduc", "codigo": "482913"})
    assert r["firmada"] is True and r["firma_via"] == "mineduc"
    assert estado["verificada"] == ("mineduc", "482913") and estado["registrada"] == [("mineduc", "1-9")]
    assert conn.commits == 1


def test_con_codigo_y_sin_migracion_responde_503(guardado):
    conn, estado = guardado
    with pytest.raises(HTTPException) as e:
        ads.guardar_asistencia(CURSO, HOY, LISTA, USUARIO, HOY, firma={"via": "mineduc", "codigo": "482913"})
    assert e.value.status_code == 503 and "apply_firma_docente_migration.py" in e.value.detail
    assert estado["verificada"] is None and conn.commits == 0


def test_codigo_invalido_no_guarda_nada(guardado, monkeypatch):
    conn, estado = guardado
    estado["disponible"] = True

    def rechaza(u, via, codigo):
        raise HTTPException(401, "El código no es válido.")
    monkeypatch.setattr(ads.firma_service, "verificar_firma", rechaza)
    with pytest.raises(HTTPException):
        ads.guardar_asistencia(CURSO, HOY, LISTA, USUARIO, HOY, firma={"via": "mineduc", "codigo": "000000"})
    assert conn.commits == 0 and not estado["registrada"]


def test_el_codigo_se_verifica_sin_conexion_abierta(guardado, monkeypatch):
    conn, estado = guardado
    estado["disponible"] = True
    abiertas = {"n": 0, "durante": None}
    class _ConnRastreada(type(conn)):
        pass
    original_cerrar = type(conn).close
    monkeypatch.setattr(ads, "get_db_connection", lambda: abiertas.__setitem__("n", abiertas["n"] + 1) or conn)
    monkeypatch.setattr(type(conn), "close", lambda self: abiertas.__setitem__("n", abiertas["n"] - 1))
    def verifica(u, via, codigo):
        abiertas["durante"] = abiertas["n"]
        return {"via": via, "run": "1-9"}
    monkeypatch.setattr(ads.firma_service, "verificar_firma", verifica)
    r = ads.guardar_asistencia(CURSO, HOY, LISTA, USUARIO, HOY, firma={"via": "mineduc", "codigo": "482913"})
    assert r["firmada"] is True and abiertas["durante"] == 0 and conn.commits == 1


def test_el_modelo_no_expone_el_codigo_en_repr():
    from routers.academico import AsistenciaDiaIn
    m = AsistenciaDiaIn(curso_id=1, fecha=HOY, alumnos=[], firma_via="mineduc", codigo_firma="482913")
    assert "482913" not in repr(m) and "482913" not in str(m)

@pytest.mark.parametrize("rol", PUEDEN)
def test_firmantes_listan_y_ratifican_provisorias(cliente, rol):
    c = cliente.como(rol)
    assert c.get("/firma/provisorias").status_code == 200
    assert c.post("/firma/10/ratificar", json={"codigo": "123456"}).status_code == 200


@pytest.mark.parametrize("rol", NO_PUEDEN)
def test_los_demas_no_listan_ni_ratifican_provisorias(cliente, rol):
    c = cliente.como(rol)
    assert c.get("/firma/provisorias").status_code == 403
    assert c.post("/firma/10/ratificar", json={"codigo": "123456"}).status_code == 403
