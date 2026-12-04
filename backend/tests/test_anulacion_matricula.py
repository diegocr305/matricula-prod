"""Anulacion de matricula: permisos, reglas, avisos y correo (BD simulada, SMTP falso, sin red)."""
import inspect
import pytest
from fastapi import HTTPException
from services import anulacion_matricula_service as svc
from services import aviso_service, email_service
from reglas_anulacion import validar_estado_anulable, validar_motivo

MOTIVO = "Se matriculo por error en el curso equivocado"


def _fila(estado="Activa", id_est=17, curso="1° Medio A", ejecutor=5):
    # id_matricula, id_estudiante, id_establecimiento, anio, curso, estado, ejecutor, nombres, apellido, colegio
    return (100, 10, id_est, 2027, curso, estado, ejecutor, "Ana", "Pérez", "Liceo Marítimo")


class Cur:
    def __init__(self, bd):
        self.bd = bd
        self.sql = bd.sqls
        self._res = None
        self.rowcount = 1

    def execute(self, sql, params=None):
        self.sql.append(sql)
        s = " ".join(sql.split())
        if s.startswith("SELECT 1 FROM matricula_anulacion_solicitud"):
            self._res = [(1,)] if self.bd.pendiente else []
        elif "FROM matricula m INNER JOIN estudiante" in s:
            self._res = [self.bd.fila] if self.bd.fila else []
        elif "FROM matricula_anulacion_solicitud WHERE id = %s FOR UPDATE" in s:
            self._res = [self.bd.solicitud] if self.bd.solicitud else []
        elif s.startswith("UPDATE matricula_anulacion_solicitud SET estado = 'aprobada'"):
            self._res = [(7, 6)] if self.bd.pendiente else []
        elif s.startswith("INSERT INTO matricula_anulacion_solicitud"):
            self._res = [(7,)]
        elif "FROM usuario u LEFT JOIN acceso_establecimiento" in s:
            self._res = [(1, "dir@slepvalparaiso.cl", "Colegio"), (2, "mat@slepvalparaiso.cl", "Matriculador")]
        elif "SELECT email_institucional FROM usuario" in s:
            self._res = [("func@slepvalparaiso.cl",)]
        else:
            self._res = []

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


class BD:
    def __init__(self, fila=None, pendiente=False, solicitud=None):
        self.fila, self.pendiente, self.solicitud = fila or _fila(), pendiente, solicitud
        self.sqls, self.commits, self.rollbacks = [], 0, 0


@pytest.fixture
def bd(monkeypatch):
    b = BD()
    monkeypatch.setattr(svc, "get_db_connection", lambda: Conn(b))
    monkeypatch.setattr(svc, "existe_tabla", lambda cur, t: True)
    monkeypatch.setattr(svc, "bloquear_estudiante", lambda cur, i: b.sqls.append("LOCK"))
    monkeypatch.setattr(svc, "exigir_curso_en_alcance", lambda u, a, c: None)
    return b


def _u(rol, id_usuario=1, est=17):
    return {"rol": rol, "id_usuario": id_usuario, "id_establecimiento": est, "sub": "x@slepvalparaiso.cl", "alcance_cursos": None}


def test_director_anula_con_motivo_y_avisa(bd):
    enviados = []
    class T:
        def add_task(self, fn, *a):
            enviados.append((fn, a))
    r = svc.anular_directo(100, MOTIVO, _u("Colegio"), T())
    assert r["estado"] == "Anulada" and bd.commits == 1
    assert any("SET estado = 'Anulada'" in s for s in bd.sqls)
    avisos = [s for s in bd.sqls if s.startswith("INSERT INTO aviso_usuario")]
    assert len(avisos) == 1  # ejecutor (5); el actor es 1
    assert len(enviados) == 1 and enviados[0][1][0] == ["func@slepvalparaiso.cl"]


def test_ti_anula_en_cualquier_colegio(bd):
    assert svc.anular_directo(100, MOTIVO, _u("admin_slep", est=None))["ok"]


