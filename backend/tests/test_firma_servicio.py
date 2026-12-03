"""Servicio de firma: verificación (Mineduc + respaldo TOTP), bloqueo, RUN, reemplazo. Sin BD ni red."""
import base64
import logging
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

import reglas_firma as reglas
from services import firma_otp_mineduc as mineduc
from services import firma_service as svc
from services import totp
from services.utils import calcular_dv

_LOG_REAL, _ESCRIBIR_REAL = svc._log, svc._escribir
AHORA = datetime(2027, 5, 10, 15, 0, 0, tzinfo=timezone.utc)
RUN = "12345678-" + calcular_dv("12345678")
SECRETO = totp.generar_secreto()
USUARIO = {"id_usuario": 5, "sub": "p@slepvalparaiso.cl", "rol": "Docente_Jefe"}
OTP = "482913"


class Mundo:
    """Estado en memoria que reemplaza el acceso a datos de firma_service."""

    def __init__(self, monkeypatch, tiene_totp=True, intentos=0):
        self.perfil = {"run": RUN, "totp_secreto_cifrado": totp.cifrar(SECRETO) if tiene_totp else None,
                       "totp_confirmado_en": AHORA - timedelta(days=1) if tiene_totp else None,
                       "totp_ultimo_contador": None, "intentos_fallidos": intentos, "bloqueado_hasta": None}
        self.logs = []
        self.escrituras = []
        self.mineduc = mineduc.ResultadoMineduc("valido", 200, "{}", 5)
        monkeypatch.setattr(svc, "_perfil", lambda id_usuario: self.perfil)
        monkeypatch.setattr(svc, "_log", self._log)
        monkeypatch.setattr(svc, "_guardar_intentos", self._intentos)
        monkeypatch.setattr(svc, "_escribir", self._escribir)
        monkeypatch.setattr(svc, "_reservar_intento", self._reservar)
        monkeypatch.setattr(svc, "_devolver_intento", self._devolver)
        monkeypatch.setattr(svc, "_contar_verificaciones", self._contar)
        self.verificado, self.en_uso = True, False
        monkeypatch.setattr(svc, "_mineduc_verificado", lambda id_usuario, run: self.verificado)
        monkeypatch.setattr(svc, "_run_en_uso", lambda run, excepto: self.en_uso)
        monkeypatch.setattr(svc, "_eventos_mineduc", lambda id_usuario, ahora: [(r, c) for v, r, c in self.logs if v == "mineduc"])
        monkeypatch.setattr(mineduc, "verificar", lambda run, otp, ahora: self.mineduc)

    def _log(self, id_usuario, rut, via, resultado, http_status=None, cruda=None, latencia_ms=None):
        self.logs.append((via, resultado, AHORA - timedelta(minutes=self._atras)))

    _atras = 0

    def _intentos(self, id_usuario, intentos, bloqueado_hasta):
        self.perfil["intentos_fallidos"] = intentos
        self.perfil["bloqueado_hasta"] = bloqueado_hasta

    def _reservar(self, id_usuario, ahora):
        """Misma semantica que la sentencia SQL: cuenta el intento y bloquea al llegar al maximo."""
        p = self.perfil
        if p["bloqueado_hasta"] is not None and p["bloqueado_hasta"] > ahora:
            return None
        base = 0 if p["bloqueado_hasta"] is not None else p["intentos_fallidos"]
        p["intentos_fallidos"] = base + 1
        p["bloqueado_hasta"] = (ahora + timedelta(minutes=reglas.FIRMA_BLOQUEO_MINUTOS)
                                if base + 1 >= reglas.FIRMA_MAX_INTENTOS else None)
        return p["intentos_fallidos"], p["bloqueado_hasta"]

    def _devolver(self, id_usuario, bloqueado_hasta):
        p = self.perfil
        p["intentos_fallidos"] = max(p["intentos_fallidos"] - 1, 0)
        if p["bloqueado_hasta"] == bloqueado_hasta:
            p["bloqueado_hasta"] = None

    def _contar(self, id_usuario, desde):
        return len([1 for v, r, c in self.logs if r != "bloqueado" and c >= desde])

    def _escribir(self, sql, params):
        self.escrituras.append((sql, params))
        if "totp_ultimo_contador = %s" in sql and "intentos_fallidos = 0" in sql:
            self.perfil["totp_ultimo_contador"] = params[0]
        return 1


