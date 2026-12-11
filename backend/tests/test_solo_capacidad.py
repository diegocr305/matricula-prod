"""Solo capacidad autorizada: los cupos y las vacantes los calcula el sistema (steering 23 y 28)."""
import reglas_oferta as ro
def fila(**kw):
    base = {"cod_tipo_ensenanza": 110, "cod_grado": 7, "letra": "A", "curso_etiqueta": "7\u00b0 B\u00e1sico A",
            "capacidad_autorizada": 45, "cupos_ofrecidos": 9, "matriculados": 0, "en_proceso": 24}
    base.update(kw)
    return base
def test_validar_iguala_cupos_a_la_capacidad_e_ignora_lo_enviado():
    v = ro.validar_fila_oferta(fila())
    assert v["capacidad_autorizada"] == 45 and v["cupos_ofrecidos"] == 45
def test_validar_fila_legada_sin_capacidad_usa_los_cupos_como_capacidad():
    v = ro.validar_fila_oferta(fila(capacidad_autorizada=None, cupos_ofrecidos=30))
    assert v["capacidad_autorizada"] == 30 and v["cupos_ofrecidos"] == 30
def test_vacantes_descuentan_continuidad_y_nuevos_sae():
    # 7\u00b0 con 24 alumnos que continuan y 6 nuevos SAE, capacidad 45: quedan 15 vacantes (no 9).
    filas = ro.anexar_vacantes([fila(matriculados=0, en_proceso=24)], {(110, 7): 6})
    f = filas[0]
    assert f["por_confirmar"] == 24 and f["nuevos_sae_grado"] == 6
    assert f["vacantes_hoy"] == 45 and f["vacantes_proyectadas"] == 15
def test_vacantes_con_matriculados_y_varios_cursos_en_el_grado():
    filas = ro.anexar_vacantes([fila(letra="A", matriculados=10, en_proceso=5), fila(letra="B", matriculados=20, en_proceso=0)], {(110, 7): 10})
    assert [f["vacantes_hoy"] for f in filas] == [35, 25]
    assert {f["vacantes_proyectadas"] for f in filas} == {90 - 35 - 10} and filas[0]["cursos_en_grado"] == 2
def test_sin_capacidad_no_hay_vacantes_calculadas():
    f = ro.anexar_vacantes([fila(capacidad_autorizada=None, cupos_ofrecidos=None)], {})[0]
    assert f["vacantes_hoy"] is None and f["vacantes_proyectadas"] is None
def test_sobrecupo_bloquea_por_capacidad_aunque_cupos_ofrecidos_diga_otra_cosa():
    assert ro.limite_cupos(45, 9) == 45
    assert ro.limite_cupos(None, 30) == 30
    assert ro.bloquea_matricula_por_cupos(ro.limite_cupos(45, 9), 45, False) is True
    assert ro.bloquea_matricula_por_cupos(ro.limite_cupos(45, 9), 44, False) is False
def test_combinar_calcula_vacantes_con_la_capacidad():
    cursos = [{"cod_tipo_ensenanza": 110, "cod_grado": 7, "letra": "A", "curso_etiqueta": "7\u00b0 B\u00e1sico A", "matriculados": 20, "en_proceso": 4}]
    ofertas = [{"cod_tipo_ensenanza": 110, "cod_grado": 7, "letra": "A", "curso_etiqueta": "7\u00b0 B\u00e1sico A",
                "capacidad_autorizada": 45, "cupos_ofrecidos": 9, "reconocimiento_oficial": True, "rex_reconocimiento_numero": "1"}]
    f = ro.combinar_cursos_y_oferta(cursos, ofertas)[0]
    assert f["vacantes"] == 25 and f["cupos"] == 45 and f["semaforo"] == "ok"