@pytest.mark.parametrize("rol", ["Matriculador", "Docente_Jefe", "UATP", "Visualizador_SLEP", "Visualizador_Colegio", "Planificacion_SLEP"])
def test_otros_roles_no_anulan(bd, rol):
    with pytest.raises(HTTPException) as e:
        svc.anular_directo(100, MOTIVO, _u(rol))
    assert e.value.status_code == 403


@pytest.mark.parametrize("rol", ["UATP", "Visualizador_SLEP", "Visualizador_Colegio", "Colegio", "admin_slep"])
def test_solo_matriculador_y_docente_solicitan(bd, rol):
    with pytest.raises(HTTPException) as e:
        svc.solicitar(100, MOTIVO, _u(rol))
    assert e.value.status_code == 403


def test_otro_colegio_403(bd):
    bd.fila = _fila(id_est=99)
    with pytest.raises(HTTPException) as e:
        svc.anular_directo(100, MOTIVO, _u("Colegio"))
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        svc.solicitar(100, MOTIVO, _u("Matriculador"))
    assert e.value.status_code == 403


def test_fuera_de_alcance_de_curso_403(bd, monkeypatch):
    def fuera(u, a, c):
        raise HTTPException(status_code=403, detail="fuera")
    monkeypatch.setattr(svc, "exigir_curso_en_alcance", fuera)
    with pytest.raises(HTTPException) as e:
        svc.solicitar(100, MOTIVO, _u("Docente_Jefe"))
    assert e.value.status_code == 403 and bd.rollbacks == 1


def test_matricula_inexistente_404(bd):
    bd.fila = None
    with pytest.raises(HTTPException) as e:
        svc.anular_directo(100, MOTIVO, _u("Colegio"))
    assert e.value.status_code == 404


def test_motivo_corto_422(bd):
    with pytest.raises(HTTPException) as e:
        svc.anular_directo(100, "corto", _u("Colegio"))
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        validar_motivo("x" * 501)
    assert e.value.status_code == 422


@pytest.mark.parametrize("estado", ["Retirado", "Promovido", "Repitente", "Inactiva", "Trasladado"])
def test_estado_no_anulable_409(bd, estado):
    bd.fila = _fila(estado=estado)
    with pytest.raises(HTTPException) as e:
        svc.anular_directo(100, MOTIVO, _u("Colegio"))
    assert e.value.status_code == 409 and estado in e.value.detail


def test_ya_anulada_409():
    with pytest.raises(HTTPException) as e:
        validar_estado_anulable("Anulada")
    assert e.value.status_code == 409


def test_solicitar_crea_aviso_a_directores_y_doble_solicitud_409(bd):
    r = svc.solicitar(100, MOTIVO, _u("Matriculador", id_usuario=2))
    assert r["estado"] == "pendiente"
    assert len([s for s in bd.sqls if s.startswith("INSERT INTO aviso_usuario")]) == 1  # solo el Colegio
    bd.pendiente = True
    with pytest.raises(HTTPException) as e:
        svc.solicitar(100, MOTIVO, _u("Matriculador", id_usuario=2))
    assert e.value.status_code == 409


def test_aprobar_anula_y_avisa_a_solicitante_y_ejecutor(bd):
    bd.pendiente = True
    bd.solicitud = (7, 100, 17, 6, MOTIVO, "pendiente")
    r = svc.aprobar(7, _u("Colegio"))
    assert r["estado"] == "Anulada"
    assert any("SET estado = 'Anulada'" in s for s in bd.sqls)
    assert len([s for s in bd.sqls if s.startswith("INSERT INTO aviso_usuario")]) == 2  # ejecutor 5 y solicitante 6


def test_rechazar_no_anula_y_exige_motivo(bd):
    bd.solicitud = (7, 100, 17, 6, MOTIVO, "pendiente")
    with pytest.raises(HTTPException) as e:
        svc.rechazar(7, "no", _u("Colegio"))
    assert e.value.status_code == 422
    r = svc.rechazar(7, "No corresponde anular, el curso es correcto", _u("Colegio"))
    assert r["estado"] == "rechazada"
    assert not any("SET estado = 'Anulada'" in s for s in bd.sqls)
    assert any("SET estado = 'rechazada'" in s for s in bd.sqls)


