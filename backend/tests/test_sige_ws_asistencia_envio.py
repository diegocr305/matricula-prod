"""Armado del envío de asistencia a SIGE: mes en curso, días lectivos/tomados, letras agrupadas, IPE omitidos. Sin BD."""
from datetime import date

import pytest

from services import asistencia_diaria_service as ads
from services.sige_ws import asistencia_envio as ae
from services.sige_ws.errores import EnvioNoPermitido, FechaFueraDeMesEnCurso

HOY = date(2027, 4, 14)
FECHA = date(2027, 4, 12)


def alumno(i, run, nombre="N"):
    return {"id_estudiante": i, "run": run, "nombre": nombre}


# ------------------------------------------------------------------ mes en curso
def test_fecha_del_mes_en_curso_pasa():
    ae.validar_fecha_mes_en_curso(date(2027, 4, 1), HOY)
    ae.validar_fecha_mes_en_curso(date(2027, 4, 30), HOY)


@pytest.mark.parametrize("fecha", [date(2027, 3, 31), date(2027, 5, 1), date(2026, 4, 12), date(2028, 4, 12)])
def test_fecha_fuera_del_mes_en_curso_se_rechaza(fecha):
    with pytest.raises(FechaFueraDeMesEnCurso):
        ae.validar_fecha_mes_en_curso(fecha, HOY)


# ------------------------------------------------------------------ clasificación
def test_clasifica_presentes_ausentes_y_omite_ipe():
    alumnos = [alumno(1, "12345678-5"), alumno(2, "20167845-5"), alumno(3, "100123456789", "Con IPE"),
               alumno(4, None, "Sin run"), alumno(5, "19139111-K")]
    estados = {1: "P", 2: "A", 3: "P", 4: "A"}  # el 5 no tiene registro
    r = ae.clasificar_alumnos(alumnos, estados)
    assert r["presentes"] == [(12345678, "5")] and r["ausentes"] == [(20167845, "5")]
    assert [o["id_estudiante"] for o in r["omitidos_sin_run"]] == [3, 4] and r["sin_registro"] == 1


def test_run_con_dv_incorrecto_se_omite_no_se_corrige():
    r = ae.clasificar_alumnos([alumno(1, "12345678-0")], {1: "P"})
    assert r["presentes"] == [] and len(r["omitidos_sin_run"]) == 1


# ------------------------------------------------------------------ agrupación
def item(id_curso, letra, tipo=310, grado=1, pres=(), aus=(), omit=(), sin=0, rbd="1520"):
    return {"id_curso": id_curso, "id_establecimiento": 17, "rbd": rbd, "anio": 2027, "cod_tipo_ensenanza": tipo,
            "cod_grado": grado, "letra": letra, "presentes": list(pres), "ausentes": list(aus),
            "omitidos_sin_run": list(omit), "sin_registro": sin}


def test_agrupa_letras_por_tipo_y_grado():
    items = [item(3, "B", grado=1, pres=[(1, "9")]), item(1, "A", grado=1, aus=[(2, "7")]),
             item(2, "A", grado=2, pres=[(3, "5")]), item(4, "A", tipo=110, grado=1, pres=[(4, "3")])]
    g = ae.agrupar_por_grado(items)
    assert [(x["cod_tipo_ensenanza"], x["cod_grado"], [c["letra"] for c in x["cursos"]]) for x in g] == [
        (110, 1, ["A"]), (310, 1, ["A", "B"]), (310, 2, ["A"])]
    assert g[1]["id_cursos"] == [1, 3]


def test_resumen_cuenta_sin_exponer_runs():
    g = ae.agrupar_por_grado([item(1, "A", pres=[(1, "9"), (2, "7")], aus=[(3, "5")], omit=[{"id_estudiante": 9}], sin=2)])[0]
    r = ae.resumen_grupo(g)
    assert (r["presentes"], r["ausentes"], r["omitidos_sin_run"], r["sin_registro"]) == (2, 1, 1, 2)
    assert "run" not in str(r).lower().replace("omitidos_sin_run", "")


