"""Recuperacion y cambio de PIN: codigo de un solo uso, vencimiento, intentos y limites de envio (sin base de datos)."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from services import pin_recuperacion as pr
from services import seguridad_service as seg

CLAVE = "clave-de-prueba"
CORREO = "ana@slepvalparaiso.cl"
T0 = datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc)


class RepoFalso:
    """Mismo contrato que RepoBD, en memoria."""

    def __init__(self):
        self.filas = []
        self.commits = 0

    def envios_desde(self, correo, desde):
        return [f["creado_en"] for f in self.filas if f["correo"] == correo and f["creado_en"] >= desde]

    def invalidar_pendientes(self, correo, ahora):
        for f in self.filas:
            if f["correo"] == correo and f["usado_en"] is None and f["invalidado_en"] is None:
                f["invalidado_en"] = ahora

    def crear(self, correo, codigo_hash, expira_en, ip):
        self.filas.append({"id": len(self.filas) + 1, "correo": correo, "codigo_hash": codigo_hash, "expira_en": expira_en,
                           "intentos": 0, "usado_en": None, "invalidado_en": None, "creado_en": self.ahora})
        return len(self.filas)

    def invalidar(self, id_codigo, ahora):
        self.filas[id_codigo - 1]["invalidado_en"] = ahora

    def vigente_para_actualizar(self, correo):
        for f in reversed(self.filas):
            if f["correo"] == correo and f["usado_en"] is None and f["invalidado_en"] is None:
                return dict(f)
        return None

    def sumar_intento(self, id_codigo):
        self.filas[id_codigo - 1]["intentos"] += 1
        return self.filas[id_codigo - 1]["intentos"]

    def marcar_usado(self, id_codigo, ahora):
        self.filas[id_codigo - 1]["usado_en"] = ahora

    def confirmar(self):
        self.commits += 1


def solicitar(repo, ahora, enviados, ok=True):
    repo.ahora = ahora

    def enviar(correo, codigo, vigencia):
        enviados.append((correo, codigo, vigencia))
        return ok, ""
    return pr.solicitar_codigo(repo, CORREO, CLAVE, enviar, ahora=ahora)


def test_el_codigo_se_guarda_solo_como_hash():
    repo, enviados = RepoFalso(), []
    r = solicitar(repo, T0, enviados)
    codigo = enviados[0][1]
    assert len(codigo) == 6 and codigo.isdigit()
    guardado = repo.filas[0]["codigo_hash"]
    assert codigo not in guardado and guardado == pr.hash_codigo(CORREO, codigo, CLAVE)
    assert r["correo"] == "an*@slepvalparaiso.cl" and r["vigencia_minutos"] == 10
    assert codigo not in str(r)


def test_codigo_correcto_aplica_pin_y_es_de_un_solo_uso():
    repo, enviados, aplicado = RepoFalso(), [], []
    solicitar(repo, T0, enviados)
    codigo = enviados[0][1]
    pr.confirmar_codigo(repo, CORREO, codigo, CLAVE, lambda: aplicado.append(1), ahora=T0 + timedelta(minutes=2))
    assert aplicado == [1] and repo.filas[0]["usado_en"] is not None
    with pytest.raises(HTTPException) as e:
        pr.confirmar_codigo(repo, CORREO, codigo, CLAVE, lambda: aplicado.append(2), ahora=T0 + timedelta(minutes=3))
    assert e.value.status_code == 400 and aplicado == [1]


def test_codigo_vencido():
    repo, enviados, aplicado = RepoFalso(), [], []
    solicitar(repo, T0, enviados)
    with pytest.raises(HTTPException) as e:
        pr.confirmar_codigo(repo, CORREO, enviados[0][1], CLAVE, lambda: aplicado.append(1),
                            ahora=T0 + timedelta(minutes=pr.VIGENCIA_MINUTOS, seconds=1))
    assert e.value.status_code == 400 and "venció" in e.value.detail and not aplicado
    assert repo.filas[0]["invalidado_en"] is not None


def test_cinco_intentos_incorrectos_invalidan_el_codigo_aunque_luego_acierte():
    repo, enviados, aplicado = RepoFalso(), [], []
    solicitar(repo, T0, enviados)
    bueno = enviados[0][1]
    malo = "000000" if bueno != "000000" else "111111"
    for i in range(pr.MAX_INTENTOS_CODIGO):
        with pytest.raises(HTTPException) as e:
            pr.confirmar_codigo(repo, CORREO, malo, CLAVE, lambda: aplicado.append(1), ahora=T0 + timedelta(minutes=1))
        assert e.value.status_code == 400
    with pytest.raises(HTTPException):
        pr.confirmar_codigo(repo, CORREO, bueno, CLAVE, lambda: aplicado.append(1), ahora=T0 + timedelta(minutes=2))
    assert not aplicado


def test_un_codigo_nuevo_invalida_el_anterior():
    repo, enviados = RepoFalso(), []
    solicitar(repo, T0, enviados)
    solicitar(repo, T0 + timedelta(minutes=2), enviados)
    primero, segundo = enviados[0][1], enviados[1][1]
    if primero != segundo:
        with pytest.raises(HTTPException):
            pr.confirmar_codigo(repo, CORREO, primero, CLAVE, lambda: None, ahora=T0 + timedelta(minutes=3))
    pr.confirmar_codigo(repo, CORREO, segundo, CLAVE, lambda: None, ahora=T0 + timedelta(minutes=3))


def test_limite_de_envios_por_hora_y_pausa():
    repo, enviados = RepoFalso(), []
    solicitar(repo, T0, enviados)
    with pytest.raises(HTTPException) as e:
        solicitar(repo, T0 + timedelta(seconds=30), enviados)
    assert e.value.status_code == 429
    solicitar(repo, T0 + timedelta(minutes=2), enviados)
    solicitar(repo, T0 + timedelta(minutes=4), enviados)
    with pytest.raises(HTTPException) as e2:
        solicitar(repo, T0 + timedelta(minutes=6), enviados)
    assert e2.value.status_code == 429 and len(enviados) == 3
    solicitar(repo, T0 + timedelta(minutes=61), enviados)
    assert len(enviados) == 4


def test_si_el_correo_falla_el_codigo_queda_invalido():
    repo, enviados = RepoFalso(), []
    with pytest.raises(HTTPException) as e:
        solicitar(repo, T0, enviados, ok=False)
    assert e.value.status_code == 503
    assert repo.vigente_para_actualizar(CORREO) is None


def test_sin_codigo_pedido_no_hay_nada_que_confirmar():
    with pytest.raises(HTTPException) as e:
        pr.confirmar_codigo(RepoFalso(), CORREO, "123456", CLAVE, lambda: None, ahora=T0)
    assert e.value.status_code == 400


def test_el_codigo_de_otro_correo_no_sirve():
    repo, enviados = RepoFalso(), []
    solicitar(repo, T0, enviados)
    assert pr.hash_codigo("otra@slepvalparaiso.cl", enviados[0][1], CLAVE) != repo.filas[0]["codigo_hash"]


# ---------------------------------------------------------------- cambio de PIN y validaciones del servicio
def test_cambiar_pin_valida_antes_de_tocar_la_base():
    usuario = {"sub": CORREO}
    with pytest.raises(HTTPException) as e:
        seg.cambiar_pin(usuario, "482913", "528461", "528460")
    assert e.value.status_code == 422 and "no coinciden" in e.value.detail
    with pytest.raises(HTTPException) as e2:
        seg.cambiar_pin(usuario, "482913", "111111", "111111")
    assert e2.value.status_code == 422
    with pytest.raises(HTTPException) as e3:
        seg.cambiar_pin(usuario, "482913", "482913", "482913")
    assert e3.value.status_code == 422 and "distinto" in e3.value.detail


def test_confirmar_recuperacion_valida_formato_antes_de_tocar_la_base():
    usuario = {"sub": CORREO}
    with pytest.raises(HTTPException) as e:
        seg.confirmar_recuperacion(usuario, "12ab56", "528461", "528461")
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e2:
        seg.confirmar_recuperacion(usuario, "123456", "528461", "000000")
    assert e2.value.status_code == 422


class _Cur:
    """Cursor minimo para probar el cambio de PIN contra una fila de usuario_seguridad."""

    def __init__(self, fila):
        self.fila, self.ejecutadas, self._ultima = fila, [], ""

    def execute(self, sql, params=()):
        self._ultima = sql
        self.ejecutadas.append((sql, params))
        if sql.startswith("UPDATE") and "intentos_fallidos = %s" in sql:
            self.fila = (self.fila[0], params[0], params[1])

    def fetchone(self):
        if "usuario_seguridad" in self._ultima and self._ultima.startswith("SELECT pin_hash"):
            return self.fila
        return None


class _Conn:
    def commit(self):
        pass


def test_comprobar_pin_cuenta_intentos_y_bloquea_como_el_ingreso():
    fila = (seg._hash_pin("482913"), 0, None)
    cur = _Cur(fila)
    for restantes in (4, 3, 2, 1):
        with pytest.raises(HTTPException) as e:
            seg._comprobar_pin(cur, _Conn(), CORREO, "000001", ingreso=False)
        assert e.value.status_code == 422 and f"{restantes} intentos" in e.value.detail
    with pytest.raises(HTTPException) as e:
        seg._comprobar_pin(cur, _Conn(), CORREO, "000001", ingreso=False)
    assert e.value.status_code == 423
    cur.fila = (cur.fila[0], 0, None)
    seg._comprobar_pin(cur, _Conn(), CORREO, "482913", ingreso=False)
    assert not any("ultimo_ingreso" in s for s, _ in cur.ejecutadas)
