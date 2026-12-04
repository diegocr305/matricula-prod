"""Alerta al colegio de origen: reglas, registro, notificación, permisos y que no se anule nada (BD simulada, SMTP falso)."""
import inspect
import re
import pytest
from fastapi import HTTPException
import reglas_alerta_otro_colegio as reglas
from services import alerta_otro_colegio_service as svc
from services import aviso_service, email_service, matricula_service


def _mp(id_m=1, anio=2027, estado="Activa", id_est=5, nombre="Colegio Origen"):
    # id_matricula, curso, nivel, cod_grado, anio, estado, id_establecimiento, nombre, rbd, ...
    return (id_m, "1° Medio A", "Media", 1, anio, estado, id_est, nombre, "1500", None, None, None)


# ---------------- reglas puras ----------------
def test_detecta_otro_colegio_mismo_anio_vigente():
    assert len(reglas.detectar_origenes([_mp()], 2027, 17)) == 1


def test_mismo_colegio_no_alerta():
    assert reglas.detectar_origenes([_mp(id_est=17)], 2027, 17) == []


def test_otro_anio_no_alerta():
    assert reglas.detectar_origenes([_mp(anio=2026)], 2027, 17) == []


@pytest.mark.parametrize("estado", ["Activa", "Pendiente Retiro", "Pendiente Firma"])
def test_estados_vigentes_alertan(estado):
    assert reglas.detectar_origenes([_mp(estado=estado)], 2027, 17)


@pytest.mark.parametrize("estado", ["Retirado", "Anulada", "Promovido", "Repitente"])
def test_estados_no_vigentes_no_alertan(estado):
    assert reglas.detectar_origenes([_mp(estado=estado)], 2027, 17) == []


def test_estado_inicial():
    assert reglas.estado_inicial(True) == "informativa"
    assert reglas.estado_inicial(False) == "abierta"


# ---------------- registrar_alertas ----------------
class Cur:
    def __init__(self, existentes=None, falla_insert=False):
        self.sql, self.params, self.existentes = [], [], set(existentes or [])
        self.falla_insert, self._res = falla_insert, None

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        self.sql.append(s)
        self.params.append(params)
        if s.startswith("INSERT INTO alerta_matricula_otro_colegio"):
            if self.falla_insert:
                raise RuntimeError("boom")
            par = (params[2], params[3])
            if par in self.existentes:
                self._res = []
            else:
                self.existentes.add(par)
                self._res = [(len(self.existentes),)]
        elif s.startswith("SELECT nombres, apellido_paterno"):
            self._res = [("Ana", "Pérez")]
        else:
            self._res = []

    def fetchone(self):
        return self._res[0] if self._res else None

    def fetchall(self):
        return self._res


def _reg(cur, previas=None, destino=17):
    return svc.registrar_alertas(cur, previas if previas is not None else [_mp()], 2027, destino, 10, 99, "1° Medio B", "Liceo Destino", 3)


def test_registrar_inserta_una_por_origen_e_idempotente(monkeypatch):
    monkeypatch.setattr(svc, "existe_tabla", lambda c, t: True)
    cur = Cur()
    r = _reg(cur, [_mp(1), _mp(2, id_est=6)])
    assert len(r) == 2 and r[0]["estado"] == "informativa"
    assert "RUN" not in str(r) and "run" not in "".join(r[0].keys())
    assert _reg(cur, [_mp(1), _mp(2, id_est=6)]) == []  # segunda vez: ON CONFLICT DO NOTHING


def test_registrar_sin_origenes_no_toca_la_bd(monkeypatch):
    cur = Cur()
    assert _reg(cur, [_mp(id_est=17)]) == [] and cur.sql == []


def test_tabla_ausente_no_rompe(monkeypatch):
    monkeypatch.setattr(svc, "existe_tabla", lambda c, t: False)
    cur = Cur()
    assert _reg(cur) == []
    assert not any(s.startswith("INSERT") for s in cur.sql)


def test_error_en_insert_no_rompe_la_matricula(monkeypatch):
    monkeypatch.setattr(svc, "existe_tabla", lambda c, t: True)
    cur = Cur(falla_insert=True)
    assert _reg(cur) == []
    assert "ROLLBACK TO SAVEPOINT alerta_otro_colegio" in cur.sql


