"""Solicitudes de acceso del Director/a a UATP: permisos, reglas, aprobacion, avisos y correo.
BD simulada, correo y limitador falsos: no hay red ni envios reales."""
import datetime
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
import security
from services import admin_usuarios_service as usuarios
from services import aviso_service, email_service, modulo_academico
from services import solicitud_acceso_service as svc

DIRECTOR = {"rol": "Colegio", "id_usuario": 5, "id_establecimiento": 17, "sub": "dir@slepvalparaiso.cl", "nombre": "Dora Directora"}
UATP = {"rol": "UATP", "id_usuario": 2, "id_establecimiento": None, "sub": "uatp@slepvalparaiso.cl"}
TI = {"rol": "admin_slep", "id_usuario": 1, "id_establecimiento": None, "sub": "ti@slepvalparaiso.cl"}
PERSONA = {"nombre": "Ana Soto", "correo": "Ana.Soto@slepvalparaiso.cl", "funcion": "encargado_sae"}


class BD:
    def __init__(self):
        self.tablas = {"acceso_solicitud", "aviso_usuario"}
        self.rol_de = {}            # correo -> rol en usuario
        self.accesos = set()        # correos con acceso al colegio
        self.pendientes = set()     # correos con solicitud pendiente
        self.cursos = []            # (anio, curso, cod_tipo) existentes
        self.solicitud = None       # fila para FOR UPDATE de aprobar/rechazar
        self.cancelable = None      # (id_est, id_solicitante, estado)
        self.sqls, self.params = [], []
        self.commits = self.rollbacks = 0
        self.ids = 0

    def ejecutados(self, fragmento):
        return [(s, p) for s, p in zip(self.sqls, self.params) if fragmento in s]


class Cur:
    def __init__(self, bd):
        self.bd = bd
        self._res = []
        self.rowcount = 1

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        bd = self.bd
        bd.sqls.append(s)
        bd.params.append(params)
        self._res = []
        if "to_regclass" in s:
            self._res = [(str(params[0]).split(".")[-1] in bd.tablas,)]
        elif s.startswith("SELECT rol FROM usuario WHERE lower(email_institucional)"):
            rol = bd.rol_de.get(params[0])
            self._res = [(rol,)] if rol else []
        elif "FROM acceso_establecimiento WHERE lower(correo)" in s:
            self._res = [(1,)] if params[0] in bd.accesos else []
        elif "FROM acceso_solicitud WHERE lower(correo)" in s:
            self._res = [(1,)] if params[0] in bd.pendientes else []
        elif "FROM matricula WHERE id_establecimiento" in s:
            self._res = list(bd.cursos)
        elif "FROM oferta_educativa" in s:
            self._res = list(getattr(bd, "oferta", []))
        elif s.startswith("INSERT INTO acceso_solicitud"):
            bd.ids += 1
            self._res = [(bd.ids,)]
        elif s.startswith("SELECT id_usuario, rol FROM usuario WHERE activo"):
            self._res = [(2, "UATP"), (1, "admin_slep"), (9, "Colegio")]
        elif s.startswith("SELECT nombre, rbd FROM establecimiento"):
            self._res = [("Liceo Maritimo", "1520")]
        elif s.startswith("SELECT id_establecimiento, id_solicitante, estado FROM acceso_solicitud"):
            self._res = [bd.cancelable] if bd.cancelable else []
        elif "FROM acceso_solicitud WHERE id = %s FOR UPDATE" in s:
            self._res = [bd.solicitud] if bd.solicitud else []
        elif s.startswith("SELECT email_institucional FROM usuario WHERE id_usuario"):
            self._res = [("dir@slepvalparaiso.cl",)]

    def fetchone(self):
        return self._res[0] if self._res else None

    def fetchall(self):
        return list(self._res)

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
    datos = BD()
    monkeypatch.setattr(modulo_academico, "_TABLAS_EXISTENTES", set())
    monkeypatch.setattr(svc, "get_db_connection", lambda: Conn(datos))
    return datos


@pytest.fixture
def correos(monkeypatch):
    """Sustituye el correo: ni el servicio ni el limitador pueden enviar nada real."""
    llamadas = []
    monkeypatch.setattr(email_service, "enviar_aviso_resultado_solicitud_acceso", lambda *a: llamadas.append(a) or (True, "ok"))
    from services import correo_limitador

    def _prohibido(*a, **k):
        raise AssertionError("no debe enviarse correo real")
    monkeypatch.setattr(correo_limitador, "enviar", _prohibido)
    return llamadas