@pytest.fixture(autouse=True)
def _clave(monkeypatch):
    monkeypatch.setenv("FIRMA_CLAVE_CIFRADO", Fernet.generate_key().decode())


def _codigo_totp(ahora=AHORA):
    return totp.codigo(SECRETO, totp.contador_en(ahora.timestamp()))


def test_mineduc_valido_firma_y_reinicia_intentos(monkeypatch):
    m = Mundo(monkeypatch, intentos=3)
    r = svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert r == {"via": "mineduc", "run": RUN} and m.perfil["intentos_fallidos"] == 0
    assert m.logs[-1][:2] == ("mineduc", "valido")


def test_error_red_responde_503_con_codigo_y_no_suma_intentos(monkeypatch):
    m = Mundo(monkeypatch, tiene_totp=True)
    m.mineduc = mineduc.ResultadoMineduc("error_red", None, "sin respuesta", 8000)
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert e.value.status_code == 503
    assert e.value.detail["codigo"] == "MINEDUC_NO_DISPONIBLE" and e.value.detail["respaldo_disponible"] is True
    assert m.perfil["intentos_fallidos"] == 0
    m2 = Mundo(monkeypatch, tiene_totp=False)
    m2.mineduc = mineduc.ResultadoMineduc("error_red", None, "", 1)
    with pytest.raises(HTTPException) as e2:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert e2.value.detail["respaldo_disponible"] is False


def test_respaldo_totp_solo_tras_error_red_reciente(monkeypatch):
    m = Mundo(monkeypatch)
    with pytest.raises(HTTPException) as e:  # sin error de red previo
        svc.verificar_firma(USUARIO, "totp_rgm", _codigo_totp(), AHORA)
    assert e.value.status_code == 409 and "Mineduc" in e.value.detail
    m.logs.append(("mineduc", "error_red", AHORA - timedelta(minutes=2)))
    r = svc.verificar_firma(USUARIO, "totp_rgm", _codigo_totp(), AHORA)
    assert r["via"] == "totp_rgm" and m.perfil["totp_ultimo_contador"] == totp.contador_en(AHORA.timestamp())


def test_error_red_viejo_no_habilita_respaldo(monkeypatch):
    m = Mundo(monkeypatch)
    m.logs.append(("mineduc", "error_red", AHORA - timedelta(minutes=11)))
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "totp_rgm", _codigo_totp(), AHORA)
    assert e.value.status_code == 409


def test_invalido_de_mineduc_no_habilita_respaldo(monkeypatch):
    m = Mundo(monkeypatch)
    m.mineduc = mineduc.ResultadoMineduc("invalido", 200, "{}", 5)
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert e.value.status_code == 422 and m.perfil["intentos_fallidos"] == 1
    m.logs[-1] = ("mineduc", "invalido", AHORA - timedelta(minutes=1))
    m.logs.insert(0, ("mineduc", "error_red", AHORA - timedelta(minutes=3)))
    with pytest.raises(HTTPException) as e2:
        svc.verificar_firma(USUARIO, "totp_rgm", _codigo_totp(), AHORA)
    assert e2.value.status_code == 409


def test_desconocido_se_rechaza_suma_intento_y_no_cae_al_respaldo(monkeypatch):
    m = Mundo(monkeypatch)
    m.mineduc = mineduc.ResultadoMineduc("desconocido", 200, "{}", 5)
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert e.value.status_code == 422 and m.perfil["intentos_fallidos"] == 1
    with pytest.raises(HTTPException) as e2:
        svc.verificar_firma(USUARIO, "totp_rgm", _codigo_totp(), AHORA)
    assert e2.value.status_code == 409


def test_totp_reutilizado_se_rechaza(monkeypatch):
    m = Mundo(monkeypatch)
    m.logs.append(("mineduc", "error_red", AHORA - timedelta(minutes=1)))
    codigo = _codigo_totp()
    svc.verificar_firma(USUARIO, "totp_rgm", codigo, AHORA)
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "totp_rgm", codigo, AHORA + timedelta(seconds=5))
    assert e.value.status_code == 422
    assert any(l[1] == "reutilizado" for l in m.logs)