# ---------------- notificar_origen ----------------
class CurN:
    def __init__(self):
        self.sql = []
        self._res = []

    def execute(self, sql, params=None):
        self.sql.append(" ".join(sql.split()))

    def fetchall(self):
        return self._res

    def close(self):
        pass


class ConnN:
    def __init__(self):
        self.cur = CurN()
        self.commits = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def close(self):
        pass


def test_notificar_avisa_a_colegio_y_matriculador_y_correo_solo_al_director(monkeypatch):
    conn = ConnN()
    monkeypatch.setattr(svc, "get_db_connection", lambda: conn)
    monkeypatch.setattr(svc, "existe_tabla", lambda c, t: True)
    pedidos = []

    def destinatarios(cur, id_est, roles_destino):
        pedidos.append((id_est, list(roles_destino)))
        return [{"id_usuario": 1, "correo": "dir@slepvalparaiso.cl", "rol": "Colegio"},
                {"id_usuario": 2, "correo": "mat@slepvalparaiso.cl", "rol": "Matriculador"}]
    avisos = []
    monkeypatch.setattr(aviso_service, "destinatarios_colegio", destinatarios)
    monkeypatch.setattr(aviso_service, "crear_aviso", lambda cur, u, tipo, t, m, **k: avisos.append((u, m)))
    correos = []
    monkeypatch.setattr(email_service, "enviar_aviso_alerta_otro_colegio", lambda *a: correos.append(a))
    alerta = {"id_alerta": 1, "anio": 2027, "estado": "informativa", "id_establecimiento_origen": 5, "colegio_origen": "O",
              "colegio_destino": "Liceo Destino", "curso_destino": "1° Medio B", "nombre_alumno": "Ana Pérez", "id_matricula_origen": 1}
    svc.notificar_origen([alerta])
    assert pedidos[0][0] == 5 and set(pedidos[0][1]) == {"Colegio", "Matriculador"}
    assert [u for u, _ in avisos] == [1, 2]
    assert correos[0][0] == ["dir@slepvalparaiso.cl"]
    assert all(not re.search(r"\d{7,8}-[\dkK]", m) for _, m in avisos)
    assert conn.commits == 1


def test_notificar_nunca_lanza(monkeypatch):
    def falla():
        raise RuntimeError("sin BD")
    monkeypatch.setattr(svc, "get_db_connection", falla)
    svc.notificar_origen([{"id_establecimiento_origen": 5}])
    svc.notificar_origen([])


def test_correo_con_smtp_falso_sin_run(monkeypatch):
    enviados = []
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "a@b.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "x")
    monkeypatch.setattr(email_service.correo_limitador, "enviar", lambda msg, urgente=False: enviados.append(msg))
    ok, _ = email_service.enviar_aviso_alerta_otro_colegio(["dir@slepvalparaiso.cl"], "Ana Pérez", "Liceo Destino", "1° Medio B", 2027)
    assert ok and len(enviados) == 1
    cuerpo = enviados[0].as_string() + str(enviados[0].get_body(("plain",)).get_content())
    assert "Liceo Destino" in cuerpo
    ok, _ = email_service.enviar_aviso_alerta_otro_colegio([], "Ana", "L", "c", 2027)
    assert not ok


# ---------------- permisos / resolver ----------------
class CurR:
    def __init__(self, fila):
        self.fila, self.sql = fila, []

    def execute(self, sql, params=None):
        self.sql.append(" ".join(sql.split()))

    def fetchone(self):
        return self.fila

    def close(self):
        pass


class ConnR:
    def __init__(self, fila):
        self.cur, self.commits, self.rollbacks = CurR(fila), 0, 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


def _u(rol, est=5):
    return {"rol": rol, "id_usuario": 1, "id_establecimiento": est}


def _bd(monkeypatch, fila=(5, "informativa"), tabla=True):
    c = ConnR(fila)
    monkeypatch.setattr(svc, "get_db_connection", lambda: c)
    monkeypatch.setattr(svc, "existe_tabla", lambda cur, t: tabla)
    return c


def test_director_de_origen_resuelve(monkeypatch):
    c = _bd(monkeypatch)
    assert svc.resolver(1, "Se habló con el otro colegio", _u("Colegio"))["estado"] == "resuelta"
    assert c.commits == 1


