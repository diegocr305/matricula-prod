"""Tests del parser del LOG del contenedor EDE (LOG sintético, sin datos personales reales)."""
import json

from ede_export.resumen_check import parsear_log


def _ev(modulo, mensaje, nivel="INFO"):
    return json.dumps({"time": "t", "module": modulo, "levelname": nivel, "message": mensaje})


LOG = "\n".join([
    _ev("fn2EA", "fn2EA iniciando..."),
    _ev("fn2EA", "Rechazado", "ERROR"),
    _ev("fn2EA", "errores encontrados: {1: ['apoderado alumno sin region', 'apoderado alumno sin ciudad'], "
                 "4: ['apoderado alumno sin region']}", "ERROR"),
    _ev("fn3F3", "Aprobado"),
    _ev("fn0FB", "S/Datos"),
    _ev("fn3FB", "S/Datos"),
    _ev("fn0FA", "Los siguientes estudiantes no tienen personas autorizadas. ['22112559-2', '100587549-4']", "ERROR"),
    _ev("fn0FA", "Rechazado", "ERROR"),
    _ev("checkSQLiteEDE", "{'fn2EA': False, 'fn3F3': True, 'fn0FB': True, 'fn3FB': False, 'fn0FA': False, 'fn3F0': True}"),
])


def test_estados_por_funcion():
    r = parsear_log(LOG)["funciones"]
    assert r["fn2EA"]["estado"] == "rechazado"
    assert r["fn3F3"]["estado"] == "aprobado" and not r["fn3F3"]["vacuo"]
    assert r["fn0FB"]["estado"] == "aprobado" and r["fn0FB"]["vacuo"]
    assert r["fn3FB"]["estado"] == "sin_datos"
    assert r["fn3F0"]["estado"] == "aprobado"


def test_motivos_agregados_con_conteo():
    r = parsear_log(LOG)["funciones"]["fn2EA"]
    assert r["motivos"] == {"apoderado alumno sin region": 2, "apoderado alumno sin ciudad": 1}
    assert r["personas_con_error"] == 2


def test_no_filtra_ruts():
    salida = json.dumps(parsear_log(LOG))
    assert "22112559" not in salida and "100587549" not in salida
    assert parsear_log(LOG)["funciones"]["fn0FA"]["afectados"] == 2


def test_totales_y_familias():
    r = parsear_log(LOG)
    assert r["totales"]["aprobado"] == 3
    assert r["por_familia"]["fn3"]["aprobado"] == 2
