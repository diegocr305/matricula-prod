"""Reportes del proceso de matricula: KPI del Panel de Control (matriculados vs pre-matriculas, pendientes nuevas, egresados del
año anterior) y monitoreo por establecimiento (fila para colegios sin proceso_anual, accion sugerida, semaforo). Sin BD."""
from datetime import date

import pytest

import reglas_panel_proceso as rpp
from services import dashboard_service as ds
from services import proyeccion_service as ps


# ------------------------------------------------------------------ clasificacion (espejo de las condiciones SQL)
def test_matriculado_excluye_prematriculas_pendientes_no_renueva_y_anuladas():
    assert rpp.es_matriculado("Activa", None, "pendiente") is True
    assert rpp.es_matriculado("Activa", "Firmada", "firmada") is True
    assert rpp.es_matriculado("Pendiente Retiro", None, None) is True
    assert rpp.es_matriculado("Activa", "Por renovar", "pendiente") is False
    assert rpp.es_matriculado("Activa", "Pendiente firma", "pendiente") is False
    assert rpp.es_matriculado("Activa", "No renueva", "pendiente") is False
    assert rpp.es_matriculado("Anulada", "Firmada", "firmada") is False
    assert rpp.es_matriculado("Pendiente Firma", None, "pendiente") is False
    assert rpp.es_matriculado("Pendiente Firma", None, "Firmada") is True  # firma recibida, espera pasar a Activa


def test_sql_matriculado_excluye_por_renovar():
    assert "'por renovar'" in rpp.SQL_MATRICULADO and "'pendiente firma'" in rpp.SQL_MATRICULADO and "'no renueva'" in rpp.SQL_MATRICULADO
    assert "Anulada" not in rpp.SQL_MATRICULADO


@pytest.mark.parametrize("fila,esperado", [
    (("Activa", "Por renovar", "pendiente", None, None), "por_confirmar"),
    (("Activa", "Pendiente firma", "pendiente", None, None), "pendiente_renovacion"),
    (("Pendiente Firma", None, "pendiente", "Digital", None), "pendiente_nueva"),  # matricula nueva (caso RBD 1510)
    (("Activa", "Firmada", "firmada", "clave_unica_simple", None), "firmada_clave_unica"),
    (("Activa", "Firmada", "firmada", "manual_papel", None), "firmada_papel"),
    (("Activa", "No renueva", "pendiente", None, None), "no_renueva"),
    (("Anulada", "Firmada", "firmada", "manual_papel", None), None),
    (("Retirado", "Por renovar", "pendiente", None, None), None),
    (("Activa", None, "pendiente", "Manual", None), None),
])
def test_clasificacion_del_proceso(fila, esperado):
    assert rpp.clasificar(*fila) == esperado


def test_pendientes_incluyen_las_matriculas_nuevas_en_pendiente_firma():
    assert "m.estado = 'Pendiente Firma'" in rpp.SQL_PENDIENTE and "'pendiente firma'" in rpp.SQL_PENDIENTE
    assert "NOT IN ('pendiente firma', 'por renovar')" in rpp.SQL_PENDIENTE_NUEVA


# ------------------------------------------------------------------ bloque de firmas
def test_avance_es_firmadas_sobre_por_confirmar_pendientes_y_firmadas():
    r = rpp.armar_renovacion({"por_confirmar": 60, "pendiente_renovacion": 10, "pendiente_nuevas": 10,
                              "firmada_clave_unica": 15, "firmada_papel": 5})
    assert r["total_a_renovar"] == 100 and r["firmada"] == 20 and r["avance_pct"] == 20.0
    assert r["pendiente_firma"] == 20 and r["por_renovar"] == 60 and r["activa"] is True


def test_una_matricula_nueva_pendiente_ya_no_deja_el_avance_en_cien_por_ciento():
    r = rpp.armar_renovacion({"pendiente_nuevas": 2, "firmada_clave_unica": 14, "firmada_papel": 16})
    assert r["pendiente_firma"] == 2 and r["avance_pct"] == 93.8


def test_año_sin_proceso_queda_inactivo():
    r = rpp.armar_renovacion({"matriculados": 15000})
    assert r["activa"] is False and r["avance_pct"] == 0.0 and r["egresa_no_renueva"] == 0


def test_egresa_no_renueva_suma_las_marcas():
    r = rpp.armar_renovacion({"egresado": 2218, "no_renueva": 14})
    assert r["egresa_no_renueva"] == 2232 and r["activa"] is True
    assert rpp.armar_renovacion({"egresado": 5, "no_renueva": 3, "egresa_no_renueva": 7})["egresa_no_renueva"] == 7


# ------------------------------------------------------------------ SQL del panel con cursor simulado
class _Cur:
    def __init__(self, filas):
        self.filas, self.consultas = filas, []
    def execute(self, sql, params=()):
        self.consultas.append((" ".join(sql.split()), tuple(params)))
    def fetchone(self):
        return self.filas
    def fetchall(self):
        return self.filas


