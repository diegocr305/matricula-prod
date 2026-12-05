"""Sin migracion: el verificador solo valida codigos historicos VLP y la emision de certificados sigue funcionando con VLP-.
Con migracion: el certificado recibe un codigo RGM- registrado. Sin BD ni red (conexion simulada)."""
import hashlib

import pytest
from fastapi.testclient import TestClient

import reglas_documental as reglas
from services import documento_service, limitador_publico, modulo_academico, pdf_institucional
from services import verificacion_publica_service as vps

DATOS = {"rut": "12345678-5", "anio": 2027, "nombre_completo": "Ana Perez Soto", "nombre_colegio": "Liceo", "rbd_colegio": "1520",
         "curso": "1 Medio A", "fecha_matricula": "2027-03-01"}


def vlp(id_mat=77):
    return f"VLP-{id_mat}-" + hashlib.sha256(f"{DATOS['rut']}-{id_mat}-SLEP{DATOS['anio']}".encode()).hexdigest()[:6].upper()


class _Cursor:
    def __init__(self, tabla_existe, sql_ejecutado, rowcount=1, falla=None, previo=None):
        self.tabla_existe, self.sql, self.rowcount, self.falla, self.previo = tabla_existe, sql_ejecutado, rowcount, falla, previo

    def execute(self, sql, params=None):
        self.sql.append((" ".join(sql.split()), params))
        if self.falla and "INSERT" in sql:
            raise self.falla

    def fetchone(self):
        if self.sql and self.sql[-1][0].startswith('SELECT codigo, huella'):
            return self.previo
        return (self.tabla_existe,)

    def close(self):
        pass


class _Conn:
    def __init__(self, **kw):
        self.sql = []
        self.cur = _Cursor(kw.get("tabla_existe", False), self.sql, kw.get("rowcount", 1), kw.get("falla"), kw.get("previo"))
        self.commits = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


@pytest.fixture(autouse=True)
def _limpio(monkeypatch):
    monkeypatch.setattr(modulo_academico, "_TABLAS_EXISTENTES", set())
    limitador_publico.limitador.reiniciar()


def test_sin_tabla_un_codigo_rgm_responde_igual_que_uno_inexistente(monkeypatch):
    monkeypatch.setattr(vps, "get_db_connection", lambda: _Conn(tabla_existe=False))
    assert vps.verificar_codigo("RGM-0A1B-2C3D-4E5F") == vps.respuesta_no_verificable()


def test_sin_tabla_el_legado_vlp_sigue_validando(monkeypatch):
    monkeypatch.setattr(vps, "get_db_connection", lambda: _Conn(tabla_existe=False))
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: DATOS)
    j = vps.verificar_codigo(vlp())
    assert j["valido"] is True and j["legado"] is True and "colegio" not in j and "iniciales" not in j


def test_endpoint_publico_sin_migracion_no_falla(monkeypatch):
    from main import app
    monkeypatch.setattr(vps, "get_db_connection", lambda: _Conn(tabla_existe=False))
    c = TestClient(app)
    r = c.get("/publico/verificar", params={"codigo": "RGM-0A1B-2C3D-4E5F"})
    assert r.status_code == 200 and r.json()["valido"] is False


def test_registrar_certificado_sin_tabla_devuelve_el_codigo_vlp(monkeypatch):
    conn = _Conn(tabla_existe=False)
    monkeypatch.setattr(vps, "get_db_connection", lambda: conn)
    assert vps.registrar_certificado("RETIRO", 77, DATOS) == vlp()
    assert not any("INSERT" in s for s, _ in conn.sql)


def test_registrar_certificado_con_error_de_bd_devuelve_vlp_sin_romper(monkeypatch):
    monkeypatch.setattr(vps, "get_db_connection", lambda: _Conn(tabla_existe=True, falla=RuntimeError("boom")))
    assert vps.registrar_certificado("RETIRO", 77, DATOS) == vlp()

    def sin_conexion():
        raise OSError("sin red")
    monkeypatch.setattr(vps, "get_db_connection", sin_conexion)
    assert vps.registrar_certificado("RETIRO", 77, DATOS) == vlp()


