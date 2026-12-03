"""Respuestas reales del verificador OTP del Mineduc observadas en producción (dic 2026)."""
from services import firma_otp_mineduc as m

RUT = "24039623-8"
VALIDO = '{"statusCode": 200, "body": "[{\\"RUT\\": \\"24039623-8\\", \\"O\\": 0, \\"OTPVERIFY\\": true}]"}'
INVALIDO = '{"statusCode": 200, "body": "[{\\"RUT\\": \\"24039623-8\\", \\"O\\": 0, \\"OTPVERIFY\\": false}]"}'
NO_EXISTE = '{"statusCode": 200, "body": "[{\\"RUT\\": \\"11111111-1\\", \\"O\\": 0, \\"OTPVERIFY\\": \\"RUT_NO_EXISTE\\"}]"}'


def test_booleano_true_es_valido():
    assert m.parsear_respuesta(200, VALIDO, RUT) == "valido"


def test_booleano_false_es_invalido():
    assert m.parsear_respuesta(200, INVALIDO, RUT) == "invalido"


def test_rut_no_existe_es_invalido():
    assert m.parsear_respuesta(200, NO_EXISTE, "11111111-1") == "invalido"


def test_true_con_rut_distinto_no_es_valido():
    assert m.parsear_respuesta(200, VALIDO, "11111111-1") == "desconocido"


def test_true_con_status_interno_distinto_no_es_valido():
    texto = VALIDO.replace('"statusCode": 200', '"statusCode": 202')
    assert m.parsear_respuesta(200, texto, RUT) == "desconocido"