def test_conteos_proceso_cuentan_alumnos_distintos_y_filtran_el_año():
    cur = _Cur((379, 11415, 25, 43, 243, 127))
    r = ds._conteos_proceso(cur, " AND m.id_establecimiento = %s", [9], 2027)
    sql, params = cur.consultas[0]
    assert r["matriculados"] == 379 and r["pendiente_nuevas"] == 43 and r["firmada_papel"] == 127
    assert "COUNT(DISTINCT (m.id_estudiante, m.id_establecimiento))" in sql and "m.anio_escolar = %s" in sql and params == (9, 2027)


def test_marcas_salida_incluyen_los_egresados_del_año_anterior():
    cur = _Cur([(1, "egresado"), (2, "egresado"), (2, "egresado"), (3, "no renueva")])
    r = ds._marcas_salida(cur, 2027, "", [])
    sql, params = cur.consultas[0]
    assert r == {"egresado": 2, "no_renueva": 1, "egresa_no_renueva": 3}
    assert params == (2027, 2026, 2027) and "UNION ALL" in sql and "'egresado'" in sql


def test_marcas_salida_sin_año_cuenta_todas_las_marcas():
    cur = _Cur([(1, "egresado")])
    assert ds._marcas_salida(cur, None, "", [])["egresa_no_renueva"] == 1
    assert "UNION ALL" not in cur.consultas[0][0]


# ------------------------------------------------------------------ accion sugerida y semaforo
def test_accion_sugerida():
    a = lambda **k: rpp.accion_sugerida(2027, **{"estado": "activo", "requiere": True, "estructura_confirmada": True,
                                                "cursos_sin_capacidad": 0, "alumnos": 100, "firmadas": 5, **k})
    assert a(estado="no_iniciado", firmadas=0) == "Configurar cursos y capacidad"
    assert a(estado="no_iniciado", requiere=False, firmadas=0) == "No requiere"
    assert a(estado="no_iniciado", alumnos=0, firmadas=0) == "No requiere"
    assert a(estado="en_configuracion", estructura_confirmada=True) == "Activar proceso 2027"
    assert a(estado="en_configuracion", estructura_confirmada=False) == "Confirmar cursos y capacidad"
    assert a(estado="en_configuracion", estructura_confirmada=False, cursos_sin_capacidad=3) == "3 curso(s) sin capacidad"
    assert a(firmadas=0) == "Activo sin firmas"
    assert a(cursos_sin_capacidad=2) == "2 curso(s) sin capacidad"
    assert a(pendientes=4) == "Seguir firmas pendientes"
    assert a() == "Sin pendientes"


def test_semaforo():
    hoy = date(2027, 3, 10)
    s = lambda **k: rpp.semaforo(**{"estado": "activo", "requiere": True, "alumnos": 100, "avance": 50.0,
                                    "ultimo_movimiento": date(2027, 3, 9), "hoy": hoy, "total_proceso": 100, **k})
    assert s(estado="no_iniciado") == "rojo"
    assert s(estado="no_iniciado", alumnos=0) == "verde"
    assert s(estado="no_iniciado", requiere=False) == "verde"
    assert s(ultimo_movimiento=date(2027, 3, 6)) == "rojo"      # 4 dias sin movimiento
    assert s(ultimo_movimiento=date(2027, 3, 7)) == "verde"     # 3 dias: aun al dia
    assert s(ultimo_movimiento=None) == "rojo"
    assert s(avance=29.9) == "amarillo"
    assert s(avance=30.0) == "verde"
    assert s(estado="en_configuracion", avance=0.0) == "amarillo"
    assert s(estado="cerrado", avance=0.0) == "verde"


# ------------------------------------------------------------------ monitoreo: fila de colegio sin proceso_anual
def _calc_sin_proceso():
    return {"fila": None, "estructura": [], "lista_sae": False, "no_aplica": False, "sae_aplicable": True,
            "checklist": [], "disponible": True}


def _proyeccion_vacia():
    return {"estado": "no_iniciado", "grados": [], "alertas_por_nivel": {"critica": 0, "advertencia": 0, "info": 0},
            "totales": {"demanda": 0, "oferta": 0, "diferencia": 0,
                        "avance": {"pct_matriculados": 0.0, "pct_confirmados": 0.0, "pct_firmados": 0.0}}}


@pytest.fixture
def simulado(monkeypatch):
    monkeypatch.setattr(ps.pas, "calcular_estado", lambda cur, i, a: _calc_sin_proceso())
    monkeypatch.setattr(ps, "proyeccion_cur", lambda cur, i, a, calc=None: _proyeccion_vacia())
    monkeypatch.setattr(ps.pas, "_tipos_impartidos", lambda cur, i, a: {110})
    monkeypatch.setattr(ps, "_conteos_panel_por_grado", lambda cur, i, a: {})


def test_fila_de_colegio_sin_proceso_anual_con_alumnos_es_no_iniciado_y_rojo(simulado):
    f = ps.fila_monitoreo(None, 5, "1234", "Escuela", 2027, {"alumnos": 300, "por_confirmar": 280}, hoy=date(2027, 3, 10))
    assert f["estado"] == "no_iniciado" and f["estructura_confirmada"] is False and f["fecha_activacion"] is None
    assert f["accion_sugerida"] == "Configurar cursos y capacidad" and f["semaforo"] == "rojo"
    assert f["por_confirmar"] == 280 and f["firmadas"] == 0 and f["pct_avance_firmas"] == 0.0