def test_bloqueo_tras_cinco_fallos_y_429_posterior(monkeypatch):
    m = Mundo(monkeypatch)
    m.mineduc = mineduc.ResultadoMineduc("invalido", 200, "{}", 5)
    codigos = []
    for _ in range(5):
        with pytest.raises(HTTPException) as e:
            svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
        codigos.append(e.value.status_code)
    assert codigos == [422, 422, 422, 422, 429]
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA + timedelta(minutes=1))
    assert e.value.status_code == 429 and "minuto" in e.value.detail
    assert m.logs[-1][1] == "bloqueado"
    m.mineduc = mineduc.ResultadoMineduc("valido", 200, "{}", 5)
    assert svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA + timedelta(minutes=16))["via"] == "mineduc"


def test_sin_run_409_y_formato_422(monkeypatch):
    m = Mundo(monkeypatch)
    m.perfil = None
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert e.value.status_code == 409 and "RUN" in e.value.detail
    for malo in ("12345", "abcdef", "1234567", ""):
        with pytest.raises(HTTPException) as e2:
            svc.verificar_firma(USUARIO, "mineduc", malo, AHORA)
        assert e2.value.status_code == 422


def test_registrar_run_valida_dv_y_rechaza_segundo_registro(monkeypatch):
    m = Mundo(monkeypatch)
    m.perfil = None
    with pytest.raises(HTTPException) as e:
        svc.registrar_run(USUARIO, "12345678-0" if calcular_dv("12345678") != "0" else "12345678-1")
    assert e.value.status_code == 422
    r = svc.registrar_run(USUARIO, "12.345.678-" + calcular_dv("12345678"))
    assert r["ok"] and m.escrituras[-1][1] == (5, RUN)
    m.perfil = {"run": RUN}
    with pytest.raises(HTTPException) as e2:
        svc.registrar_run(USUARIO, RUN)
    assert e2.value.status_code == 409


def test_solo_ti_cambia_run_y_revoca_ajeno(monkeypatch):
    m = Mundo(monkeypatch)
    with pytest.raises(HTTPException) as e:
        svc.cambiar_run_ti(USUARIO, 9, RUN)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e2:
        svc.revocar_totp(USUARIO, 9)
    assert e2.value.status_code == 403
    ti = {"id_usuario": 1, "rol": "admin_slep", "sub": "ti@slepvalparaiso.cl"}
    assert svc.cambiar_run_ti(ti, 9, RUN)["ok"]
    assert svc.revocar_totp(ti, 9)["ok"]
    assert svc.revocar_totp(USUARIO)["ok"]  # el propio


def test_enrolamiento_inicia_cifrado_y_confirma(monkeypatch):
    m = Mundo(monkeypatch, tiene_totp=False)
    r = svc.enrolar_totp_iniciar(USUARIO)
    secreto = r["secreto"]
    sql, params = m.escrituras[-1]
    assert secreto not in params[0] and totp.descifrar(params[0]) == secreto
    m.perfil["totp_secreto_cifrado"] = params[0]
    with pytest.raises(HTTPException):
        svc.enrolar_totp_confirmar(USUARIO, "000000" if totp.codigo(secreto, totp.contador_en(AHORA.timestamp())) != "000000" else "111111", AHORA)
    assert svc.enrolar_totp_confirmar(USUARIO, totp.codigo(secreto, totp.contador_en(AHORA.timestamp())), AHORA)["ok"]


class _Cur:
    def __init__(self, log):
        self.log, self.rowcount = log, 1

    def execute(self, sql, params=None):
        self.log.append((sql, params))

    def close(self):
        pass


class _Conn:
    def __init__(self):
        self.log = []

    def cursor(self):
        return _Cur(self.log)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def test_el_otp_no_llega_a_la_bd_ni_a_los_logs(monkeypatch, caplog):
    m = Mundo(monkeypatch)
    conn = _Conn()
    monkeypatch.setattr(svc, "_log", _LOG_REAL)
    monkeypatch.setattr(svc, "_escribir", _ESCRIBIR_REAL)
    monkeypatch.setattr(svc, "get_db_connection", lambda: conn)
    monkeypatch.setattr(svc, "exigir_tablas", lambda cur, *t: None)
    monkeypatch.setattr(svc, "_guardar_intentos", lambda *a: None)
    m.mineduc = mineduc.ResultadoMineduc("invalido", 200, mineduc.redactar('{"OTP": "%s"}' % OTP, OTP), 5)
    caplog.set_level(logging.DEBUG)
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert OTP not in str(e.value.detail)
    assert conn.log, "debía escribir la bitácora"
    for sql, params in conn.log:
        assert OTP not in sql and OTP not in repr(params)
    assert OTP not in caplog.text