def _fila_solicitud(estado="pendiente", rol="Matriculador", cursos="[]"):
    # id_establecimiento, id_solicitante, nombre, correo, rol_solicitado, cursos, estado
    return (17, 5, "Ana Soto", "ana.soto@slepvalparaiso.cl", rol, cursos, estado)


# ------------------------------------------------------------------ crear
def test_director_crea_dos_personas_y_avisa_a_uatp_y_ti(bd, correos):
    r = svc.crear_solicitudes(DIRECTOR, [PERSONA, {"nombre": "Luis Mora", "correo": "luis.mora@slepvalparaiso.cl", "funcion": "inspectoria"}])
    assert r["creadas"] == 2 and r["ids"] == [1, 2]
    inserts = bd.ejecutados("INSERT INTO acceso_solicitud")
    assert len(inserts) == 2
    assert inserts[0][1][0] == 17 and inserts[0][1][1] == 5          # colegio y solicitante del JWT
    assert inserts[0][1][3] == "ana.soto@slepvalparaiso.cl"          # correo normalizado
    assert inserts[0][1][5] == "Matriculador" and inserts[1][1][5] == "Visualizador_Colegio"
    avisos = bd.ejecutados("INSERT INTO aviso_usuario")
    assert sorted(p[0] for _s, p in avisos) == [1, 2]                # UATP y TI, no el Colegio
    assert all(p[1] == "solicitud_acceso_nueva" and p[5] == "/usuarios?pestana=solicitudes" for _s, p in avisos)
    assert bd.commits == 1 and correos == []


def test_el_colegio_siempre_es_el_del_jwt(bd):
    svc.crear_solicitudes(DIRECTOR, [dict(PERSONA, id_establecimiento=99)])
    assert bd.ejecutados("INSERT INTO acceso_solicitud")[0][1][0] == 17


@pytest.mark.parametrize("rol", ["Matriculador", "Docente_Jefe", "Visualizador_Colegio", "UATP", "admin_slep", "Visualizador_SLEP"])
def test_solo_el_director_solicita(bd, rol):
    with pytest.raises(HTTPException) as e:
        svc.crear_solicitudes({"rol": rol, "id_usuario": 3, "id_establecimiento": 17}, [PERSONA])
    assert e.value.status_code == 403 and e.value.status_code != 401
    assert bd.ejecutados("INSERT INTO acceso_solicitud") == []


def test_409_correo_de_nivel_central(bd):
    bd.rol_de["ana.soto@slepvalparaiso.cl"] = "UATP"
    with pytest.raises(HTTPException) as e:
        svc.crear_solicitudes(DIRECTOR, [PERSONA])
    assert e.value.status_code == 409 and bd.rollbacks == 1


def test_409_ya_tiene_acceso(bd):
    bd.accesos.add("ana.soto@slepvalparaiso.cl")
    with pytest.raises(HTTPException) as e:
        svc.crear_solicitudes(DIRECTOR, [PERSONA])
    assert e.value.status_code == 409 and "acceso" in e.value.detail


def test_409_solicitud_pendiente_duplicada(bd):
    bd.pendientes.add("ana.soto@slepvalparaiso.cl")
    with pytest.raises(HTTPException) as e:
        svc.crear_solicitudes(DIRECTOR, [PERSONA])
    assert e.value.status_code == 409 and "pendiente" in e.value.detail


def test_todo_o_nada_si_la_segunda_persona_falla(bd):
    bd.accesos.add("luis.mora@slepvalparaiso.cl")
    with pytest.raises(HTTPException):
        svc.crear_solicitudes(DIRECTOR, [PERSONA, {"nombre": "Luis Mora", "correo": "luis.mora@slepvalparaiso.cl", "funcion": "otra"}])
    assert bd.ejecutados("INSERT INTO acceso_solicitud") == [] and bd.commits == 0


def test_422_curso_inexistente(bd):
    bd.cursos = [(2027, "1° Medio A", 310)]
    persona = {"nombre": "Pia Rios", "correo": "pia.rios@slepvalparaiso.cl", "funcion": "profesor_jefe", "cursos": [{"anio": 2027, "curso": "8° Basico Z"}]}
    with pytest.raises(HTTPException) as e:
        svc.crear_solicitudes(DIRECTOR, [persona])
    assert e.value.status_code == 422


