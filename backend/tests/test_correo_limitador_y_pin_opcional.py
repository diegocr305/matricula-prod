import pytest

from services import correo_limitador as cl
from services import seguridad_service as seg


@pytest.fixture(autouse=True)
def limpio(monkeypatch):
    cl._envios.clear()
    cl._recientes.clear()
    cl._ultimo_envio = 0.0
    for v in ("CORREO_MAX_POR_HORA", "CORREO_MAX_POR_DIA", "CORREO_DEDUPE_MINUTOS", "CORREO_PAUSA_MIN_S",
              "CORREO_PAUSA_MAX_S", "CORREO_PAUSA_URGENTE_S", "PIN_INGRESO_OBLIGATORIO"):
        monkeypatch.delenv(v, raising=False)
    yield


def test_tope_por_hora(monkeypatch):
    monkeypatch.setenv("CORREO_MAX_POR_HORA", "2")
    cl._envios.extend([1000.0, 1001.0])
    with pytest.raises(cl.LimiteCorreoExcedido):
        cl.comprobar_limites("a@x.cl", "s", False, 1002.0)


def test_tope_por_hora_se_libera_despues_de_una_hora(monkeypatch):
    monkeypatch.setenv("CORREO_MAX_POR_HORA", "2")
    cl._envios.extend([1000.0, 1001.0])
    cl.comprobar_limites("a@x.cl", "s", False, 1000.0 + 3700)


def test_tope_por_dia(monkeypatch):
    monkeypatch.setenv("CORREO_MAX_POR_DIA", "1")
    cl._envios.append(1000.0)
    with pytest.raises(cl.LimiteCorreoExcedido):
        cl.comprobar_limites("a@x.cl", "s", True, 1000.0 + 7200)


def test_duplicado_bloqueado_salvo_urgente():
    cl._recientes[("a@x.cl", "s")] = 1000.0
    with pytest.raises(cl.CorreoDuplicado):
        cl.comprobar_limites("a@x.cl", "s", False, 1060.0)
    cl.comprobar_limites("a@x.cl", "s", True, 1060.0)
    cl.comprobar_limites("a@x.cl", "s", False, 1000.0 + 11 * 60)


def test_pausa_aleatoria_dentro_del_rango(monkeypatch):
    monkeypatch.setenv("CORREO_PAUSA_MIN_S", "3")
    monkeypatch.setenv("CORREO_PAUSA_MAX_S", "8")
    cl._ultimo_envio = 100.0
    for _ in range(50):
        assert 3.0 <= cl.pausa_necesaria(False, 100.0) <= 8.0
    assert cl.pausa_necesaria(False, 200.0) == 0.0
    assert cl.pausa_necesaria(True, 100.0) == 1.0


def test_pin_obligatorio_por_defecto_y_desactivable(monkeypatch):
    assert seg.pin_ingreso_obligatorio() is True
    monkeypatch.setenv("PIN_INGRESO_OBLIGATORIO", "false")
    assert seg.pin_ingreso_obligatorio() is False


def test_continuar_sin_pin_rechazado_si_el_pin_es_obligatorio():
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as e:
        seg.continuar_sin_pin({"sub": "a@slepvalparaiso.cl"})
    assert e.value.status_code == 403
