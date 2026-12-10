from services.matricula_service import estado_inicial_matricula


def test_digital_nace_pendiente_firma():
    assert estado_inicial_matricula("Digital") == "Pendiente Firma"
    assert estado_inicial_matricula(" digital ") == "Pendiente Firma"


def test_manual_y_vacio_nacen_activa():
    assert estado_inicial_matricula("Manual") == "Activa"
    assert estado_inicial_matricula(None) == "Activa"
    assert estado_inicial_matricula("") == "Activa"


def test_nueva_digital_programa_invitacion():
    import reglas_correo_estado
    assert reglas_correo_estado.puede_invitar(None, estado_inicial_matricula('Digital'), 'Digital')
    assert not reglas_correo_estado.puede_invitar(None, estado_inicial_matricula('Manual'), 'Manual')