class _CurFirma:
    """Simula firma_asistencia para registrar_firma."""

    def __init__(self):
        self.filas = []  # dicts
        self._ultimo = []
        self.rowcount = 0

    def execute(self, sql, params=None):
        if sql.startswith("UPDATE matriculas.firma_asistencia SET estado = 'reemplazada'"):
            self._ultimo = []
            for f in self.filas:
                if f["estado"] == "vigente" and (f["id_curso"], f["fecha"], f["id_bloque"]) == tuple(params):
                    f["estado"] = "reemplazada"
                    self._ultimo.append((f["id"],))
        elif sql.startswith("INSERT INTO matriculas.firma_asistencia"):
            fila = {"id": len(self.filas) + 1, "id_curso": params[0], "fecha": params[1], "id_bloque": params[2],
                    "via": params[5], "huella": params[6], "n": params[7], "estado": "vigente", "reemplazada_por": None}
            assert sum(1 for f in self.filas if f["estado"] == "vigente"
                       and (f["id_curso"], f["fecha"], f["id_bloque"]) == (fila["id_curso"], fila["fecha"], fila["id_bloque"])) == 0
            self.filas.append(fila)
            self._ultimo = [(fila["id"],)]
        elif sql.startswith("UPDATE matriculas.firma_asistencia SET reemplazada_por"):
            for f in self.filas:
                if f["id"] in params[1]:
                    f["reemplazada_por"] = params[0]

    def fetchall(self):
        return self._ultimo

    def fetchone(self):
        return self._ultimo[0]


def test_reemplazo_de_firma_deja_una_sola_vigente():
    cur = _CurFirma()
    curso = {"id_curso": 7}
    lista = [{"id_estudiante": 1, "estado": "P"}, {"id_estudiante": 2, "estado": "A"}]
    r1 = svc.registrar_firma(cur, curso, "2027-05-10", 0, lista, USUARIO, "mineduc", RUN)
    lista[1]["estado"] = "P"
    r2 = svc.registrar_firma(cur, curso, "2027-05-10", 0, lista, USUARIO, "totp_rgm", RUN)
    assert not r1["reemplazo"] and r2["reemplazo"] and r1["huella"] != r2["huella"]
    estados = [f["estado"] for f in cur.filas]
    assert estados == ["reemplazada", "vigente"] and cur.filas[0]["reemplazada_por"] == 2

def test_totp_reutilizado_por_carrera_se_rechaza_si_el_update_condicional_no_afecta_filas(monkeypatch):
    m = Mundo(monkeypatch)
    m.logs.append(("mineduc", "error_red", AHORA))
    monkeypatch.setattr(svc, "_escribir", lambda sql, params: 0)
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "totp_rgm", _codigo_totp(), AHORA)
    assert e.value.status_code == 422
    assert m.logs[-1][:2] == ("totp_rgm", "reutilizado")


def test_registrar_run_sin_insercion_responde_409(monkeypatch):
    Mundo(monkeypatch)
    monkeypatch.setattr(svc, "_perfil", lambda id_usuario: None)
    monkeypatch.setattr(svc, "_escribir", lambda sql, params: 0)
    with pytest.raises(HTTPException) as e:
        svc.registrar_run(USUARIO, RUN)
    assert e.value.status_code == 409



def test_registrar_run_de_otro_usuario_responde_409(monkeypatch):
    m = Mundo(monkeypatch)
    monkeypatch.setattr(svc, "_perfil", lambda id_usuario: None)
    m.en_uso = True
    with pytest.raises(HTTPException) as e:
        svc.registrar_run(USUARIO, RUN)
    assert e.value.status_code == 409 and not m.escrituras


def test_cambiar_run_ti_duplicado_responde_409_y_revoca_respaldo(monkeypatch):
    m = Mundo(monkeypatch)
    ti = {"id_usuario": 1, "rol": "admin_slep"}
    m.en_uso = True
    with pytest.raises(HTTPException) as e:
        svc.cambiar_run_ti(ti, 5, RUN)
    assert e.value.status_code == 409 and not m.escrituras
    m.en_uso = False
    svc.cambiar_run_ti(ti, 5, RUN)
    assert "totp_secreto_cifrado = NULL" in m.escrituras[-1][0]


