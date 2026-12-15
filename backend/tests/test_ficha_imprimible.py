"""Ficha imprimible del estudiante y ficha en blanco: permisos, alcance, contenido sin datos de salud y auditoria."""
import datetime

import pytest
from fastapi import HTTPException
from reportlab.pdfgen import canvas

import roles
from services import ficha_imprimible_service as svc
from services import pdf_ficha_estudiante as pdf

TODOS = ["admin_slep", "Admision_SLEP", "UATP", "Visualizador_SLEP", "Planificacion_SLEP",
         "Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio"]


def usuario(rol="Colegio", id_est=17, alcance=None):
    return {"rol": rol, "id_usuario": 5, "sub": "directora@slepvalparaiso.cl", "nombre": "Ana Directora",
            "id_establecimiento": id_est, "alcance_cursos": alcance}


class Cur:
    """Responde segun un fragmento del SQL y guarda lo ejecutado."""
    def __init__(self, matriculas_colegio=((17, 2027, "6° Básico A", "Activa"),), con_matricula=True):
        self.sqls, self._res = [], []
        self.matriculas_colegio, self.con_matricula = list(matriculas_colegio), con_matricula

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        self.sqls.append(s)
        self._res = []
        if "information_schema" in s or "to_regclass" in s:
            self._res = [(True,)]
        elif "FROM estudiante e WHERE" in s:
            self._res = [(77, "12345678-5", "Juan Pablo", "Pérez", "Soto", datetime.date(2015, 3, 4), "M", "Calle 1 N° 2",
                          "Calle 1", "2", "Cerro Alegre", "Valparaíso", "Chile", 10, 11, "juan@mail.cl", None)]
        elif "FROM matricula WHERE id_estudiante" in s:
            self._res = self.matriculas_colegio
        elif "FROM matricula m JOIN establecimiento" in s:
            self._res = [(900, "6° Básico A", "Activa", datetime.date(2027, 1, 10), 15, "Firmada", "manual_papel", "catolica",
                          True, False, "SI", "Escuela Alemania", "1533", 17)] if self.con_matricula else []
        elif "FROM apoderado WHERE id_apoderado" in s:
            self._res = [("11111111-1", "María", "Soto", "Rojas", "+56911112222", "maria@mail.cl", "Calle 1 N° 2", "Madre")]
        elif "FROM establecimiento WHERE" in s:
            self._res = [("Escuela Alemania", "1533")]

    def fetchone(self):
        return self._res[0] if self._res else None

    def fetchall(self):
        return list(self._res)

    def close(self):
        pass


class Conn:
    def __init__(self, cur):
        self.cur = cur

    def cursor(self):
        return self.cur

    def close(self):
        pass


@pytest.fixture
def entorno(monkeypatch):
    cur = Cur()
    monkeypatch.setattr(svc, "get_db_connection", lambda: Conn(cur))
    monkeypatch.setattr(svc, "_tiene_columnas_correo", lambda c: True)
    monkeypatch.setattr(svc.ficha_ede_service, "leer", lambda c, i: {
        "nacionalidad": "Chilena",
        "padre": {"rut": "9999999-9", "nombres": "Pedro", "apellido_paterno": "Pérez", "apellido_materno": "Gil",
                  "telefono": "+56933334444", "correo": "p@mail.cl", "domicilio": "Calle 1"},
        "madre": None})
    registros = []
    monkeypatch.setattr(svc, "registrar_exportacion", lambda *a: registros.append(a))
    return cur, registros


@pytest.fixture
def textos(monkeypatch):
    dibujados = []
    for nombre in ("drawString", "drawCentredString"):
        original = getattr(canvas.Canvas, nombre)

        def envoltorio(self, x, y, texto, *a, _o=original, **k):
            dibujados.append(str(texto))
            return _o(self, x, y, texto, *a, **k)
        monkeypatch.setattr(canvas.Canvas, nombre, envoltorio)
    return dibujados


