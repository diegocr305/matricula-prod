"""Verificador publico GET /publico/verificar: sin sesion, cuerpo uniforme, datos minimos, limite de tasa y cabeceras.
Sin BD ni red (registro simulado)."""
import datetime
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

import reglas_documental as reglas
from services import documento_service, limitador_publico, verificacion_publica_service as vps

CODIGO = "RGM-0A1B-2C3D-4E5F"
HUELLA = "ab" * 32
FILA_NORMAL = ("memorandum", "Liceo Marítimo de Valparaíso", datetime.date(2027, 5, 10), "vigente", HUELLA, False, None)


@pytest.fixture(autouse=True)
def _limpio():
    limitador_publico.limitador.reiniciar()
    yield
    limitador_publico.limitador.reiniciar()


@pytest.fixture
def proxy_local(monkeypatch):
    # TestClient llega con host 'testclient': se lo trata como el proxy local (Nginx en 127.0.0.1).
    monkeypatch.setattr(limitador_publico, 'PROXIES_CONFIABLES', ('127.0.0.1', '::1', 'testclient'))


@pytest.fixture
def cliente(monkeypatch):
    from main import app
    registro = {CODIGO: FILA_NORMAL}
    monkeypatch.setattr(vps, "_buscar_registro", lambda codigo: registro.get(codigo))
    c = TestClient(app)
    c.registro = registro
    return c


def consulta(c, codigo, **kw):
    return c.get("/publico/verificar", params={"codigo": codigo}, **kw)


def test_no_requiere_sesion_ni_dependencias_de_autenticacion():
    from main import app
    ruta = next(r for r in app.routes if getattr(r, "path", "") == "/publico/verificar")
    assert ruta.dependant.dependencies == []  # sin Depends: ni obtener_usuario_actual ni nada


def test_codigo_valido_entrega_datos_minimos(cliente):
    r = consulta(cliente, CODIGO)
    assert r.status_code == 200
    assert r.json() == {"valido": True, "estado": "vigente", "tipo": "Memorándum", "colegio": "Liceo Marítimo de Valparaíso",
                        "fecha_emision": "2027-05-10", "huella": HUELLA, "iniciales": None, "sensible": False}


def test_acepta_minusculas_espacios_y_codigo_sin_guiones(cliente):
    for variante in ("rgm-0a1b-2c3d-4e5f", " RGM 0A1B 2C3D 4E5F ", "RGM0A1B2C3D4E5F"):
        assert consulta(cliente, variante).json()["valido"] is True


def test_mismo_cuerpo_para_inexistente_y_mal_formado(cliente):
    inexistente = consulta(cliente, "RGM-ZZZZ-ZZZZ-ZZZZ")
    mal_formados = [consulta(cliente, x) for x in ("", "hola", "RGM-1", "'; DROP TABLE documento; --", "RGM-0A1B-2C3D-4E5U", "x" * 500,
                                                    "VLP-1-ZZZZZZ", "<script>alert(1)</script>")]
    assert inexistente.status_code == 200
    for r in mal_formados:
        assert r.status_code == 200 and r.content == inexistente.content
    assert inexistente.json() == {"valido": False, "mensaje": vps.MENSAJE_NO_VERIFICABLE}


def test_vlp_inexistente_tiene_el_mismo_cuerpo(cliente, monkeypatch):
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: None)
    r = consulta(cliente, "VLP-999-ABCDEF")
    assert r.json() == {"valido": False, "mensaje": vps.MENSAJE_NO_VERIFICABLE}


def test_sin_datos_personales_ni_contenido(cliente):
    cuerpo = json.dumps(consulta(cliente, CODIGO).json())
    for prohibido in ("rut", "run", "nombre", "domicilio", "contenido", "apoderado", "correo"):
        assert prohibido not in cuerpo.lower().replace("liceo", "")


def test_certificado_muestra_solo_iniciales_del_alumno(cliente):
    cliente.registro[CODIGO] = ("Certificado de matrícula", "Liceo", datetime.date(2027, 3, 1), "vigente", HUELLA, False, "A.P.S.")
    j = consulta(cliente, CODIGO).json()
    assert j["iniciales"] == "A.P.S." and "nombre" not in j and "rut" not in j


def test_documento_sensible_solo_valido_estado_y_huella(cliente):
    cliente.registro[CODIGO] = ("memorandum", "Liceo Marítimo", datetime.date(2027, 5, 10), "vigente", HUELLA, True, None)
    j = consulta(cliente, CODIGO).json()
    assert j == {"valido": True, "estado": "vigente", "huella": HUELLA, "sensible": True}
    assert "tipo" not in j and "colegio" not in j and "fecha_emision" not in j