def test_fila_de_colegio_sin_resumen_ni_alumnos_no_requiere_accion(simulado):
    f = ps.fila_monitoreo(None, 6, "9999", "Sin matriculas", 2027, None)
    assert f["alumnos"] == 0 and f["accion_sugerida"] == "No requiere" and f["semaforo"] == "verde"


def test_fila_activa_sin_firmas(simulado, monkeypatch):
    calc = _calc_sin_proceso()
    calc["fila"] = {"estado": "activo", "estructura_confirmada_en": "2026-12-09", "activado_en": None}
    calc["estructura"] = [{"cod_tipo_ensenanza": 110, "cod_grado": 1, "capacidad_autorizada": 30}, {"cod_tipo_ensenanza": 110, "cod_grado": 2, "capacidad_autorizada": None}]
    monkeypatch.setattr(ps.pas, "calcular_estado", lambda cur, i, a: calc)
    monkeypatch.setattr(ps, "proyeccion_cur", lambda cur, i, a, calc=None: {**_proyeccion_vacia(), "estado": "activo"})
    f = ps.fila_monitoreo(None, 7, "1", "Colegio", 2027, {"alumnos": 100, "por_confirmar": 90}, hoy=date(2027, 3, 10))
    assert f["cursos_estructura"] == 2 and f["cursos_sin_capacidad"] == 1 and f["accion_sugerida"] == "1 curso(s) sin capacidad"


def test_monitoreo_devuelve_una_fila_por_establecimiento_incluido_el_sin_proceso(simulado, monkeypatch):
    class _C:
        def __init__(self): self._f = []
        def execute(self, sql, params=()): self._f = [(1, "1111", "Con datos"), (2, "2222", "Sin proceso")]
        def fetchall(self): return self._f
        def close(self): pass
    class _Conn:
        def cursor(self): return _C()
        def close(self): pass
    monkeypatch.setattr(ps, "get_db_connection", lambda: _Conn())
    monkeypatch.setattr(ps, "_resumen_proceso_por_colegio", lambda cur, anio, id_est=None: {
        1: {"alumnos": 50, "por_confirmar": 40, "firmada_clave_unica": 10}})
    d = ps.monitoreo_slep(2027, usar_cache=False)
    assert [f["rbd"] for f in d["colegios"]] == ["1111", "2222"]
    sin = d["colegios"][1]
    assert sin["estado"] == "no_iniciado" and sin["firmadas"] == 0
    assert d["totales"]["colegios"] == 2 and d["totales"]["firmadas_clave_unica"] == 10 and d["por_estado"]["no_iniciado"] == 2


def test_excel_tiene_las_columnas_de_la_tabla_y_no_lleva_datos_personales(simulado):
    f = ps.fila_monitoreo(None, 5, "1234", "Escuela", 2027, {"alumnos": 300, "por_confirmar": 280})
    datos = {"anio": 2027, "colegios": [f]}
    buffer, n = ps.generar_excel_monitoreo(datos, {"usuario": "ti@slepvalparaiso.cl", "emitido": "01-01-2027"})
    import openpyxl
    ws = openpyxl.load_workbook(buffer).active
    filas = list(ws.iter_rows(values_only=True))
    enc = next(r for r in filas if r and r[0] == "RBD")
    assert list(enc) == ps.COLUMNAS_EXCEL and n == 1
    texto = " ".join(str(c) for r in filas for c in r if c is not None).lower()
    assert "run" not in enc[0].lower() and "apoderado" not in texto
    assert len(ps._valores_fila(f)) == len(ps.COLUMNAS_EXCEL)


def test_por_confirmar_misma_regla_en_cuadro_y_tarjeta():
    """Cuadro Proyeccion y tarjeta del Panel usan SQL_POR_CONFIRMAR y cuentan alumnos distintos por colegio (steering 30)."""
    import inspect
    import reglas_panel_proceso as rpp
    from services import proyeccion_service as ps
    sql = rpp.SQL_POR_CONFIRMAR
    assert "m.fecha_retiro IS NULL" in sql and "'Retirado'" not in sql  # retirados nunca son pre-matricula
    assert "'Pendiente Retiro'" in sql  # sigue vigente: cuenta igual en ambos lugares
    assert "SQL_POR_CONFIRMAR" in inspect.getsource(ps._conteos_panel_por_grado)
    assert "COUNT(DISTINCT m.id_estudiante)" in inspect.getsource(ps._conteos_panel_por_grado)
    assert rpp.clasificar("Retirado", "Por renovar", None, None, None) is None
    assert rpp.clasificar("Activa", "Por renovar", None, None, "2027-03-01") is None
    assert rpp.clasificar("Pendiente Retiro", "Por renovar", None, None, None) == "por_confirmar"
    assert rpp.clasificar("Anulada", "Por renovar", None, None, None) is None