def test_no_se_activa_el_respaldo_sin_verificacion_mineduc_previa(monkeypatch):
    m = Mundo(monkeypatch, tiene_totp=False)
    m.verificado = False
    with pytest.raises(HTTPException) as e:
        svc.enrolar_totp_iniciar(USUARIO)
    assert e.value.status_code == 409 and not m.escrituras
    m.verificado = True
    assert "secreto" in svc.enrolar_totp_iniciar(USUARIO)


def test_respaldo_no_se_acepta_si_el_run_no_fue_verificado_con_mineduc(monkeypatch):
    m = Mundo(monkeypatch)
    m.logs.append(("mineduc", "error_red", AHORA))
    m.verificado = False
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "totp_rgm", _codigo_totp(), AHORA)
    assert e.value.status_code == 409


def test_estado_de_firma_provisoria_ratificada_y_mineduc():
    assert svc._estado_de_firma("mineduc", None) == "firmada"
    assert svc._estado_de_firma("totp_rgm", None) == "provisoria"
    assert svc._estado_de_firma("totp_rgm", AHORA) == "ratificada"


def _provisoria(monkeypatch, **cambios):
    f = {"id_usuario": 5, "run": RUN, "huella": "h", "huella_actual": "h"}
    f.update(cambios)
    monkeypatch.setattr(svc, "_firma_para_ratificar", lambda id_firma: f)


def test_ratificar_con_codigo_mineduc_marca_la_firma(monkeypatch):
    m = Mundo(monkeypatch)
    _provisoria(monkeypatch)
    assert svc.ratificar_firma(USUARIO, 10, OTP, AHORA) == {"ok": True, "estado": "ratificada"}
    assert "ratificada_en = now()" in m.escrituras[-1][0] and m.escrituras[-1][1] == (RUN, 10)
    assert all(OTP not in str(e) for e in m.escrituras)


def test_ratificar_rechaza_contenido_cambiado_otro_firmante_y_mineduc_invalido(monkeypatch):
    m = Mundo(monkeypatch)
    _provisoria(monkeypatch, huella_actual="otra")
    with pytest.raises(HTTPException) as e:
        svc.ratificar_firma(USUARIO, 10, OTP, AHORA)
    assert e.value.status_code == 409 and not m.logs
    _provisoria(monkeypatch, id_usuario=99)
    with pytest.raises(HTTPException) as e:
        svc.ratificar_firma(USUARIO, 10, OTP, AHORA)
    assert e.value.status_code == 403
    _provisoria(monkeypatch)
    m.mineduc = mineduc.ResultadoMineduc("invalido", 200, "{}", 5)
    with pytest.raises(HTTPException) as e:
        svc.ratificar_firma(USUARIO, 10, OTP, AHORA)
    assert e.value.status_code == 422 and not any("ratificada_en" in q for q, _ in m.escrituras)


def test_ratificar_firma_inexistente_o_ya_ratificada_responde_404(monkeypatch):
    Mundo(monkeypatch)
    monkeypatch.setattr(svc, "_firma_para_ratificar", lambda id_firma: None)
    with pytest.raises(HTTPException) as e:
        svc.ratificar_firma(USUARIO, 10, OTP, AHORA)
    assert e.value.status_code == 404


def test_auto_revocacion_no_reinicia_intentos_ni_bloqueo_pero_la_de_ti_si(monkeypatch):
    m = Mundo(monkeypatch)
    svc.revocar_totp(USUARIO)
    sql_propio = m.escrituras[-1][0]
    assert "intentos_fallidos" not in sql_propio and "bloqueado_hasta" not in sql_propio
    ti = {"id_usuario": 1, "rol": "admin_slep", "sub": "ti@slepvalparaiso.cl"}
    svc.revocar_totp(ti, 9)
    sql_ti = m.escrituras[-1][0]
    assert "intentos_fallidos = 0" in sql_ti and "bloqueado_hasta = NULL" in sql_ti


def test_bloqueado_sigue_bloqueado_tras_auto_revocar(monkeypatch):
    m = Mundo(monkeypatch)
    m.mineduc = mineduc.ResultadoMineduc("invalido", 200, "{}", 5)
    for _ in range(5):
        with pytest.raises(HTTPException):
            svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    svc.revocar_totp(USUARIO)
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA + timedelta(minutes=1))
    assert e.value.status_code == 429