def test_matriz_de_roles():
    puede = {r for r in TODOS if roles.puede_imprimir_ficha(r)}
    assert puede == {"admin_slep", "Admision_SLEP", "Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio"}


@pytest.mark.parametrize("rol", ["UATP", "Visualizador_SLEP", "Planificacion_SLEP"])
def test_el_nivel_central_de_solo_lectura_recibe_403(entorno, rol):
    cur, registros = entorno
    with pytest.raises(HTTPException) as e:
        svc.generar_ficha_estudiante("12345678-5", 2027, usuario(rol, None))
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        svc.generar_ficha_en_blanco(2027, 17, usuario(rol, None))
    assert e.value.status_code == 403
    assert cur.sqls == [] and registros == []


def test_la_ficha_lleva_los_datos_pedidos_y_ninguno_de_salud(entorno, textos):
    cur, _ = entorno
    buffer, datos = svc.generar_ficha_estudiante("12345678-5", 2027, usuario())
    assert buffer.read(5) == b"%PDF-"
    todo = " ".join(textos).lower()
    for esperado in ("12345678-5", "juan pablo", "pérez soto", "04-03-2015", "chilena", "calle 1", "valparaíso", "juan@mail.cl",
                     "maría soto rojas", "11111111-1", "madre", "+56911112222", "pedro pérez gil", "escuela alemania", "rbd 1533",
                     "6° básico a", "activa", "15", "firmada", "firma manual (papel)", "ana directora"):
        assert esperado in todo, esperado
    for prohibido in ("alergia", "salud", "diagnóstico", "fonasa", "medicamento", "restricci", "encuesta", "nee"):
        assert prohibido not in todo
    # ni siquiera se consultan esas tablas
    sql = " ".join(cur.sqls).lower()
    for tabla in ("ficha_salud", "restriccion_persona", "encuesta_retiro"):
        assert tabla not in sql
    assert datos["id_matricula"] == 900


def test_datos_de_salud_que_lleguen_en_el_diccionario_no_se_dibujan(textos):
    base = {"anio": 2027, "colegio": "Escuela Alemania", "rbd": "1533", "emitido": "01/01/2027 10:00", "usuario": "x",
            "estudiante": {"nombres": "Ana"}, "salud": {"alergias": "MANÍ", "diagnostico_medico": "ASMA"},
            "restricciones": [{"run": "1-9", "descripcion": "ORDEN JUDICIAL"}], "alergias": "POLEN"}
    pdf.generar_ficha_estudiante_pdf(base)
    todo = " ".join(textos).upper()
    for prohibido in ("MANÍ", "ASMA", "ORDEN JUDICIAL", "POLEN"):
        assert prohibido not in todo


def test_el_pie_lleva_fecha_hora_y_usuario(entorno, textos):
    svc.generar_ficha_estudiante("12345678-5", 2027, usuario())
    pie = [t for t in textos if t.startswith("Impresa el")]
    assert pie and " por Ana Directora" in pie[0] and "/" in pie[0] and ":" in pie[0]


def test_cada_impresion_queda_en_auditoria_sin_el_contenido(entorno):
    _, registros = entorno
    svc.generar_ficha_estudiante("12345678-5", 2027, usuario())
    (u, tipo, formato, id_est, filtros, cantidad), = registros
    assert tipo == "ficha_estudiante" and formato == "pdf" and id_est == 17 and cantidad == 1
    assert filtros == {"id_estudiante": 77, "id_matricula": 900, "anio": 2027}
    assert u["id_usuario"] == 5 and u["sub"] == "directora@slepvalparaiso.cl"


def test_ficha_en_blanco_con_colegio_y_anio_y_auditoria(entorno, textos):
    _, registros = entorno
    buffer, _ = svc.generar_ficha_en_blanco(2027, None, usuario())
    assert buffer.read(5) == b"%PDF-"
    todo = " ".join(textos).lower()
    assert "escuela alemania" in todo and "1533" in todo
    for dato_personal in ("12345678-5", "juan pablo", "maría", "pedro"):
        assert dato_personal not in todo
    (_, tipo, formato, id_est, filtros, _c), = registros
    assert tipo == "ficha_en_blanco" and id_est == 17 and filtros == {"anio": 2027}


