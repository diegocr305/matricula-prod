import io
import openpyxl
import services.proyeccion_service as ps


def _f(rbd, req, proy, mat, pc, mat_old):
    return {"rbd": rbd, "nombre": "C" + rbd, "semaforo": "verde", "estado": "activo", "estructura_confirmada": True,
            "fecha_activacion": None, "sae": "cargada", "cursos_estructura": 1, "cursos_sin_capacidad": 0, "proyectados": proy,
            "nuevos_sae_pendientes": 0, "pct_avance_proyectado": 0, "pct_ocupacion": 0, "matriculados": mat_old,
            "matriculados_proyeccion": mat, "por_confirmar": pc, "pendientes_firma": 0, "firmadas_clave_unica": 0, "firmadas_papel": 0,
            "matriculas_nuevas": 0, "no_renueva": 0, "egresados": 0, "pct_avance_firmas": 0, "ultimo_movimiento": None,
            "accion_sugerida": "", "firmadas": 0, "requiere_proceso": req}


def test_excel_total_slep_es_sae_mas_no_requiere():
    filas = [_f("1", True, 100, 40, 10, 55), {**_f("2", False, 20, 3, 17, 3), "tipos_pesos": {10: 3}}]
    buf, _ = ps.generar_excel_monitoreo({"anio": 2027, "colegios": filas}, {})
    ws = openpyxl.load_workbook(io.BytesIO(buf.read())).active
    filas_x = {str(r[1]): r for r in ws.iter_rows(values_only=True) if r[1]}
    total = next(v for k, v in filas_x.items() if k.startswith("Total SLEP"))
    sae = next(v for k, v in filas_x.items() if k.startswith("Colegios con proceso SAE"))
    no = next(v for k, v in filas_x.items() if k.startswith("Jardines VTF"))
    for col in (9, 13, 14):
        assert total[col] == sae[col] + no[col]
    assert (total[9], total[13], total[14]) == (120, 43, 27)
    assert filas_x["C1"][13] == 40