def test_reserva_atomica_bloquea_la_rafaga_sin_pasar_de_cinco_intentos(monkeypatch):
    m = Mundo(monkeypatch)
    m.mineduc = mineduc.ResultadoMineduc("invalido", 200, "{}", 5)
    consultas = []
    monkeypatch.setattr(mineduc, "verificar", lambda run, otp, ahora: consultas.append(1) or m.mineduc)
    # Aunque la lectura previa del perfil siga mostrando "no bloqueado" (peticiones en paralelo),
    # la reserva atomica deja pasar solo 5 consultas a Mineduc.
    estados = []
    for _ in range(8):
        m.perfil_visto = dict(m.perfil)
        monkeypatch.setattr(svc, "_perfil", lambda id_usuario, v=dict(m.perfil, bloqueado_hasta=None): v)
        try:
            svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
        except HTTPException as e:
            estados.append(e.value.status_code if hasattr(e, "value") else e.status_code)
    assert len(consultas) == 5
    assert estados[:5] == [422, 422, 422, 422, 429] and estados[5:] == [429, 429, 429]


def test_error_red_devuelve_el_intento_reservado(monkeypatch):
    m = Mundo(monkeypatch, intentos=2)
    m.mineduc = mineduc.ResultadoMineduc("error_red", None, "sin respuesta", 5)
    with pytest.raises(HTTPException) as e:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert e.value.status_code == 503
    assert m.perfil["intentos_fallidos"] == 2


def test_tope_de_verificaciones_aplica_tambien_a_error_red(monkeypatch):
    m = Mundo(monkeypatch)
    m.mineduc = mineduc.ResultadoMineduc("error_red", None, "sin respuesta", 5)
    for _ in range(reglas.FIRMA_TOPE_VERIFICACIONES):
        with pytest.raises(HTTPException) as e:
            svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
        assert e.value.status_code == 503
    consultas = []
    monkeypatch.setattr(mineduc, "verificar", lambda run, otp, ahora: consultas.append(1) or m.mineduc)
    with pytest.raises(HTTPException) as e2:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert e2.value.status_code == 429 and not consultas
    with pytest.raises(HTTPException) as e3:
        svc.verificar_firma(USUARIO, "totp_rgm", _codigo_totp(), AHORA)
    assert e3.value.status_code == 429
    # fuera de la ventana vuelve a permitirse
    m.logs = [(v, r, c - timedelta(minutes=reglas.FIRMA_TOPE_VENTANA_MINUTOS + 1)) for v, r, c in m.logs]
    with pytest.raises(HTTPException) as e4:
        svc.verificar_firma(USUARIO, "mineduc", OTP, AHORA)
    assert e4.value.status_code == 503


def test_registrar_run_con_carrera_de_unicidad_responde_409(monkeypatch):
    Mundo(monkeypatch)
    monkeypatch.setattr(svc, "_perfil", lambda id_usuario: None)

    def _viola(sql, params):
        raise svc.UniqueViolation("duplicate key")

    monkeypatch.setattr(svc, "_escribir", _viola)
    with pytest.raises(HTTPException) as e:
        svc.registrar_run(USUARIO, RUN)
    assert e.value.status_code == 409 and e.value.detail == svc.MENSAJE_RUN_EN_USO
    ti = {"id_usuario": 1, "rol": "admin_slep"}
    with pytest.raises(HTTPException) as e2:
        svc.cambiar_run_ti(ti, 9, RUN)
    assert e2.value.status_code == 409


def test_url_de_mineduc_solo_https(monkeypatch):
    monkeypatch.setenv("FIRMA_MINEDUC_URL", "http://apiede.mineduc.cl/otp/verify-otp")
    with pytest.raises(RuntimeError):
        mineduc.validar_configuracion()
    llamadas = []
    monkeypatch.setattr(mineduc.requests, "get", lambda *a, **k: llamadas.append(1))
    r = mineduc.verificar(RUN, OTP, AHORA)
    assert r.resultado == "desconocido" and not llamadas and OTP not in r.respuesta_cruda_sin_otp
    monkeypatch.setenv("FIRMA_MINEDUC_URL", "https://apiede.mineduc.cl/otp/verify-otp")
    mineduc.validar_configuracion()
    monkeypatch.delenv("FIRMA_MINEDUC_URL")
    mineduc.validar_configuracion()