def test_registrar_certificado_con_migracion_devuelve_rgm_y_guarda_huella_del_sello(monkeypatch):
    conn = _Conn(tabla_existe=True, rowcount=1)
    monkeypatch.setattr(vps, "get_db_connection", lambda: conn)
    codigo = vps.registrar_certificado("RETIRO", 77, DATOS)
    assert reglas.normalizar_codigo(codigo) == codigo and codigo.startswith("RGM-")
    sql, params = next((s, p) for s, p in conn.sql if "INSERT" in s)
    assert "documento_verificacion" in sql and "ON CONFLICT (codigo) DO NOTHING" in sql
    assert params[0] == codigo and params[2] == pdf_institucional.huella_datos(DATOS, "RETIRO", codigo)  # misma huella que el sello del PDF
    assert params[3] == "A.P.S." and params[4] == 77  # solo iniciales
    assert conn.commits == 1


def test_registrar_certificado_si_la_matricula_no_existe_cae_a_vlp(monkeypatch):
    monkeypatch.setattr(vps, "get_db_connection", lambda: _Conn(tabla_existe=True, rowcount=0))
    assert vps.registrar_certificado("RETIRO", 77, DATOS) == vlp()


def test_la_emision_de_certificados_funciona_sin_migracion(monkeypatch):
    """emitir_documento_service y el comprobante generan el PDF con el codigo VLP- cuando no hay tabla."""
    monkeypatch.setattr(vps, "get_db_connection", lambda: _Conn(tabla_existe=False))
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: dict(DATOS))
    enviados = []
    monkeypatch.setattr("services.email_service.enviar_certificado_matricula",
                        lambda dest, pdf, titulo, datos, codigo: enviados.append({"pdf_buffer": pdf}) or (True, "ok"))
    monkeypatch.setattr("services.certificado_regular_service.registrar_envio", lambda *a: None)
    class Tareas:
        def add_task(self, fn, *a):
            fn(*a)
    r = documento_service.emitir_documento_service(77, "MATRICULA", ["a@b.cl"], Tareas())
    assert r["status"] == "success" and enviados and enviados[0]["pdf_buffer"].startswith(b"%PDF")
    import pymupdf
    texto = "".join(p.get_text() for p in pymupdf.open(stream=enviados[0]["pdf_buffer"], filetype="pdf"))
    assert vlp() in texto

def test_registrar_certificado_reutiliza_el_codigo_del_mismo_dia_si_los_datos_no_cambiaron(monkeypatch):
    previo_codigo = "RGM-AAAA-BBBB-CCCC"
    huella = pdf_institucional.huella_datos(DATOS, "RETIRO", previo_codigo)
    conn = _Conn(tabla_existe=True, previo=(previo_codigo, huella))
    monkeypatch.setattr(vps, "get_db_connection", lambda: conn)
    assert vps.registrar_certificado("RETIRO", 77, DATOS) == previo_codigo
    assert not any("INSERT" in s for s, _ in conn.sql) and conn.commits == 0


def test_registrar_certificado_no_reutiliza_si_los_datos_cambiaron(monkeypatch):
    previo_codigo = "RGM-AAAA-BBBB-CCCC"
    huella_vieja = pdf_institucional.huella_datos({**DATOS, "curso": "2 Medio B"}, "RETIRO", previo_codigo)
    conn = _Conn(tabla_existe=True, previo=(previo_codigo, huella_vieja))
    monkeypatch.setattr(vps, "get_db_connection", lambda: conn)
    nuevo = vps.registrar_certificado("RETIRO", 77, DATOS)
    assert nuevo != previo_codigo and nuevo.startswith("RGM-")
    assert any("INSERT" in s for s, _ in conn.sql)