def test_solicitud_ya_resuelta_409(bd):
    bd.solicitud = (7, 100, 17, 6, MOTIVO, "aprobada")
    with pytest.raises(HTTPException) as e:
        svc.aprobar(7, _u("Colegio"))
    assert e.value.status_code == 409


def test_nunca_borra_ni_toca_el_correlativo(bd):
    svc.anular_directo(100, MOTIVO, _u("Colegio"))
    for s in bd.sqls:
        assert "DELETE" not in s.upper()
    fuente = inspect.getsource(svc)
    assert "correlativo_service" not in fuente and "UPDATE correlativo" not in fuente
    assert "siguiente_correlativo_ede" not in fuente


def test_sin_migracion_503(monkeypatch):
    b = BD()
    monkeypatch.setattr(svc, "get_db_connection", lambda: Conn(b))
    monkeypatch.setattr(svc, "existe_tabla", lambda cur, t: False)
    for llamada in (lambda: svc.anular_directo(100, MOTIVO, _u("Colegio")),
                    lambda: svc.solicitar(100, MOTIVO, _u("Matriculador")),
                    lambda: svc.listar_pendientes(_u("Colegio")),
                    lambda: svc.aprobar(1, _u("Colegio"))):
        with pytest.raises(HTTPException) as e:
            llamada()
        assert e.value.status_code == 503 and "apply_anulacion_matricula_migration.py" in e.value.detail


def test_avisos_sin_tabla_vacio_y_marcar_503(monkeypatch):
    b = BD()
    monkeypatch.setattr(aviso_service, "get_db_connection", lambda: Conn(b))
    monkeypatch.setattr(aviso_service, "existe_tabla", lambda cur, t: False)
    u = _u("Colegio")
    assert aviso_service.listar_avisos(u) == [] and aviso_service.contar_no_leidos(u) == 0
    with pytest.raises(HTTPException) as e:
        aviso_service.marcar_leido(1, u)
    assert e.value.status_code == 503 and "apply_anulacion_matricula_migration.py" in e.value.detail


def test_avisos_solo_del_propio_usuario(monkeypatch):
    b = BD()
    monkeypatch.setattr(aviso_service, "get_db_connection", lambda: Conn(b))
    monkeypatch.setattr(aviso_service, "existe_tabla", lambda cur, t: True)
    aviso_service.listar_avisos(_u("Colegio", id_usuario=3))
    assert any("WHERE id_usuario = %s" in s for s in b.sqls)


class _SMTPFalso:
    enviados = []
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def login(self, *a): pass
    def send_message(self, msg): _SMTPFalso.enviados.append(msg)


def test_correo_sin_datos_sensibles(monkeypatch):
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "rem@slepvalparaiso.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "clave")
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", _SMTPFalso)
    monkeypatch.setattr(email_service.correo_limitador, "enviar", lambda msg, urgente=False: _SMTPFalso.enviados.append(msg))
    _SMTPFalso.enviados = []
    ok, _ = email_service.enviar_aviso_anulacion_matricula(["a@slepvalparaiso.cl"], "Ana Pérez", "Liceo", "1° Medio A", 2027, MOTIVO, "Dir", "anulada")
    assert ok and len(_SMTPFalso.enviados) == 1
    cuerpo = _SMTPFalso.enviados[0].get_body(("plain",)).get_content()
    assert "Ana Pérez" in cuerpo and MOTIVO in cuerpo
    ok, _ = email_service.enviar_aviso_solicitud_anulacion(["a@slepvalparaiso.cl"], "Ana Pérez", "Liceo", "1° Medio A", 2027, MOTIVO, "Mat")
    assert ok
    assert email_service.enviar_aviso_anulacion_matricula([], "a", "b", "c", 1, "m", "x")[0] is False


def test_helpers_de_rol():
    import roles
    assert roles.puede_anular_matricula("COLEGIO") and roles.puede_anular_matricula("admin_slep")
    assert roles.puede_solicitar_anulacion("matriculador") and roles.puede_solicitar_anulacion("Docente_Jefe")
    assert not roles.puede_anular_matricula("UATP") and not roles.puede_solicitar_anulacion("Colegio")