def test_documento_anulado_se_informa_como_anulado(cliente):
    cliente.registro[CODIGO] = ("memorandum", "Liceo", datetime.date(2027, 5, 10), "anulado", HUELLA, False, None)
    j = consulta(cliente, CODIGO).json()
    assert j["valido"] is True and j["estado"] == "anulado"


def test_etiqueta_de_tipos_de_certificado(cliente):
    for tipo, etiqueta in (("RETIRO", "Certificado de retiro"), ("MATRICULA", "Certificado de matrícula"),
                           ("acta_compromiso", "Acta de compromiso")):
        cliente.registro[CODIGO] = (tipo, "Liceo", datetime.date(2027, 5, 10), "vigente", HUELLA, False, None)
        assert consulta(cliente, CODIGO).json()["tipo"] == etiqueta


def test_cabeceras_no_store_y_noindex(cliente):
    for codigo in (CODIGO, "basura"):
        r = consulta(cliente, codigo)
        assert r.headers["cache-control"] == "no-store"
        assert "noindex" in r.headers["x-robots-tag"]


def test_no_envia_cabecera_authorization_y_funciona_igual(cliente):
    r = consulta(cliente, CODIGO, headers={"Authorization": "Bearer token-invalido"})
    assert r.status_code == 200 and r.json()["valido"] is True  # un token malo no produce 401


def test_nunca_401(cliente, monkeypatch):
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: None)
    for codigo in (CODIGO, "", "x", "RGM-ZZZZ-ZZZZ-ZZZZ", "VLP-1-AAAAAA"):
        assert consulta(cliente, codigo).status_code != 401


def test_429_al_exceder_con_retry_after_y_cabeceras(cliente, proxy_local):
    ip = {"x-real-ip": "203.0.113.9"}
    for _ in range(limitador_publico.POR_MINUTO):
        assert consulta(cliente, CODIGO, headers=ip).status_code == 200
    r = consulta(cliente, CODIGO, headers=ip)
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1
    assert r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
    assert r.json()["valido"] is False
    # otra IP no se ve afectada
    assert consulta(cliente, CODIGO, headers={"x-real-ip": "198.51.100.7"}).status_code == 200


def test_la_ip_sale_de_cf_connecting_ip_antes_que_x_real_ip(cliente, proxy_local):
    for _ in range(limitador_publico.POR_MINUTO):
        consulta(cliente, CODIGO, headers={"cf-connecting-ip": "203.0.113.50", "x-real-ip": "10.0.0.1"})
    assert consulta(cliente, CODIGO, headers={"cf-connecting-ip": "203.0.113.50", "x-real-ip": "10.0.0.2"}).status_code == 429
    assert consulta(cliente, CODIGO, headers={"cf-connecting-ip": "203.0.113.51", "x-real-ip": "10.0.0.1"}).status_code == 200


# --------------------------------------------------------------------------- limitador
def test_limitador_por_minuto_hora_y_global():
    t = [0.0]
    lim = limitador_publico.LimitadorPublico(por_minuto=3, por_hora=5, global_por_minuto=7, reloj=lambda: t[0])
    assert [lim.intentar("a")[0] for _ in range(3)] == [True] * 3
    ok, espera = lim.intentar("a")
    assert ok is False and 1 <= espera <= 61
    t[0] = 61
    assert lim.intentar("a")[0] and lim.intentar("a")[0]  # nueva ventana de minuto; llegan a 5 en la hora
    assert lim.intentar("a")[0] is False  # tope por hora
    t[0] = 3700
    assert lim.intentar("a")[0] is True
    # global: 7 por minuto entre todas las IP
    lim2 = limitador_publico.LimitadorPublico(por_minuto=3, por_hora=50, global_por_minuto=7, reloj=lambda: t[0])
    assert sum(lim2.intentar(f"ip{i}")[0] for i in range(20)) == 7


def test_ip_cliente_cae_al_socket():
    class Req:
        headers = {}
        client = type("C", (), {"host": "192.0.2.5"})()
    assert limitador_publico.ip_cliente(Req()) == "192.0.2.5"

    class Sin:
        headers = {}
        client = None
    assert limitador_publico.ip_cliente(Sin()) == "desconocida"


# --------------------------------------------------------------------------- codigos historicos VLP
def _datos():
    return {"rut": "12345678-5", "anio": 2026, "nombre_colegio": "Liceo Marítimo", "nombre_completo": "Ana Perez Soto"}


def _hash6(datos, id_mat):
    return hashlib.sha256(f"{datos['rut']}-{id_mat}-SLEP{datos['anio']}".encode()).hexdigest()[:6].upper()


def test_codigo_legado_vlp_valido_por_recalculo_sin_pedir_rut(cliente, monkeypatch):
    datos = _datos()
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: datos if i == 77 else None)
    r = consulta(cliente, f"VLP-77-{_hash6(datos, 77)}")
    assert r.status_code == 200
    j = r.json()
    assert j["valido"] is True and j["legado"] is True and j["tipo"]
    assert "colegio" not in j and "iniciales" not in j and "Liceo" not in json.dumps(j) and "A.P.S." not in json.dumps(j)
    assert "12345678" not in json.dumps(j)
    assert consulta(cliente, f"vlp-77-{_hash6(datos, 77).lower()}").json()["valido"] is True


