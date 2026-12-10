from services.utils import validar_rut


def test_ipe_nuevos_sin_validar_dv():
    assert validar_rut("200087694-4")
    assert validar_rut("2000876944")
    assert validar_rut("200.087.694-4")
    assert validar_rut("100587549-4")
    assert validar_rut("100587549")


def test_run_sigue_validando_dv():
    assert validar_rut("12345678-5")
    assert not validar_rut("12345678-4")
    assert not validar_rut("123456784")
    assert not validar_rut("24903839-2")
