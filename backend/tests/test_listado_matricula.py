"""Filtros Matriculados / Faltan por renovar / Pendientes de firma y Excel de pendientes (steering 30): reglas y permisos, sin BD."""
import io
from datetime import date
import openpyxl
import pytest
from fastapi.testclient import TestClient
import reglas_listado_matricula as rlm
import reglas_panel_proceso as rpp
import roles
import security
from main import app
from services import matricula_service
from services import pendientes_matricula_service as svc
from routers import matriculas as router_mat


# ------------------------------------------------------------------ definiciones
def test_sql_reutiliza_las_reglas_del_panel():
    assert rpp.SQL_POR_CONFIRMAR in rlm.SQL_FALTAN_POR_RENOVAR
    assert rpp.SQL_PENDIENTE in rlm.SQL_PENDIENTES_FIRMA
    assert rpp.SQL_MATRICULADO in rlm.SQL_MATRICULADOS
    for sql in rlm.SQL_POR_CLAVE.values():
        assert "fecha_retiro IS NULL" in sql and "'Anulada', 'Retirado'" in sql and "'no renueva', 'egresado'" in sql


CASOS = [
    # estado, estado_renovacion, estado_firma, fecha_retiro, esperado
    ("Activa", "Firmada", "Firmada", None, "matriculados"),
    ("Activa", None, None, None, "matriculados"),
    ("Activa", "", "sin_firma", None, "matriculados"),
    ("Pendiente Retiro", "Firmada", None, None, "matriculados"),
    ("Pendiente Firma", "", "Firmada", None, "matriculados"),  # firma recibida, espera pasar a Activa (igual que el Panel)
    ("Activa", "Por renovar", None, None, "faltan_por_renovar"),
    ("Activa", " POR RENOVAR ", None, None, "faltan_por_renovar"),
    ("Activa", "Pendiente firma", None, None, "pendientes_firma"),
    ("Pendiente Firma", "", "Pendiente", None, "pendientes_firma"),
    ("Pendiente Firma", "Por renovar", "Pendiente", None, "pendientes_firma"),
    ("Activa", "No renueva", None, None, None),
    ("Activa", "Egresado", None, None, None),
    ("Anulada", "Por renovar", None, None, None),
    ("Retirado", "Firmada", None, None, None),
    ("Activa", "Firmada", None, date(2027, 3, 1), None),
    ("Activa", "Por renovar", None, date(2027, 3, 1), None),
]


@pytest.mark.parametrize("estado,ren,firma,retiro,esperado", CASOS)
def test_clasificar(estado, ren, firma, retiro, esperado):
    assert rlm.clasificar(estado, ren, firma, retiro) == esperado


@pytest.mark.parametrize("estado,ren,firma,retiro,esperado", CASOS)
def test_coincide_con_clasificacion_del_panel(estado, ren, firma, retiro, esperado):
    """Faltan = por_confirmar y Pendientes = pendiente_* del Panel; Matriculados = es_matriculado del Panel (si vigente)."""
    cat = rpp.clasificar(estado, ren, firma, None, retiro)
    if esperado == "faltan_por_renovar":
        assert cat == "por_confirmar"
    elif esperado == "pendientes_firma":
        assert cat in ("pendiente_renovacion", "pendiente_nueva")
    elif esperado == "matriculados":
        assert rpp.es_matriculado(estado, ren, firma)
    else:
        assert cat not in ("por_confirmar", "pendiente_renovacion", "pendiente_nueva") or ren.strip().lower() == "egresado"


def test_filtro_de_la_grilla_usa_las_nuevas_condiciones(monkeypatch):
    sqls = []

    class Cur:
        def execute(self, sql, params=None):
            sqls.append(sql)

        def fetchone(self):
            return (0,)

        def fetchall(self):
            return []

        def close(self):
            pass

    class Con:
        def cursor(self):
            return Cur()

        def close(self):
            pass

    monkeypatch.setattr(matricula_service, "get_db_connection", lambda: Con())
    monkeypatch.setattr(matricula_service, "existe_tabla", lambda *a, **k: False)
    monkeypatch.setattr(matricula_service, "_columna_correo_lista", lambda cur: False)
    from services import firma_manual_service
    monkeypatch.setattr(firma_manual_service, "migracion_aplicada", lambda cur: False)
    for clave, sql in rlm.SQL_POR_CLAVE.items():
        sqls.clear()
        matricula_service.obtener_todas_matriculas_db(establecimiento_id=17, anio=2027, estado=clave)
        assert any(sql in s for s in sqls), clave
    assert rlm.normalizar_clave("Faltan por renovar") == "faltan_por_renovar"
    assert rlm.normalizar_clave("por_confirmar") is None  # el filtro anterior se conserva