def test_curso_existente_se_guarda(bd):
    bd.cursos = [(2027, "1° Medio A", 310)]
    persona = {"nombre": "Pia Rios", "correo": "pia.rios@slepvalparaiso.cl", "funcion": "profesor_jefe", "cursos": [{"anio": 2027, "curso": "1° Medio A"}]}
    svc.crear_solicitudes(DIRECTOR, [persona])
    p = bd.ejecutados("INSERT INTO acceso_solicitud")[0][1]
    assert p[5] == "Docente_Jefe" and '"1° Medio A"' in p[6] or "1\\u00b0" in p[6]


@pytest.mark.parametrize("funcion", ["encargado_sae", "encargado_matricula", "inspectoria", "solo_consulta", "otra"])
def test_sin_cursos_del_anio_se_solicitan_los_perfiles_que_no_los_exigen(bd, funcion):
    """RBD 1518: sin matriculas 2027 ni estructura, igual se puede pedir todo perfil que no exige cursos."""
    bd.cursos = []
    r = svc.crear_solicitudes(DIRECTOR, [{"nombre": "Luis Mora", "correo": "luis.mora@slepvalparaiso.cl", "funcion": funcion}])
    assert r["creadas"] == 1


def test_profesor_jefe_puede_pedir_cursos_de_la_estructura_sin_matriculas_del_anio(bd):
    """Los cursos de la oferta educativa del anio (proceso anual) cuentan aunque aun no haya matriculas."""
    bd.cursos = []
    bd.tablas.add("oferta_educativa")
    bd.oferta = [(2027, "1° Medio A", 310)]
    persona = {"nombre": "Pia Rios", "correo": "pia.rios@slepvalparaiso.cl", "funcion": "profesor_jefe", "cursos": [{"anio": 2027, "curso": "1° Medio A"}]}
    assert svc.crear_solicitudes(DIRECTOR, [persona])["creadas"] == 1


def test_422_docente_jefe_sin_cursos(bd):
    with pytest.raises(HTTPException) as e:
        svc.crear_solicitudes(DIRECTOR, [{"nombre": "Pia Rios", "correo": "pia.rios@slepvalparaiso.cl", "funcion": "profesor_jefe"}])
    assert e.value.status_code == 422


def test_sin_tabla_escritura_503_nombra_el_script(bd):
    bd.tablas.clear()
    with pytest.raises(HTTPException) as e:
        svc.crear_solicitudes(DIRECTOR, [PERSONA])
    assert e.value.status_code == 503 and "apply_solicitud_acceso_migration.py" in e.value.detail


def test_sin_tabla_lectura_degrada(bd):
    bd.tablas.clear()
    assert svc.listar_mias(DIRECTOR) == {"items": [], "no_disponible": True}
    r = svc.listar_bandeja()
    assert r["items"] == [] and r["no_disponible"] is True


def test_sin_tabla_de_avisos_igual_crea_la_solicitud(bd):
    bd.tablas.discard("aviso_usuario")
    assert svc.crear_solicitudes(DIRECTOR, [PERSONA])["creadas"] == 1
    assert bd.ejecutados("INSERT INTO aviso_usuario") == []


# ------------------------------------------------------------------ aprobar
def test_aprobar_como_uatp_crea_el_acceso_y_marca_aprobada(bd, correos, monkeypatch):
    bd.solicitud = _fila_solicitud(rol="Matriculador")
    llamado = {}
    monkeypatch.setattr(usuarios, "crear_acceso", lambda actor, datos, cur=None: llamado.update(actor=actor, datos=datos) or {"id": 44, "rol": datos["rol"]})
    r = svc.aprobar(UATP, 7)
    assert llamado["datos"] == {"correo": "ana.soto@slepvalparaiso.cl", "id_establecimiento": 17, "rol": "Matriculador", "cursos": []}
    assert llamado["actor"] is UATP
    assert r["estado"] == "aprobada" and r["id_acceso"] == 44
    upd = bd.ejecutados("SET estado = 'aprobada'")[0][1]
    assert upd[0] == "Matriculador" and upd[1] == 2 and upd[2] == 44
    assert len(correos) == 1 and correos[0][4] == "aprobada"
    aviso = bd.ejecutados("INSERT INTO aviso_usuario")[0][1]
    assert aviso[0] == 5 and aviso[1] == "solicitud_acceso_resuelta"


