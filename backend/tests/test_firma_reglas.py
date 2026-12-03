"""Reglas puras de la firma docente: huella, bloqueo, respaldo, obligatoriedad."""
from datetime import datetime, timedelta, timezone

import reglas_firma as r

AHORA = datetime(2027, 5, 10, 12, 0, tzinfo=timezone.utc)
LISTA = [{"id_estudiante": 3, "estado": "P"}, {"id_estudiante": 1, "estado": "A"}, {"id_estudiante": 2, "estado": "P"}]


def test_huella_estable_e_independiente_del_orden():
    h = r.huella_asistencia(7, "2027-05-10", 0, LISTA)
    assert len(h) == 64
    assert h == r.huella_asistencia(7, "2027-05-10", 0, list(reversed(LISTA)))


def test_huella_cambia_si_cambia_un_estado_o_el_contexto():
    h = r.huella_asistencia(7, "2027-05-10", 0, LISTA)
    otra = [dict(i) for i in LISTA]
    otra[0]["estado"] = "A"
    assert h != r.huella_asistencia(7, "2027-05-10", 0, otra)
    assert h != r.huella_asistencia(8, "2027-05-10", 0, LISTA)
    assert h != r.huella_asistencia(7, "2027-05-11", 0, LISTA)
    assert h != r.huella_asistencia(7, "2027-05-10", 1, LISTA)


def test_bloqueo_tras_cinco_fallos_y_expira_a_los_15_minutos():
    intentos, bloqueo = 0, None
    for i in range(r.FIRMA_MAX_INTENTOS - 1):
        intentos, bloqueo = r.siguiente_estado_intentos(intentos, True, AHORA)
        assert bloqueo is None and intentos == i + 1
    intentos, bloqueo = r.siguiente_estado_intentos(intentos, True, AHORA)
    assert bloqueo == AHORA + timedelta(minutes=15) and intentos == 0
    assert r.bloqueado(bloqueo, AHORA + timedelta(minutes=14))
    assert not r.bloqueado(bloqueo, AHORA + timedelta(minutes=15, seconds=1))
    assert r.minutos_restantes(bloqueo, AHORA) >= 15


def test_un_acierto_reinicia_los_intentos():
    assert r.siguiente_estado_intentos(4, False, AHORA) == (0, None)


def test_respaldo_solo_con_error_red_reciente_sin_invalido_posterior():
    reciente = AHORA - timedelta(minutes=3)
    assert r.respaldo_habilitado([("error_red", reciente)], AHORA)
    assert not r.respaldo_habilitado([], AHORA)
    assert not r.respaldo_habilitado([("error_red", AHORA - timedelta(minutes=11))], AHORA)
    assert not r.respaldo_habilitado([("invalido", reciente)], AHORA)
    assert not r.respaldo_habilitado(
        [("error_red", AHORA - timedelta(minutes=5)), ("invalido", AHORA - timedelta(minutes=2))], AHORA)
    assert r.respaldo_habilitado(
        [("invalido", AHORA - timedelta(minutes=6)), ("error_red", AHORA - timedelta(minutes=2))], AHORA)


def test_firma_obligatoria_por_entorno(monkeypatch):
    monkeypatch.delenv("FIRMA_OBLIGATORIA", raising=False)
    assert r.firma_obligatoria() is False
    monkeypatch.setenv("FIRMA_OBLIGATORIA", "true")
    assert r.firma_obligatoria() is True
    monkeypatch.setenv("FIRMA_OBLIGATORIA", "false")
    assert r.firma_obligatoria() is False


def test_puede_firmar_roles():
    for rol in ("Colegio", "Matriculador", "Docente_Jefe"):
        assert r.puede_firmar(rol)
    for rol in ("Visualizador_Colegio", "UATP", "Visualizador_SLEP", "Planificacion_SLEP", "admin_slep"):
        assert not r.puede_firmar(rol)