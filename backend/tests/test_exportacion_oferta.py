"""La exportacion del monitoreo de oferta no lleva datos personales y queda registrada en la auditoria."""
import io
import openpyxl
import pytest
from fastapi.testclient import TestClient
import security
from services import oferta_service

DATOS = {
    "anio": 2027,
    "filas": [{
        "id_establecimiento": 17, "rbd": "1520", "nombre": "Liceo Maritimo", "curso_etiqueta": "1 medio A",
        "reconocimiento_oficial": True, "rex_reconocimiento_numero": "REX 9", "rex_reconocimiento_fecha": "2020-01-02",
        "capacidad_autorizada": 40, "cupos_ofrecidos": 35, "matriculados": 30, "en_proceso": 2, "vacantes": 5,
        "semaforo": "ok",
    }],
}
COLUMNAS = ["RBD", "Colegio", "Curso", "Reconocimiento oficial", "Resolucion", "Capacidad autorizada", "Cupos ofrecidos",
            "Matriculados", "En proceso", "Vacantes", "Semaforo"]


def test_columnas_y_valores_sin_datos_personales():
    buffer, cantidad = oferta_service.generar_excel_monitoreo(DATOS, {"usuario": "x@slepvalparaiso.cl", "emitido": "01-01-2027"})
    assert cantidad == 1
    ws = openpyxl.load_workbook(io.BytesIO(buffer.read())).active
    encabezado = [c.value for c in ws[4]]
    assert encabezado == COLUMNAS
    fila = [c.value for c in ws[5]]
    assert fila[:5] == ["1520", "Liceo Maritimo", "1 medio A", "Si", "REX 9 (2020-01-02)"]
    assert fila[5:] == [40, 35, 30, 2, 5, "Con cupos"]
    for nombre in ("Nombre", "RUN", "RUT", "Apoderado", "Estudiante", "Domicilio", "Salud"):
        assert not any(nombre.lower() in str(c).lower() for c in encabezado)


def test_reconocimiento_sin_registrar_se_informa():
    datos = {"anio": 2027, "filas": [{**DATOS["filas"][0], "reconocimiento_oficial": None, "rex_reconocimiento_numero": None,
                                      "semaforo": "sin_datos"}]}
    buffer, _ = oferta_service.generar_excel_monitoreo(datos, {})
    ws = openpyxl.load_workbook(io.BytesIO(buffer.read())).active
    assert [c.value for c in ws[5]][3] == "Sin registrar"


def test_la_exportacion_registra_auditoria(monkeypatch):
    from main import app
    import routers.oferta as router
    registros = []
    monkeypatch.setattr(oferta_service, "monitoreo", lambda *a, **k: DATOS)
    monkeypatch.setattr(router, "registrar_exportacion", lambda *a: registros.append(a))
    usuario = {"sub": "p@slepvalparaiso.cl", "rol": "Planificacion_SLEP", "id_usuario": 4, "id_establecimiento": None, "alcance_cursos": None}
    app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
    try:
        r = TestClient(app).get("/oferta/monitoreo/exportar?anio=2027&semaforo=ok")
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    assert len(registros) == 1
    u, tipo, formato, id_est, filtros, cantidad = registros[0]
    assert tipo == "monitoreo_oferta" and formato == "xlsx" and cantidad == 1 and filtros["semaforo"] == "ok"
    assert u["sub"] == "p@slepvalparaiso.cl"