def test_colegio_ajeno_en_la_ficha_en_blanco_da_403(entorno):
    with pytest.raises(HTTPException) as e:
        svc.generar_ficha_en_blanco(2027, 99, usuario())
    assert e.value.status_code == 403


def test_alumno_de_otro_colegio_da_404_uniforme_y_no_audita(monkeypatch, entorno):
    cur, registros = entorno
    cur.matriculas_colegio = [(55, 2027, "6° Básico A", "Activa")]
    with pytest.raises(HTTPException) as e:
        svc.generar_ficha_estudiante("12345678-5", 2027, usuario())
    assert e.value.status_code == 404 and e.value.detail == svc.NO_ENCONTRADO
    assert registros == []


def test_docente_jefe_fuera_de_su_alcance_da_404(entorno):
    cur, registros = entorno
    with pytest.raises(HTTPException) as e:
        svc.generar_ficha_estudiante("12345678-5", 2027, usuario("Docente_Jefe", alcance=[]))
    assert e.value.status_code == 404 and registros == []


def test_ti_y_admision_slep_imprimen_de_cualquier_colegio(entorno):
    cur, registros = entorno
    cur.matriculas_colegio = [(55, 2027, "6° Básico A", "Activa")]
    for rol in ("admin_slep", "Admision_SLEP"):
        buffer, _ = svc.generar_ficha_estudiante("12345678-5", 2027, usuario(rol, None))
        assert buffer.read(5) == b"%PDF-"
    assert len(registros) == 2


def test_alumno_sin_matricula_del_anio_igual_imprime_con_aviso(entorno, textos):
    cur, _ = entorno
    cur.con_matricula = False
    _, datos = svc.generar_ficha_estudiante("12345678-5", 2026, usuario())
    assert datos["id_matricula"] is None and datos["colegio"] == "Escuela Alemania"
    assert datos["matricula"] is None and datos["autorizaciones"] is None


def test_los_endpoints_envian_no_store_y_pdf(entorno, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    import security
    main.app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario()
    try:
        c = TestClient(main.app)
        r = c.get("/estudiante/12345678-5/ficha-pdf?anio=2027")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and r.content[:5] == b"%PDF-"
        r = c.get("/matriculas/ficha-en-blanco?anio=2027")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and r.content[:5] == b"%PDF-"
        main.app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario("UATP", None)
        assert c.get("/estudiante/12345678-5/ficha-pdf").status_code == 403
        assert c.get("/matriculas/ficha-en-blanco").status_code == 403
    finally:
        main.app.dependency_overrides.clear()


# --- Dato legado: padre y madre apuntan a la misma persona ---
def test_padre_igual_madre_no_duplica_la_seccion_padre():
    m = {"rut": "11111111-1", "nombres": "Daniela", "apellido_paterno": "Zelada"}
    r = svc._padre_madre({"padre": m, "madre": m, "padre_igual_madre": True}, {"rut": "11111111-1", "parentesco": "Madre"}, None)
    assert r["padre"] is None and r["madre"]["nombre"].startswith("Daniela")


def test_padre_igual_madre_con_titular_padre_conserva_el_padre():
    p = {"rut": "22222222-2", "nombres": "Juan", "apellido_paterno": "Soto"}
    r = svc._padre_madre({"padre": p, "madre": p, "padre_igual_madre": True}, {"rut": "22222222-2", "parentesco": "Padre"}, None)
    assert r["madre"] is None and r["padre"]


def test_padre_y_madre_distintos_se_imprimen_ambos():
    r = svc._padre_madre({"padre": {"nombres": "Juan"}, "madre": {"nombres": "Ana"}}, None, None)
    assert r["padre"] and r["madre"]