def test_aprobar_como_ti_con_otro_perfil_y_cursos(bd, correos, monkeypatch):
    bd.solicitud = _fila_solicitud(rol="Matriculador", cursos='[{"anio": 2027, "curso": "1° Medio A"}]')
    llamado = {}
    monkeypatch.setattr(usuarios, "crear_acceso", lambda actor, datos, cur=None: llamado.update(datos=datos) or {"id": 45})
    svc.aprobar(TI, 7, rol_override="Visualizador_Colegio")
    assert llamado["datos"]["rol"] == "Visualizador_Colegio" and llamado["datos"]["cursos"] == []


def test_aprobar_conserva_los_cursos_si_el_perfil_los_acepta(bd, correos, monkeypatch):
    bd.solicitud = _fila_solicitud(rol="Docente_Jefe", cursos='[{"anio": 2027, "curso": "1° Medio A"}]')
    llamado = {}
    monkeypatch.setattr(usuarios, "crear_acceso", lambda actor, datos, cur=None: llamado.update(datos=datos) or {"id": 46})
    svc.aprobar(UATP, 7)
    assert llamado["datos"]["cursos"] == [{"anio": 2027, "curso": "1° Medio A"}]


def test_aprobar_con_crear_acceso_409_deja_la_solicitud_pendiente(bd, correos, monkeypatch):
    bd.solicitud = _fila_solicitud()

    def _falla(actor, datos, cur=None):
        raise HTTPException(status_code=409, detail="Ese correo ya tiene acceso a este establecimiento; edítelo.")
    monkeypatch.setattr(usuarios, "crear_acceso", _falla)
    with pytest.raises(HTTPException) as e:
        svc.aprobar(UATP, 7)
    assert e.value.status_code == 409
    assert bd.ejecutados("SET estado = 'aprobada'") == [] and bd.commits == 0 and bd.rollbacks == 1 and correos == []


def test_aprobar_dos_veces_da_409(bd, monkeypatch):
    bd.solicitud = _fila_solicitud(estado="aprobada")
    monkeypatch.setattr(usuarios, "crear_acceso", lambda *a: pytest.fail("no debe crear otro acceso"))
    with pytest.raises(HTTPException) as e:
        svc.aprobar(UATP, 7)
    assert e.value.status_code == 409


def test_aprobar_inexistente_404_y_perfil_invalido_422(bd):
    with pytest.raises(HTTPException) as e:
        svc.aprobar(UATP, 7)
    assert e.value.status_code == 404
    with pytest.raises(HTTPException) as e2:
        svc.aprobar(UATP, 7, rol_override="Colegio")
    assert e2.value.status_code == 422


# ------------------------------------------------------------------ rechazar
def test_rechazar_exige_motivo_de_diez_caracteres(bd, correos):
    bd.solicitud = _fila_solicitud()
    for malo in ("", "corto", "x" * 501):
        with pytest.raises(HTTPException) as e:
            svc.rechazar(UATP, 7, malo)
        assert e.value.status_code == 422
    assert bd.ejecutados("SET estado = 'rechazada'") == []


def test_rechazar_avisa_al_director_por_campana_y_correo(bd, correos):
    bd.solicitud = _fila_solicitud()
    r = svc.rechazar(UATP, 7, "La persona ya no trabaja en el colegio")
    assert r["estado"] == "rechazada"
    upd = bd.ejecutados("SET estado = 'rechazada'")[0][1]
    assert upd[0] == "La persona ya no trabaja en el colegio" and upd[1] == 2
    aviso = bd.ejecutados("INSERT INTO aviso_usuario")[0][1]
    assert aviso[0] == 5 and aviso[1] == "solicitud_acceso_resuelta" and "ya no trabaja" in aviso[3]
    assert len(correos) == 1
    destinos, nombre, correo, colegio, resultado, motivo = correos[0]
    assert destinos == ["dir@slepvalparaiso.cl"] and resultado == "rechazada" and "ya no trabaja" in motivo and "1520" in colegio


def test_rechazar_una_resuelta_da_409(bd, correos):
    bd.solicitud = _fila_solicitud(estado="rechazada")
    with pytest.raises(HTTPException) as e:
        svc.rechazar(UATP, 7, "Motivo suficientemente largo")
    assert e.value.status_code == 409 and correos == []