def test_ti_resuelve_en_cualquier_colegio(monkeypatch):
    _bd(monkeypatch)
    assert svc.resolver(1, "Gestionada por TI", _u("admin_slep", est=None))["ok"]


def test_director_de_otro_colegio_403(monkeypatch):
    _bd(monkeypatch)
    with pytest.raises(HTTPException) as e:
        svc.resolver(1, "Gestionada por otro", _u("Colegio", est=9))
    assert e.value.status_code == 403


@pytest.mark.parametrize("rol", ["UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Matriculador", "Docente_Jefe", "Visualizador_Colegio"])
def test_otros_roles_no_resuelven(monkeypatch, rol):
    _bd(monkeypatch)
    with pytest.raises(HTTPException) as e:
        svc.resolver(1, "Gestionada", _u(rol))
    assert e.value.status_code == 403


def test_nota_obligatoria_422_nunca_401(monkeypatch):
    _bd(monkeypatch)
    for nota in ("", "  ", "abc"):
        with pytest.raises(HTTPException) as e:
            svc.resolver(1, nota, _u("Colegio"))
        assert e.value.status_code == 422


def test_resolver_sin_migracion_503_y_ya_resuelta_409(monkeypatch):
    _bd(monkeypatch, tabla=False)
    with pytest.raises(HTTPException) as e:
        svc.resolver(1, "Gestionada ok", _u("Colegio"))
    assert e.value.status_code == 503 and "apply_alerta_otro_colegio_migration.py" in e.value.detail
    _bd(monkeypatch, fila=(5, "resuelta"))
    with pytest.raises(HTTPException) as e:
        svc.resolver(1, "Gestionada ok", _u("Colegio"))
    assert e.value.status_code == 409


def test_listados_sin_migracion_vacios(monkeypatch):
    _bd(monkeypatch, tabla=False)
    assert svc.listar_alertas() == []
    with pytest.raises(HTTPException) as e:
        svc.listar_alertas(estado="otra")
    assert e.value.status_code == 422


def test_endpoints_de_lectura_usan_pestana_seguimiento_y_resolver_exige_escritura():
    from routers import alertas_matricula as r
    from security import verificar_escritura
    deps = {}
    for ruta in r.router.routes:
        deps[ruta.path] = [d.call for d in ruta.dependant.dependencies]
    assert verificar_escritura in deps["/alertas-matricula/{id_alerta}/resolver"]
    assert deps["/alertas-matricula/otro-colegio"] and verificar_escritura not in deps["/alertas-matricula/otro-colegio"]


def test_mias_solo_para_perfiles_de_colegio(monkeypatch):
    from routers import alertas_matricula as r
    with pytest.raises(HTTPException) as e:
        r.mias(usuario={"rol": "UATP", "id_establecimiento": None})
    assert e.value.status_code == 403
    monkeypatch.setattr(svc, "listar_alertas", lambda estado, anio, est: ("ok", est))
    assert r.mias(usuario={"rol": "Colegio", "id_establecimiento": 5}) == ("ok", 5)


# ---------------- duplicados: solo lectura ----------------
def test_duplicados_sql_sin_escritura(monkeypatch):
    capturado = []

    class C:
        def execute(self, sql, params=None):
            capturado.append(sql)

        def fetchall(self):
            return []

        def close(self):
            pass

    class K:
        def cursor(self):
            return C()

        def close(self):
            pass
    monkeypatch.setattr(svc, "get_db_connection", lambda: K())
    assert svc.listar_duplicados_vigentes(2027) == []
    sql = capturado[0].upper()
    for prohibido in ("INSERT", "UPDATE", "DELETE", "DROP", "ALTER"):
        assert prohibido not in sql
    assert "COUNT(DISTINCT ID_ESTABLECIMIENTO) > 1" in sql


# ---------------- no se anula nada ----------------
def test_crear_matricula_conserva_unico_update_a_retirado_y_no_anula_por_la_alerta():
    src = inspect.getsource(matricula_service.crear_nueva_matricula_db)
    assert src.count("SET estado = 'Retirado'") == 1
    assert "registrar_alertas" in src
    assert src.index("bloquear_estudiante") < src.index("pg_advisory_xact_lock")
    modulo = inspect.getsource(svc)
    for prohibido in ("UPDATE matricula ", "'Retirado'", "'Anulada'", "DELETE"):
        assert prohibido not in modulo
