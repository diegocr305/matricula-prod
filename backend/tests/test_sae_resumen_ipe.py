"""El resumen SAE debe reconocer al alumno con IPE: el RGM lo guarda con DV y la lista SAE sin DV."""
import services.sae_service as svc


class CurFalso:
    def __init__(self, filas):
        self.filas = filas

    def execute(self, *a, **k):
        pass

    def fetchall(self):
        return self.filas


def _resultado(run, estado, nombre="X"):
    return {"run": run, "nombre": nombre, "estado_sae": estado, "estado_original": estado, "cod_tipo_ensenanza": 110,
            "cod_grado": 1, "grado_texto": "1° básico", "jornada": ""}


def _resumen(monkeypatch, resultados, matriculas):
    monkeypatch.setattr(svc, "obtener_lista_vigente", lambda cur, a, i: {"id_carga": 1, "archivo": "x", "cargada_en": None, "total": len(resultados), "invalidas": 0})
    monkeypatch.setattr(svc, "cargar_resultados", lambda cur, a, i: resultados)
    return svc._resumen_colegio_cur(CurFalso(matriculas), 2027, 1)


def test_continua_con_ipe_con_dv_en_rgm_no_sale_sin_prematricula(monkeypatch):
    res = {"100833203": _resultado("100833203", "continua"), "12345678-5": _resultado("12345678-5", "continua")}
    mats = [("100833203-3", "Ana", "Perez", "Activa", "Por renovar"), ("12.345.678-5", "Luis", "Soto", "Activa", "Por renovar")]
    r = _resumen(monkeypatch, res, mats)
    assert r["conteos"]["continua_sin_prematricula"] == 0
    assert r["conteos"]["prematriculas_fuera_de_lista"] == 0


def test_ipe_realmente_sin_matricula_sigue_apareciendo(monkeypatch):
    res = {"100833203": _resultado("100833203", "continua"), "100999999": _resultado("100999999", "continua")}
    mats = [("100833203-3", "Ana", "Perez", "Activa", "Por renovar")]
    r = _resumen(monkeypatch, res, mats)
    assert [i["run"] for i in r["listas"]["continua_sin_prematricula"]] == ["100999999"]


def test_prematricula_fuera_de_lista_real_se_mantiene(monkeypatch):
    res = {"100833203": _resultado("100833203", "continua")}
    mats = [("100833203-3", "Ana", "Perez", "Activa", "Por renovar"), ("100777777-1", "Eva", "Rios", "Activa", "Por renovar"),
            ("11.111.111-1", "Sol", "Mar", "Activa", "Por renovar")]
    r = _resumen(monkeypatch, res, mats)
    assert r["conteos"]["prematriculas_fuera_de_lista"] == 2