# ------------------------------------------------------------------ Excel
def test_excel_hojas_y_columnas():
    fila = ["1° Medio A", "11111111-1", "Ana Pérez", "Rosa Soto", "999", "r@x.cl", "Luis", "888", "Activa", "Por renovar", "", ""]
    wb = openpyxl.load_workbook(svc.generar_excel({"faltan_por_renovar": [fila], "pendientes_firma": [], "matriculados": []}))
    assert wb.sheetnames == ["Faltan por renovar", "Pendientes de firma", "Matriculados"]
    ws = wb["Faltan por renovar"]
    assert [c.value for c in ws[1]] == svc.CABECERAS
    assert svc.CABECERAS[:3] == ["Curso", "RUN alumno", "Alumno"] and len(svc.CABECERAS) == 12
    assert [c.value for c in ws[2]][4] == "999"
    assert wb["Matriculados"].max_row == 1
    cab = " ".join(svc.CABECERAS).lower()
    assert "salud" not in cab and "retiro" not in cab and "motivo" not in cab


# ------------------------------------------------------------------ permisos
PERMITIDOS = ["Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio", "admin_slep", "Admision_SLEP"]
CENTRALES = ["UATP", "Visualizador_SLEP", "Planificacion_SLEP"]


def test_helper_de_roles():
    for r in PERMITIDOS:
        assert roles.puede_descargar_pendientes(r), r
    for r in CENTRALES:
        assert not roles.puede_descargar_pendientes(r), r
    assert not roles.puede_descargar_pendientes(None)


@pytest.fixture
def cliente(monkeypatch):
    llamadas = {}
    monkeypatch.setattr(svc, "obtener_filas", lambda est, anio, curso, alcance: llamadas.update(est=est, anio=anio, curso=curso, alcance=alcance) or
                        {k: [] for k in rlm.CLAVES})
    monkeypatch.setattr(svc, "conteos", lambda est, anio, curso, alcance: {k: 1 for k in rlm.CLAVES})
    registros = []
    monkeypatch.setattr(router_mat, "registrar_exportacion", lambda *a, **k: registros.append(a))
    c = TestClient(app)
    c.llamadas, c.registros = llamadas, registros

    def como(rol, id_est=17, alcance=None):
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: {
            "sub": "u@slepvalparaiso.cl", "rol": rol, "id_usuario": 5, "id_establecimiento": id_est, "alcance_cursos": alcance}
    c.como = como
    yield c
    app.dependency_overrides.clear()


@pytest.mark.parametrize("rol", CENTRALES)
def test_central_de_solo_lectura_recibe_403(cliente, rol):
    cliente.como(rol, id_est=None)
    r = cliente.get("/matriculas/pendientes-excel", params={"establecimiento_id": 17, "anio": 2027})
    assert r.status_code == 403
    assert cliente.registros == []


@pytest.mark.parametrize("rol", ["Colegio", "Matriculador", "Visualizador_Colegio", "Docente_Jefe"])
def test_colegio_descarga_solo_el_suyo(cliente, rol):
    cliente.como(rol, id_est=17, alcance=["1 medio a"] if rol in ("Matriculador", "Docente_Jefe") else None)
    r = cliente.get("/matriculas/pendientes-excel", params={"anio": 2027})
    assert r.status_code == 200
    assert cliente.llamadas["est"] == 17
    assert cliente.llamadas["alcance"] == (["1 medio a"] if rol in ("Matriculador", "Docente_Jefe") else None)
    assert cliente.registros and cliente.registros[0][1] == "pendientes_matricula"
    ajeno = cliente.get("/matriculas/pendientes-excel", params={"establecimiento_id": 99, "anio": 2027})
    assert ajeno.status_code == 403


@pytest.mark.parametrize("rol", ["admin_slep", "Admision_SLEP"])
def test_ti_y_admision_slep_con_colegio(cliente, rol):
    cliente.como(rol, id_est=None)
    assert cliente.get("/matriculas/pendientes-excel", params={"establecimiento_id": 17, "anio": 2027}).status_code == 200
    assert cliente.llamadas["est"] == 17
    sin_colegio = cliente.get("/matriculas/pendientes-excel", params={"anio": 2027})
    assert sin_colegio.status_code == 422


def test_conteos_para_perfil_de_colegio(cliente):
    cliente.como("Visualizador_Colegio")
    r = cliente.get("/matriculas/conteo-estados", params={"anio": 2027})
    assert r.status_code == 200 and set(r.json()) == set(rlm.CLAVES)
