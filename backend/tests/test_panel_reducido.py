"""Panel de Control reducido (Matriculador / Docente_Jefe): permisos, 403 en el resto del panel y filtrado por alcance.
Sin BD: la conexión se simula y los endpoints se prueban con TestClient + dependency_overrides."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import alcance_cursos
import roles
import security
from services import dashboard_service

ALCANCE = frozenset({(2027, "1 medio a"), (2027, "2 medio b")})
REDUCIDOS = ["Matriculador", "Docente_Jefe"]
ENDPOINTS_COMPLETOS = [
    "/dashboard/estadisticas", "/dashboard/calidad-dato",
    "/dashboard/puntos-geo", "/dashboard/muestra-geo",
]


# ------------------------------------------------------------------ catálogo de roles
@pytest.mark.parametrize("rol", REDUCIDOS)
def test_reducidos_ven_panel_reducido_y_no_el_completo(rol):
    assert roles.puede_ver_pestana(rol, roles.TAB_PANEL_REDUCIDO)
    assert not roles.puede_ver_pestana(rol, roles.TAB_PANEL)
    assert not roles.puede_ver_pestana(rol, roles.TAB_ASISTENCIA)


@pytest.mark.parametrize("rol", ["admin_slep", "UATP", "Visualizador_SLEP", "Colegio", "Visualizador_Colegio"])
def test_el_resto_conserva_el_panel_completo_sin_reducido(rol):
    assert roles.puede_ver_pestana(rol, roles.TAB_PANEL)
    assert not roles.puede_ver_pestana(rol, roles.TAB_PANEL_REDUCIDO)


# ------------------------------------------------------------------ guard
@pytest.mark.parametrize("rol", REDUCIDOS + ["Colegio", "Visualizador_Colegio", "UATP", "admin_slep", "Visualizador_SLEP"])
def test_guard_reducido_permite_roles_con_panel(rol):
    u = {"rol": rol, "alcance_cursos": ALCANCE if rol in REDUCIDOS else None}
    assert security.requiere_panel_reducido(usuario_actual=u) is u


@pytest.mark.parametrize("rol", [None, "rol_inexistente"])
def test_guard_reducido_rechaza_roles_sin_panel(rol):
    with pytest.raises(HTTPException) as e:
        security.requiere_panel_reducido(usuario_actual={"rol": rol})
    assert e.value.status_code == 403


@pytest.mark.parametrize("rol", REDUCIDOS)
@pytest.mark.parametrize("alcance", [None, ALCANCE, frozenset()])
def test_panel_completo_sigue_dando_403_a_reducidos(rol, alcance):
    with pytest.raises(HTTPException) as e:
        security.requiere_pestana(roles.TAB_PANEL)(usuario_actual={"rol": rol, "alcance_cursos": alcance})
    assert e.value.status_code == 403


# ------------------------------------------------------------------ endpoints HTTP
@pytest.fixture
def cliente(monkeypatch):
    from main import app
    llamadas = []

    def falso(establecimiento_id, alcance, anio=None):
        llamadas.append((establecimiento_id, alcance, anio))
        return {"anio": anio, "anios_disponibles": [], "renovacion": {}, "calidad_por_curso": []}

    monkeypatch.setattr(dashboard_service, "obtener_panel_reducido_db", falso)
    for nombre in ("obtener_estadisticas_dashboard_db", "obtener_calidad_dato_por_establecimiento_db",
                   "obtener_puntos_geo_db", "obtener_muestra_geo_db"):
        monkeypatch.setattr(dashboard_service, nombre, lambda *a, **k: {"filtrado": "no debería llamarse"})
    c = TestClient(app)
    c.llamadas = llamadas

    def como(usuario):
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
        return c

    c.como = como
    yield c
    app.dependency_overrides.clear()


def _usuario(rol, alcance, id_est=17):
    return {"sub": "a@slepvalparaiso.cl", "rol": rol, "id_establecimiento": id_est, "alcance_cursos": alcance}


@pytest.mark.parametrize("rol", REDUCIDOS)
@pytest.mark.parametrize("ruta", ENDPOINTS_COMPLETOS)
def test_reducidos_reciben_403_en_el_panel_completo(cliente, rol, ruta):
    for alcance in (None, ALCANCE, frozenset()):
        r = cliente.como(_usuario(rol, alcance)).get(ruta)
        assert r.status_code == 403, (ruta, alcance)


@pytest.mark.parametrize("rol", REDUCIDOS)
def test_reducidos_acceden_al_panel_reducido_con_su_alcance(cliente, rol):
    r = cliente.como(_usuario(rol, ALCANCE)).get("/dashboard/panel-reducido?anio=2027")
    assert r.status_code == 200
    assert cliente.llamadas == [(17, ALCANCE, 2027)]


def test_matriculador_sin_cursos_ve_todo_su_colegio(cliente):
    cliente.como(_usuario("Matriculador", None)).get("/dashboard/panel-reducido")
    assert cliente.llamadas == [(17, None, None)]


def test_docente_jefe_sin_cursos_pasa_alcance_vacio(cliente):
    cliente.como(_usuario("Docente_Jefe", frozenset())).get("/dashboard/panel-reducido")
    assert cliente.llamadas == [(17, frozenset(), None)]


def test_no_puede_consultar_otro_colegio(cliente):
    r = cliente.como(_usuario("Matriculador", ALCANCE)).get("/dashboard/panel-reducido?establecimiento_id=99")
    assert r.status_code == 403 and cliente.llamadas == []


def test_rol_sin_panel_no_accede(cliente):
    u = _usuario("rol_inexistente", None)
    assert cliente.como(u).get("/dashboard/panel-reducido").status_code == 403


@pytest.mark.parametrize("rol", ["Colegio", "Visualizador_Colegio"])
def test_colegio_y_visualizador_siguen_con_panel_completo(cliente, rol):
    c = cliente.como(_usuario(rol, None))
    for ruta in ENDPOINTS_COMPLETOS:
        assert c.get(ruta).status_code == 200, ruta


def test_slep_debe_indicar_establecimiento(cliente):
    u = {"sub": "t@slepvalparaiso.cl", "rol": "admin_slep", "id_establecimiento": None, "alcance_cursos": None}
    assert cliente.como(u).get("/dashboard/panel-reducido").status_code == 400
    assert cliente.como(u).get("/dashboard/panel-reducido?establecimiento_id=5").status_code == 200
    assert cliente.llamadas == [(5, None, None)]


# ------------------------------------------------------------------ servicio (BD simulada)
class _Cur:
    def __init__(self, respuestas):
        self.respuestas, self.consultas, self._ultima = respuestas, [], []

    def execute(self, sql, params=()):
        self.consultas.append((" ".join(sql.split()), params))
        s = self.consultas[-1][0]
        if "SELECT DISTINCT anio_escolar, curso" in s:
            self._ultima = self.respuestas["existentes"]
        elif "BOOL_OR" in s:
            self._ultima = self.respuestas["anios"]
        elif "FILTER (WHERE" in s and "COUNT(DISTINCT (m.id_estudiante, m.id_establecimiento))" in s and "con_apoderado" not in s:
            self._ultima = [self.respuestas["renov"]]
        elif "UNION ALL" in s:
            self._ultima = self.respuestas["marcas"]
        elif "GROUP BY m.curso" in s:
            self._ultima = self.respuestas["calidad"]
        else:
            self._ultima = []

    def fetchone(self):
        return self._ultima[0] if self._ultima else None
    def fetchall(self):
        return self._ultima

    def close(self):
        pass


class _Conn:
    def __init__(self, cur):
        self._cur = cur

    def cursor(self):
        return self._cur

    def close(self):
        pass


def _servicio(monkeypatch, alcance, anio=None):
    cur = _Cur({
        "existentes": [(2027, "1° Medio A"), (2027, "1° Medio B"), (2027, "2° Medio B")],
        "anios": [(2026, False), (2027, True)],
        # matriculados, por confirmar, pendientes de renovacion, pendientes nuevas, firmadas Clave Unica, firmadas papel
        "renov": (10, 0, 1, 0, 3, 0),
        "marcas": [],
        "calidad": [("1° Medio A", 30, 24, 27)],
    })
    monkeypatch.setattr(dashboard_service, "get_db_connection", lambda: _Conn(cur))
    return dashboard_service.obtener_panel_reducido_db(17, alcance, anio), cur


def test_servicio_filtra_por_los_cursos_del_alcance(monkeypatch):
    res, cur = _servicio(monkeypatch, ALCANCE)
    consultas = [c for c in cur.consultas if "GROUP BY m.curso" in c[0] or ("FILTER (WHERE" in c[0] and "con_apoderado" not in c[0])]
    assert len(consultas) == 2  # renovación y semáforo, ambos con el filtro de curso
    for sql, params in consultas:
        assert "m.curso = ANY(%s)" in sql and "m.id_establecimiento = %s" in sql
        assert params[0] == 17 and params[1] == 2027
        assert sorted(params[2]) == ["1° Medio A", "2° Medio B"]  # 1° Medio B queda fuera
    assert res["anio"] == 2027 and res["anios_disponibles"] == [2026, 2027]
    assert res["renovacion"]["firmada"] == 3 and res["renovacion"]["avance_pct"] == 75.0
    assert res["calidad_por_curso"] == [{
        "curso": "1° Medio A", "total": 30, "con_direccion": 24, "con_apoderado": 27,
        "pct_direccion": 80.0, "pct_apoderado": 90.0,
    }]


def test_servicio_matriculador_sin_cursos_no_filtra_por_curso(monkeypatch):
    _, cur = _servicio(monkeypatch, None)
    assert not any("m.curso = ANY" in sql for sql, _ in cur.consultas)
    assert all(params[0] == 17 for _, params in cur.consultas if params)


def test_servicio_alcance_vacio_no_ve_nada(monkeypatch):
    _, cur = _servicio(monkeypatch, frozenset())
    grupos = [sql for sql, _ in cur.consultas if "GROUP BY" in sql]
    assert grupos and all("1 = 0" in sql for sql in grupos)


def test_servicio_anio_fuera_del_alcance_devuelve_vacio(monkeypatch):
    res, cur = _servicio(monkeypatch, ALCANCE, anio=2030)
    assert res["calidad_por_curso"] == [] and res["renovacion"]["total_a_renovar"] == 0
    assert not any("GROUP BY m.curso" in sql for sql, _ in cur.consultas)


def test_servicio_consulta_solo_el_establecimiento_indicado(monkeypatch):
    _, cur = _servicio(monkeypatch, ALCANCE)
    sql_est = [(s, p) for s, p in cur.consultas if "m.id_establecimiento = %s" in s]
    assert sql_est and all(p[0] == 17 for _, p in sql_est)


def test_alcance_cursos_se_importa_en_el_servicio():
    assert dashboard_service.condicion_alcance_matriculas is alcance_cursos.condicion_alcance_matriculas