# ------------------------------------------------------------------ capa de BD con cursor falso
class CursorFalso:
    def __init__(self, tomado=True, estados=None, rbd="1520"):
        self.tomado, self.estados, self.rbd = tomado, estados or {}, rbd
        self._res = None

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        if "FROM matriculas.asistencia_diaria_curso" in s:
            self._res = [(1,)] if self.tomado else []
        elif "FROM matriculas.asistencia_diaria WHERE" in s:
            self._res = list(self.estados.items())
        elif "FROM matriculas.establecimiento" in s:
            self._res = [(self.rbd,)] if self.rbd else []
        else:
            raise AssertionError(s)

    def fetchone(self):
        return self._res[0] if self._res else None

    def fetchall(self):
        return self._res


CURSO = {"id_curso": 7, "anio": 2027, "id_establecimiento": 17, "cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "a",
         "curso_etiqueta": "1° Medio A"}


@pytest.fixture
def entorno(monkeypatch):
    monkeypatch.setattr(ae, "exigir_tablas", lambda cur, *t: None)
    monkeypatch.setattr(ads, "_contexto", lambda cur, curso: {})
    monkeypatch.setattr(ads, "_motivo", lambda ctx, curso, fecha: None)
    monkeypatch.setattr(ads, "alumnos_del_curso_en_fecha",
                        lambda cur, curso, fecha: [alumno(1, "12345678-5"), alumno(2, "20167845-5"), alumno(3, "100123456789")])
    return monkeypatch


def test_curso_listo_se_arma_con_runs_y_letra_en_mayuscula(entorno):
    r = ae.preparar_curso(CursorFalso(estados={1: "P", 2: "A", 3: "P"}), CURSO, FECHA, HOY)
    assert r["rbd"] == "1520" and r["letra"] == "A"
    assert r["presentes"] == [(12345678, "5")] and r["ausentes"] == [(20167845, "5")]
    assert len(r["omitidos_sin_run"]) == 1


def test_dia_no_lectivo_nunca_se_envia(entorno):
    entorno.setattr(ads, "_motivo", lambda ctx, curso, fecha: "feriado")
    with pytest.raises(EnvioNoPermitido, match="no lectivo"):
        ae.preparar_curso(CursorFalso(estados={1: "P"}), CURSO, FECHA, HOY)


def test_dia_sin_asistencia_tomada_se_rechaza(entorno):
    with pytest.raises(EnvioNoPermitido, match="no fue tomada"):
        ae.preparar_curso(CursorFalso(tomado=False, estados={1: "P"}), CURSO, FECHA, HOY)


def test_fecha_de_otro_mes_se_rechaza_antes_de_leer_la_bd(entorno):
    with pytest.raises(FechaFueraDeMesEnCurso):
        ae.preparar_curso(None, CURSO, date(2027, 3, 30), HOY)


def test_curso_de_otro_anio_o_sin_letra_se_rechaza(entorno):
    with pytest.raises(EnvioNoPermitido, match="año escolar"):
        ae.preparar_curso(CursorFalso(), {**CURSO, "anio": 2026}, FECHA, HOY)
    with pytest.raises(EnvioNoPermitido, match="letra"):
        ae.preparar_curso(CursorFalso(), {**CURSO, "letra": ""}, FECHA, HOY)


def test_curso_sin_alumnos_con_run_se_rechaza(entorno):
    entorno.setattr(ads, "alumnos_del_curso_en_fecha", lambda cur, curso, fecha: [alumno(3, "100123456789")])
    with pytest.raises(EnvioNoPermitido, match="RUN"):
        ae.preparar_curso(CursorFalso(estados={3: "P"}), CURSO, FECHA, HOY)


def test_preparar_cursos_separa_rechazados_y_listos(entorno):
    otro = {**CURSO, "id_curso": 8, "letra": "B", "curso_etiqueta": "1° Medio B"}
    antes = ads._motivo
    entorno.setattr(ads, "_motivo", lambda ctx, curso, fecha: "receso" if curso["id_curso"] == 8 else None)
    items, rechazados = ae.preparar_cursos(CursorFalso(estados={1: "P", 2: "A"}), [CURSO, otro], FECHA, HOY)
    assert [i["id_curso"] for i in items] == [7] and rechazados[0]["id_curso"] == 8 and "no lectivo" in rechazados[0]["motivo"]
    assert antes is not None


def test_preparar_cursos_propaga_fecha_fuera_de_mes(entorno):
    with pytest.raises(FechaFueraDeMesEnCurso):
        ae.preparar_cursos(CursorFalso(), [CURSO], date(2027, 5, 3), HOY)
