"""Sobrecupo por matriculados reales, contador de ocupacion por curso y «No renueva» general (steering 23, 27 y 28).
BD simulada: no se escribe nada."""
import pytest
from fastapi import HTTPException

import reglas_oferta as r
import roles
from services import no_renueva_service as nrs
from services import oferta_service
import services.matricula_service as matricula_service


class Cur:
    def __init__(self, fila=None):
        self.sql = []
        self.fila = fila

    def execute(self, sql, params=None):
        self.sql.append((" ".join(sql.split()), params))

    def fetchone(self):
        return self.fila

    def close(self):
        pass


class Conn:
    def __init__(self, cur):
        self._cur = cur
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self._cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


def _estado(cupos, matriculados, por_confirmar):
    return {"capacidad": cupos, "cupos": cupos, "matriculados": matriculados, "en_proceso": por_confirmar}


# ------------------------------------------------------------------ regla de sobrecupo
def test_matriculador_puede_matricular_si_matriculados_bajo_cupos_aunque_con_por_confirmar_se_llene(monkeypatch):
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", lambda *a, **k: _estado(30, 25, 10))
    for rol in ("Matriculador", "Docente_Jefe"):
        oferta_service.exigir_vacante_curso(Cur(), {"rol": rol}, 17, 2027, "1° Medio A")  # no lanza


@pytest.mark.parametrize("matriculados", [30, 31])
def test_matriculador_y_docente_jefe_bloquean_si_matriculados_llegan_a_cupos(monkeypatch, matriculados):
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", lambda *a, **k: _estado(30, matriculados, 0))
    for rol in ("Matriculador", "Docente_Jefe"):
        with pytest.raises(HTTPException) as e:
            oferta_service.exigir_vacante_curso(Cur(), {"rol": rol}, 17, 2027, "1° Medio A")
        assert e.value.status_code == 409 and "no tiene vacantes" in e.value.detail and "Director/a" in e.value.detail


@pytest.mark.parametrize("rol", ["Colegio", "admin_slep", "Admision_SLEP"])
def test_director_ti_y_admision_siguen_pudiendo_matricular_sobre_capacidad(monkeypatch, rol):
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", lambda *a, **k: _estado(30, 40, 5))
    oferta_service.exigir_vacante_curso(Cur(), {"rol": rol}, 17, 2027, "1° Medio A")


def test_confirmar_la_propia_prematricula_del_mismo_curso_no_bloquea(monkeypatch):
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", lambda *a, **k: _estado(30, 30, 3))
    oferta_service.exigir_vacante_curso(Cur(), {"rol": "Matriculador"}, 17, 2027, "1° Medio A", ya_cuenta=True)


def test_reglas_puras_de_bloqueo():
    assert r.bloquea_matricula_por_cupos(30, 29) is False
    assert r.bloquea_matricula_por_cupos(30, 30) is True
    assert r.bloquea_matricula_por_cupos(None, 99) is False
    assert r.bloquea_matricula_por_cupos(30, 30, ya_cuenta=True) is False


def test_calcular_ocupacion_numeros_y_colores():
    assert r.calcular_ocupacion(30, 25, 3) == {"cupos": 30, "vacantes_hoy": 5, "vacantes_si_confirman": 2, "ocupacion": "ok"}
    assert r.calcular_ocupacion(30, 25, 8)["ocupacion"] == "no_alcanza"
    assert r.calcular_ocupacion(30, 25, 8)["vacantes_si_confirman"] == -3
    assert r.calcular_ocupacion(30, 30, 0)["ocupacion"] == "sin_vacantes"
    assert r.calcular_ocupacion(30, 32, 0)["vacantes_hoy"] == -2
    assert r.calcular_ocupacion(None, 5, 5)["ocupacion"] == "sin_datos"


def test_limite_prefiere_capacidad_y_cae_a_cupos():
    assert r.limite_cupos(30, 28) == 30
    assert r.limite_cupos(None, 28) == 28
    assert r.limite_cupos(None, None) is None


def test_no_renueva_no_cuenta_como_matriculado_ni_por_confirmar():
    assert "<> 'no renueva'" in r.SQL_ES_MATRICULADO
    assert "'no renueva'" not in r.SQL_ES_EN_PROCESO