def test_codigo_legado_alterado_es_igual_a_inexistente(cliente, monkeypatch):
    datos = _datos()
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: datos)
    malo = consulta(cliente, "VLP-77-000000")
    assert malo.json() == {"valido": False, "mensaje": vps.MENSAJE_NO_VERIFICABLE}
    assert malo.content == consulta(cliente, "RGM-ZZZZ-ZZZZ-ZZZZ").content


# --------------------------------------------------------------------------- endpoint autenticado de PDF: errores uniformes
def test_documentos_verificar_con_rut_responde_404_uniforme_y_nunca_401(cliente, monkeypatch):
    datos = _datos()
    monkeypatch.setattr(vps, "buscar_referencia", lambda codigo: None)
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: datos if i == 77 else None)
    monkeypatch.setattr(documento_service, "generar_certificado_pdf", lambda **k: (type("B", (), {"read": lambda s: b"%PDF-ok"})(), "t"))
    import io
    monkeypatch.setattr(documento_service, "generar_certificado_pdf", lambda **k: (io.BytesIO(b"%PDF-ok"), "t"))
    bueno = cliente.get("/documentos/verificar", params={"rut": "12345678-5", "codigo": f"VLP-77-{_hash6(datos, 77)}"})
    assert bueno.status_code == 200 and bueno.content == b"%PDF-ok"
    malos = [
        cliente.get("/documentos/verificar", params={"rut": "99999999-9", "codigo": f"VLP-77-{_hash6(datos, 77)}"}),  # RUT que no calza
        cliente.get("/documentos/verificar", params={"rut": "12345678-5", "codigo": "VLP-77-000000"}),  # hash alterado
        cliente.get("/documentos/verificar", params={"rut": "12345678-5", "codigo": "VLP-1-ABCDEF"}),  # no existe
        cliente.get("/documentos/verificar", params={"rut": "12345678-5", "codigo": "basura"}),  # formato
        cliente.get("/documentos/verificar", params={"rut": "12345678-5", "codigo": "RGM-ZZZZ-ZZZZ-ZZZZ"}),
    ]
    for r in malos:
        assert r.status_code == 404 and r.json()["detail"] == documento_service.NO_VERIFICABLE
        assert r.status_code != 401


def test_documentos_verificar_con_codigo_rgm_y_limitador(cliente, monkeypatch):
    import io
    datos = _datos()
    monkeypatch.setattr(vps, "buscar_referencia", lambda codigo: ("matricula", 77, "RETIRO") if codigo == CODIGO else None)
    monkeypatch.setattr(documento_service, "obtener_datos_bd", lambda i: datos)
    vistos = {}
    def gen(**k):
        vistos.update(k)
        return io.BytesIO(b"%PDF-ok"), "t"
    monkeypatch.setattr(documento_service, "generar_certificado_pdf", gen)
    r = cliente.get("/documentos/verificar", params={"rut": "12345678-5", "codigo": CODIGO})
    assert r.status_code == 200 and vistos["tipo_documento"] == "RETIRO" and vistos["codigo_verificacion"] == CODIGO
    ip = {"x-real-ip": "203.0.113.77"}
    for _ in range(limitador_publico.POR_MINUTO):
        cliente.get("/documentos/verificar", params={"rut": "1-9", "codigo": "x"}, headers=ip)
    r = cliente.get("/documentos/verificar", params={"rut": "1-9", "codigo": "x"}, headers=ip)
    assert r.status_code == 429 and "retry-after" in r.headers


def test_cabeceras_de_ip_se_ignoran_si_la_conexion_no_viene_del_proxy_local(cliente):
    # Rotar X-Real-IP / CF-Connecting-IP desde una conexion directa no evade el limite por IP.
    for i in range(limitador_publico.POR_MINUTO):
        assert consulta(cliente, CODIGO, headers={"cf-connecting-ip": f"203.0.113.{i}", "x-real-ip": f"10.0.0.{i}"}).status_code == 200
    r = consulta(cliente, CODIGO, headers={"cf-connecting-ip": "198.51.100.200"})
    assert r.status_code == 429


def test_ip_cliente_usa_cabecera_solo_desde_loopback():
    class Req:
        headers = {"cf-connecting-ip": "203.0.113.5"}
        client = type("C", (), {"host": "127.0.0.1"})()
    assert limitador_publico.ip_cliente(Req()) == "203.0.113.5"
    Req.client = type("C", (), {"host": "192.0.2.9"})()
    assert limitador_publico.ip_cliente(Req()) == "192.0.2.9"