# ------------------------------------------------------------------ cancelar
def test_cancelar_solo_el_solicitante_y_solo_pendiente(bd):
    bd.cancelable = (17, 5, "pendiente")
    assert svc.cancelar(DIRECTOR, 7)["estado"] == "cancelada"
    bd.cancelable = (17, 99, "pendiente")
    with pytest.raises(HTTPException) as e:
        svc.cancelar(DIRECTOR, 7)
    assert e.value.status_code == 403
    bd.cancelable = (17, 5, "aprobada")
    with pytest.raises(HTTPException) as e2:
        svc.cancelar(DIRECTOR, 7)
    assert e2.value.status_code == 409
    bd.cancelable = (30, 5, "pendiente")        # de otro colegio
    with pytest.raises(HTTPException) as e3:
        svc.cancelar(DIRECTOR, 7)
    assert e3.value.status_code == 404


# ------------------------------------------------------------------ correo
def test_correo_no_lanza_ni_incluye_run_y_pasa_por_el_limitador(monkeypatch):
    enviados = []
    from services import correo_limitador
    monkeypatch.setattr(correo_limitador, "enviar", lambda msg, urgente=False: enviados.append((msg, urgente)))
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "sistema@slepvalparaiso.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "x")
    ok, _ = email_service.enviar_aviso_resultado_solicitud_acceso(["dir@slepvalparaiso.cl"], "Ana Soto", "ana@slepvalparaiso.cl", "1520 Liceo", "rechazada", "Motivo largo")
    assert ok and len(enviados) == 1 and enviados[0][1] is False
    assert email_service.enviar_aviso_resultado_solicitud_acceso([], "A", "b", "c", "aprobada") == (False, "Sin correo de destino.")


# ------------------------------------------------------------------ router (permisos)
@pytest.fixture
def cliente(monkeypatch):
    from main import app
    llamadas = []
    for nombre in ("listar_bandeja", "aprobar", "rechazar", "crear_solicitudes", "listar_mias"):
        monkeypatch.setattr(svc, nombre, lambda *a, _n=nombre, **k: llamadas.append(_n) or {"ok": True})
    c = TestClient(app)
    c.llamadas = llamadas
    yield c
    app.dependency_overrides.clear()


def _como(usuario):
    from main import app
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario


def test_la_bandeja_y_la_resolucion_no_son_del_director(cliente):
    _como(DIRECTOR)
    for metodo, ruta, cuerpo in (("get", "/solicitudes-acceso", None), ("post", "/solicitudes-acceso/7/aprobar", None),
                                 ("post", "/solicitudes-acceso/7/rechazar", {"motivo": "Motivo suficientemente largo"})):
        r = cliente.request(metodo, ruta, json=cuerpo)
        assert r.status_code == 403, ruta
    assert cliente.llamadas == []


def test_uatp_y_ti_resuelven_y_el_director_solicita(cliente):
    for usuario in (UATP, TI):
        _como(usuario)
        assert cliente.get("/solicitudes-acceso").status_code == 200
        assert cliente.post("/solicitudes-acceso/7/aprobar", json={"rol": "Matriculador"}).status_code == 200
        assert cliente.post("/solicitudes-acceso/7/rechazar", json={"motivo": "Motivo suficientemente largo"}).status_code == 200
    _como(DIRECTOR)
    assert cliente.post("/solicitudes-acceso", json={"personas": [PERSONA]}).status_code == 200
    assert cliente.get("/solicitudes-acceso/mias").status_code == 200
    assert {"listar_bandeja", "aprobar", "rechazar", "crear_solicitudes", "listar_mias"} <= set(cliente.llamadas)


def test_ninguna_ruta_responde_401_por_dato(bd, correos):
    codigos = []
    for fn in (lambda: svc.crear_solicitudes({"rol": "Matriculador"}, [PERSONA]), lambda: svc.aprobar(UATP, 7),
               lambda: svc.rechazar(UATP, 7, "x"), lambda: svc.cancelar(DIRECTOR, 7)):
        with pytest.raises(HTTPException) as e:
            fn()
        codigos.append(e.value.status_code)
    assert 401 not in codigos and set(codigos) <= {403, 404, 409, 422, 503}
