"""Firma manual (papel) de la matricula: permisos, reglas, efecto de estados, archivo obligatorio y PDF. Sin BD ni red."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import reglas_firma_manual as reglas
import roles
import security
from services import firma_manual_service as svc
from services.pdf_ficha_firma_manual import generar_ficha_firma_manual_pdf


def usuario(rol="Colegio", id_est=17):
    return {"sub": "x@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": id_est, "alcance_cursos": None}


RESPUESTAS = {"opcion_religion": "catolica", "acepta_compromiso": True, "autoriza_entrevista": True, "autoriza_imagen": False}


# ------------------------------------------------------------------ permisos por rol
@pytest.mark.parametrize("rol,esperado", [
    ("Colegio", True), ("Matriculador", True), ("Docente_Jefe", True), ("admin_slep", True), ("Admision_SLEP", True),
    ("UATP", False), ("Visualizador_SLEP", False), ("Planificacion_SLEP", False), ("Visualizador_Colegio", False), (None, False),
])
def test_roles_que_registran_firma_manual(rol, esperado):
    assert roles.puede_registrar_firma_manual(rol) is esperado


def test_servicio_niega_a_uatp_con_403():
    with pytest.raises(HTTPException) as e:
        svc.registrar(1, RESPUESTAS, b"%PDF", "a.pdf", usuario("UATP", None))
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        svc.generar_ficha(1, usuario("Visualizador_Colegio"))
    assert e.value.status_code == 403


@pytest.fixture
def cliente():
    from main import app
    c = TestClient(app)

    def como(rol):
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario(rol)
        return c
    c.como = como
    yield c
    app.dependency_overrides.clear()


def test_router_visualizador_no_escribe(cliente):
    datos = {"opcion_religion": "catolica", "acepta_compromiso": "SI", "autoriza_entrevista": "SI",
             "autoriza_imagen": "SI", "declaracion_presente": "SI"}
    r = cliente.como("Visualizador_Colegio").post("/matriculas/5/firma-manual", data=datos,
                                                  files={"archivo": ("f.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 403


def test_router_uatp_no_firma_ni_descarga_ficha(cliente):
    datos = {"opcion_religion": "catolica", "acepta_compromiso": "SI", "autoriza_entrevista": "SI",
             "autoriza_imagen": "SI", "declaracion_presente": "SI"}
    assert cliente.como("UATP").post("/matriculas/5/firma-manual", data=datos,
                                     files={"archivo": ("f.pdf", b"%PDF-1.4 x", "application/pdf")}).status_code == 403
    assert cliente.como("UATP").get("/matriculas/5/ficha-firma-manual").status_code == 403


def test_router_sin_archivo_es_422(cliente):
    datos = {"opcion_religion": "catolica", "acepta_compromiso": "SI", "autoriza_entrevista": "SI",
             "autoriza_imagen": "SI", "declaracion_presente": "SI"}
    r = cliente.como("Colegio").post("/matriculas/5/firma-manual", data=datos)
    assert r.status_code == 422


def test_router_respuesta_faltante_o_sin_declaracion_es_422(cliente):
    base = {"opcion_religion": "catolica", "acepta_compromiso": "SI", "autoriza_entrevista": "SI",
            "autoriza_imagen": "SI", "declaracion_presente": "SI"}
    archivo = {"archivo": ("f.pdf", b"%PDF-1.4 x", "application/pdf")}
    assert cliente.como("Colegio").post("/matriculas/5/firma-manual", data={**base, "opcion_religion": "budista"}, files=archivo).status_code == 422
    assert cliente.como("Colegio").post("/matriculas/5/firma-manual", data={**base, "declaracion_presente": "NO"}, files=archivo).status_code == 422
    assert cliente.como("Colegio").post("/matriculas/5/firma-manual", data={**base, "autoriza_imagen": "quizas"}, files=archivo).status_code == 422


# ------------------------------------------------------------------ reglas puras
def test_409_si_firmada_o_anulada():
    for estado, renov, firma in [("Activa", "Firmada", "Firmada"), ("Pendiente Firma", None, "Firmada"), ("Activa", "Firmada", "Pendiente")]:
        with pytest.raises(HTTPException) as e:
            reglas.validar_firmable(estado, renov, firma)
        assert e.value.status_code == 409
    with pytest.raises(HTTPException) as e:
        reglas.validar_firmable("Anulada", "Por renovar", "Pendiente")
    assert e.value.status_code == 409 and "anulada" in e.value.detail


def test_409_si_no_espera_firma():
    with pytest.raises(HTTPException) as e:
        reglas.validar_firmable("Activa", None, "sin_firma")
    assert e.value.status_code == 409
    with pytest.raises(HTTPException):
        reglas.validar_firmable("Retirado", "Por renovar", "Pendiente")


@pytest.mark.parametrize("estado,renov", [("Pendiente Firma", None), ("Pendiente Firma", "Pendiente firma"),
                                          ("Activa", "Por renovar"), ("Activa", "Pendiente firma")])
def test_firmable(estado, renov):
    reglas.validar_firmable(estado, renov, "Pendiente")


def test_estado_resultante():
    assert reglas.estado_resultante("Pendiente Firma") == "Activa"
    assert reglas.estado_resultante("Activa") == "Activa"


def test_validar_respuestas_ok_y_errores():
    r = reglas.validar_respuestas("no_opta", "SI", "NO", "si", "SI")
    assert r == {"opcion_religion": "no_opta", "acepta_compromiso": True, "autoriza_entrevista": False, "autoriza_imagen": True}
    for args in [("otra", "SI", "SI", "SI", "NO"), ("x", "SI", "SI", "SI", "SI"), ("otra", "", "SI", "SI", "SI")]:
        with pytest.raises(HTTPException) as e:
            reglas.validar_respuestas(*args)
        assert e.value.status_code == 422


def test_archivo_obligatorio_y_extension():
    with pytest.raises(HTTPException) as e:
        reglas.exigir_archivo(b"")
    assert e.value.status_code == 422
    assert reglas.extension_escaneo("Scan.JPG") == ".jpg"
    with pytest.raises(HTTPException) as e:
        reglas.extension_escaneo("virus.exe")
    assert e.value.status_code == 422


# ------------------------------------------------------------------ servicio con BD simulada
class _Cur:
    def __init__(self, fila):
        self.fila, self.sqls, self.ultimo = fila, [], None

    def execute(self, sql, params=None):
        self.sqls.append((sql, params))
        self.ultimo = sql

    def fetchone(self):
        return self.fila if self.ultimo and "FROM matricula m" in self.ultimo else None

    def close(self):
        pass


class _Conn:
    def __init__(self, fila):
        self.cur, self.commits, self.rollbacks = _Cur(fila), 0, 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


def fila(estado="Pendiente Firma", renov=None, firma="Pendiente", id_est=17):
    return (5, estado, renov, firma, 2027, "1° Medio A", id_est, "Liceo Prueba", "1520", "12345678-5", "Ana", "Perez", "Soto",
            "11111111-1", "Maria", "Rojas", "Diaz", "m@x.cl")


@pytest.fixture
def entorno(monkeypatch):
    guardados, borrados = [], []
    monkeypatch.setattr(svc, "migracion_aplicada", lambda cur: True)
    monkeypatch.setattr(svc, "verificar_acceso_matricula_db", lambda *a: None)
    monkeypatch.setattr(svc.storage_service, "guardar_archivo", lambda c, k, content_type="": guardados.append(k) or k)
    monkeypatch.setattr(svc.storage_service, "eliminar_archivo", lambda k: borrados.append(k) or True)
    caja = {}

    def preparar(f):
        caja["conn"] = _Conn(f)
        monkeypatch.setattr(svc, "get_db_connection", lambda: caja["conn"])
        return caja["conn"]
    preparar.guardados, preparar.borrados = guardados, borrados
    return preparar


def test_registrar_pendiente_firma_pasa_a_activa_y_firmada(entorno):
    conn = entorno(fila("Pendiente Firma"))
    r = svc.registrar(5, RESPUESTAS, b"%PDF-1.4 x", "scan.pdf", usuario("Matriculador"))
    assert r["estado"] == "Activa" and r["metodo_firma"] == "manual_papel" and r["estado_renovacion"] == "Firmada"
    assert conn.commits == 1 and entorno.guardados and entorno.guardados[0].startswith("firmas_manuales/firma_mat_5_")
    upd = [s for s in conn.cur.sqls if s[0].lstrip().startswith("UPDATE matricula")][0]
    sql, p = upd
    assert "estado_firma = 'Firmada'" in sql and "estado_renovacion = 'Firmada'" in sql and "firma_manual_en = now()" in sql
    # (estado, metodo, religion, acepta, entrevista, imagen, ruta, por, ejecutor, id)
    assert p[0] == "Activa" and p[1] == "manual_papel" and p[2] == "catolica" and p[3] is True and p[5] is False
    assert p[6] == entorno.guardados[0] and p[7] == 9 and p[9] == 5
    assert any("INSERT INTO firma_matricula" in s[0] for s in conn.cur.sqls)


def test_registrar_prematricula_activa_conserva_estado(entorno):
    entorno(fila("Activa", "Por renovar"))
    r = svc.registrar(5, RESPUESTAS, b"\x89PNG....", "scan.png", usuario("Colegio"))
    assert r["estado"] == "Activa" and r["estado_renovacion"] == "Firmada"


@pytest.mark.parametrize("f", [fila("Activa", "Firmada", "Firmada"), fila("Anulada", "Por renovar", "Pendiente")])
def test_registrar_409_firmada_o_anulada(entorno, f):
    conn = entorno(f)
    with pytest.raises(HTTPException) as e:
        svc.registrar(5, RESPUESTAS, b"%PDF-1.4 x", "scan.pdf", usuario("Colegio"))
    assert e.value.status_code == 409 and conn.commits == 0 and not entorno.guardados


def test_registrar_sin_archivo_422(entorno):
    entorno(fila())
    with pytest.raises(HTTPException) as e:
        svc.registrar(5, RESPUESTAS, b"", "scan.pdf", usuario("Colegio"))
    assert e.value.status_code == 422


def test_registrar_sin_migracion_503_nombra_el_script(entorno, monkeypatch):
    entorno(fila())
    monkeypatch.setattr(svc, "migracion_aplicada", lambda cur: False)
    with pytest.raises(HTTPException) as e:
        svc.registrar(5, RESPUESTAS, b"%PDF-1.4 x", "scan.pdf", usuario("Colegio"))
    assert e.value.status_code == 503 and "apply_firma_manual_migration.py" in e.value.detail


def test_colegio_ajeno_403(entorno):
    entorno(fila(id_est=99))
    with pytest.raises(HTTPException) as e:
        svc.registrar(5, RESPUESTAS, b"%PDF-1.4 x", "scan.pdf", usuario("Matriculador", 17))
    assert e.value.status_code == 403


def test_admision_slep_registra_en_cualquier_colegio(entorno):
    entorno(fila(id_est=99))
    r = svc.registrar(5, RESPUESTAS, b"%PDF-1.4 x", "scan.pdf", usuario("Admision_SLEP", None))
    assert r["estado_firma"] == "Firmada"


def test_falla_en_bd_borra_el_escaneo_huerfano(entorno):
    conn = entorno(fila())
    original = conn.cur.execute

    def falla(sql, params=None):
        if sql.lstrip().startswith("UPDATE matricula"):
            raise RuntimeError("boom")
        return original(sql, params)
    conn.cur.execute = falla
    with pytest.raises(HTTPException) as e:
        svc.registrar(5, RESPUESTAS, b"%PDF-1.4 x", "scan.pdf", usuario("Colegio"))
    assert e.value.status_code == 500 and entorno.borrados == entorno.guardados and conn.rollbacks == 1


# ------------------------------------------------------------------ PDF
def test_ficha_pdf_se_genera_con_datos_ficticios():
    datos = {"id_matricula": 5, "anio": 2027, "curso": "1° Medio A", "nombre_colegio": "Liceo Bicentenario Marítimo", "rbd": "1520",
             "nombre_alumno": "Ana Pérez Soto", "rut_alumno": "12345678-5", "nombre_apoderado": "María Rojas Díaz", "rut_apoderado": "11111111-1"}
    pdf = generar_ficha_firma_manual_pdf(datos).read()
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000
    # sin datos opcionales tampoco falla
    assert generar_ficha_firma_manual_pdf({}).read().startswith(b"%PDF")


def test_generar_ficha_409_si_ya_firmada(entorno):
    entorno(fila("Activa", "Firmada", "Firmada"))
    with pytest.raises(HTTPException) as e:
        svc.generar_ficha(5, usuario("Colegio"))
    assert e.value.status_code == 409


def test_generar_ficha_ok(entorno):
    entorno(fila())
    pdf, datos = svc.generar_ficha(5, usuario("Colegio"))
    assert pdf.read().startswith(b"%PDF") and datos["rbd"] == "1520"


# ------------------------------------------------------------------ escaneo desde un respaldo ya adjunto (id_documento)
def _con_respaldos(entorno, f, respaldos):
    """respaldos: {(id_documento, id_matricula): (ruta, anulado)}; simula el WHERE de documento_matricula."""
    conn = entorno(f)
    original_exec, original_fetch = conn.cur.execute, conn.cur.fetchone
    estado = {}

    def execute(sql, params=None):
        original_exec(sql, params)
        if "documento_matricula" in sql:
            ruta_anulado = respaldos.get((params[0], params[1]))
            estado["fila"] = (ruta_anulado[0],) if ruta_anulado and not ruta_anulado[1] else None
        else:
            estado.pop("fila", "x")
            estado["otra"] = True

    def fetchone():
        if "documento_matricula" in (conn.cur.ultimo or ""):
            return estado.get("fila")
        return original_fetch()
    conn.cur.execute, conn.cur.fetchone = execute, fetchone
    return conn


def test_registrar_con_id_documento_valido_referencia_la_ruta(entorno):
    conn = _con_respaldos(entorno, fila(), {(77, 5): ("respaldos/otro/mat_5_abc.pdf", False)})
    r = svc.registrar(5, RESPUESTAS, b"", None, usuario("Colegio"), id_documento=77)
    assert r["estado_firma"] == "Firmada" and r["estado"] == "Activa" and conn.commits == 1
    assert not entorno.guardados  # no se sube nada nuevo
    upd = [s for s in conn.cur.sqls if s[0].lstrip().startswith("UPDATE matricula")][0]
    assert upd[1][6] == "respaldos/otro/mat_5_abc.pdf"


def test_id_documento_de_otra_matricula_422(entorno):
    conn = _con_respaldos(entorno, fila(), {(77, 6): ("respaldos/otro/mat_6_abc.pdf", False)})
    with pytest.raises(HTTPException) as e:
        svc.registrar(5, RESPUESTAS, b"", None, usuario("Colegio"), id_documento=77)
    assert e.value.status_code == 422 and conn.commits == 0 and conn.rollbacks == 1 and not entorno.borrados


def test_id_documento_anulado_422(entorno):
    conn = _con_respaldos(entorno, fila(), {(77, 5): ("respaldos/otro/mat_5_abc.pdf", True)})
    with pytest.raises(HTTPException) as e:
        svc.registrar(5, RESPUESTAS, b"", None, usuario("Colegio"), id_documento=77)
    assert e.value.status_code == 422 and conn.commits == 0


def test_archivo_e_id_documento_juntos_422(entorno):
    entorno(fila())
    with pytest.raises(HTTPException) as e:
        svc.registrar(5, RESPUESTAS, b"%PDF-1.4 x", "a.pdf", usuario("Colegio"), id_documento=77)
    assert e.value.status_code == 422 and not entorno.guardados


@pytest.mark.parametrize("malo", [0, -3])
def test_id_documento_invalido_422(entorno, malo):
    entorno(fila())
    with pytest.raises(HTTPException) as e:
        svc.registrar(5, RESPUESTAS, b"", None, usuario("Colegio"), id_documento=malo)
    assert e.value.status_code == 422


def test_router_id_documento_sin_archivo_no_es_422_por_archivo(cliente, monkeypatch):
    from routers import matriculas as rm
    vistos = {}
    monkeypatch.setattr(rm.firma_manual_service, "registrar", lambda *a: vistos.setdefault("a", a) and {"ok": True})
    datos = {"opcion_religion": "catolica", "acepta_compromiso": "SI", "autoriza_entrevista": "SI",
             "autoriza_imagen": "SI", "declaracion_presente": "SI", "id_documento": "77"}
    r = cliente.como("Colegio").post("/matriculas/5/firma-manual", data=datos)
    assert r.status_code == 200 and vistos["a"][-1] == 77


def test_router_sin_archivo_ni_id_documento_422(cliente):
    datos = {"opcion_religion": "catolica", "acepta_compromiso": "SI", "autoriza_entrevista": "SI",
             "autoriza_imagen": "SI", "declaracion_presente": "SI"}
    assert cliente.como("Colegio").post("/matriculas/5/firma-manual", data=datos).status_code == 422


def test_firmable_activa_pendiente_firma_con_espacios_y_mayusculas():
    reglas.validar_firmable("Activa", "  Pendiente   FIRMA ", "Pendiente")


# ------------------------------------------------------------------ wizard "Manual (Papel)": Activa + Manual + Pendiente
@pytest.mark.parametrize("metodo", ["Manual", "manual", " Manual  (Papel) "])
def test_wizard_manual_activa_permite_firma_manual(metodo):
    reglas.validar_firmable("Activa", None, "Pendiente", metodo)


def test_wizard_manual_firmada_y_anulada_409():
    for estado, renov, firma in [("Activa", "Firmada", "Firmada"), ("Activa", None, "Firmada"), ("Anulada", None, "Pendiente")]:
        with pytest.raises(HTTPException) as e:
            reglas.validar_firmable(estado, renov, firma, "Manual")
        assert e.value.status_code == 409


def test_activa_sin_metodo_manual_sigue_409():
    with pytest.raises(HTTPException) as e:
        reglas.validar_firmable("Activa", None, "Pendiente", "Digital")
    assert e.value.status_code == 409