def test_combinar_expone_por_confirmar_y_vacantes():
    cursos = [{"cod_tipo_ensenanza": 110, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1° Basico A", "matriculados": 25, "en_proceso": 8}]
    ofertas = [{"cod_tipo_ensenanza": 110, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1° Basico A", "reconocimiento_oficial": True,
                "rex_reconocimiento_numero": "R", "capacidad_autorizada": 30, "cupos_ofrecidos": 30}]
    f = r.combinar_cursos_y_oferta(cursos, ofertas)[0]
    assert (f["cupos"], f["matriculados"], f["por_confirmar"], f["vacantes_hoy"], f["vacantes_si_confirman"]) == (30, 25, 8, 5, -3)
    assert f["ocupacion"] == "no_alcanza"


def test_ocupacion_cursos_respeta_alcance_por_curso(monkeypatch):
    cursos = [{"id_establecimiento": 17, "cod_tipo_ensenanza": 110, "cod_grado": g, "letra": "A", "curso_etiqueta": f"{g}° Básico A",
               "matriculados": 10, "en_proceso": 2} for g in (1, 2)]
    ofertas = [{**c, "reconocimiento_oficial": True, "rex_reconocimiento_numero": "R", "rex_reconocimiento_fecha": None,
                "capacidad_autorizada": 30, "cupos_ofrecidos": 30, "observaciones": None} for c in cursos]
    monkeypatch.setattr(oferta_service, "get_db_connection", lambda: Conn(Cur()))
    monkeypatch.setattr(oferta_service, "existe_tabla", lambda *a: True)
    monkeypatch.setattr(oferta_service, "_leer", lambda *a: (cursos, ofertas))
    todo = oferta_service.ocupacion_cursos(17, 2027, {"rol": "Colegio", "alcance_cursos": None})
    assert [c["cod_grado"] for c in todo["cursos"]] == [1, 2] and todo["cursos"][0]["vacantes_hoy"] == 20
    acotado = oferta_service.ocupacion_cursos(17, 2027, {"rol": "Matriculador", "alcance_cursos": frozenset({(2027, "2 basico a")})})
    assert [c["cod_grado"] for c in acotado["cursos"]] == [2]
    vacio = oferta_service.ocupacion_cursos(17, 2027, {"rol": "Docente_Jefe", "alcance_cursos": frozenset()})
    assert vacio["cursos"] == []


# ------------------------------------------------------------------ No renueva general
@pytest.fixture
def bd(monkeypatch):
    estado = {"cur": None, "conn": None}

    def montar(fila_sel, fila_est=(10, 17)):
        class C(Cur):
            def fetchone(self_inner):
                ultimo = self_inner.sql[-1][0]
                if ultimo.startswith("SELECT id_estudiante, id_establecimiento"):
                    return fila_est
                return fila_sel
        cur = C()
        estado["cur"], estado["conn"] = cur, Conn(cur)
        monkeypatch.setattr(nrs, "get_db_connection", lambda: estado["conn"])
        monkeypatch.setattr(matricula_service, "bloquear_estudiante", lambda *a, **k: None)
        return estado
    return montar


def _u(rol, est=17):
    return {"rol": rol, "id_usuario": 1, "id_establecimiento": est}


MOTIVO = "La familia avisó que se traslada de ciudad."


def test_director_marca_no_renueva_y_deja_motivo(bd):
    e = bd(("Activa", "Por renovar", None))
    res = nrs.marcar_no_renueva_general(300, _u("Colegio"), MOTIVO)
    assert res["estado_renovacion"] == "No renueva" and e["conn"].commits == 1
    sqls = [s for s, _ in e["cur"].sql]
    assert any("SET estado_renovacion = 'No renueva'" in s for s in sqls)
    obs = [p for s, p in e["cur"].sql if s.startswith("UPDATE matricula SET observaciones")][0]
    assert obs[0] == f"[No renueva] {MOTIVO}"
    assert not any("SET estado =" in s or "DELETE" in s for s in sqls)


@pytest.mark.parametrize("estado_renov", ["Por renovar", "Pendiente firma"])
def test_acepta_ambos_estados_de_pre_matricula(bd, estado_renov):
    bd(("Activa", estado_renov, None))
    assert nrs.marcar_no_renueva_general(300, _u("admin_slep", est=None), MOTIVO)["ok"] is True


@pytest.mark.parametrize("rol", ["Matriculador", "Docente_Jefe", "UATP", "Visualizador_Colegio"])
def test_matriculador_y_otros_roles_reciben_403(bd, rol):
    e = bd(("Activa", "Por renovar", None))
    with pytest.raises(HTTPException) as exc:
        nrs.marcar_no_renueva_general(300, _u(rol), MOTIVO)
    assert exc.value.status_code == 403 and e["cur"].sql == []


@pytest.mark.parametrize("motivo", ["", "corto", "x" * 501, None])
def test_motivo_invalido_es_422(bd, motivo):
    bd(("Activa", "Por renovar", None))
    with pytest.raises(HTTPException) as exc:
        nrs.marcar_no_renueva_general(300, _u("Colegio"), motivo)
    assert exc.value.status_code == 422


@pytest.mark.parametrize("fila", [("Activa", "Firmada", None), ("Activa", None, None), ("Anulada", "Por renovar", None),
                                  ("Activa", "No renueva", None), ("Activa", "Por renovar", "2027-03-01"),
                                  ("Retirado", "Por renovar", None)])
def test_solo_pre_matriculas_vigentes_409(bd, fila):
    e = bd(fila)
    with pytest.raises(HTTPException) as exc:
        nrs.marcar_no_renueva_general(300, _u("Colegio"), MOTIVO)
    assert exc.value.status_code == 409 and e["conn"].rollbacks == 1


def test_director_de_otro_colegio_403_y_matricula_inexistente_404(bd):
    bd(("Activa", "Por renovar", None))
    with pytest.raises(HTTPException) as exc:
        nrs.marcar_no_renueva_general(300, _u("Colegio", est=99), MOTIVO)
    assert exc.value.status_code == 403
    bd(None, fila_est=None)
    with pytest.raises(HTTPException) as exc:
        nrs.marcar_no_renueva_general(300, _u("Colegio"), MOTIVO)
    assert exc.value.status_code == 404


def test_helper_de_rol():
    assert [roles.puede_marcar_no_renueva(x) for x in ("Colegio", "admin_slep", "Admision_SLEP", "Matriculador", "Docente_Jefe", "UATP")] == \
        [True, True, True, False, False, False]
