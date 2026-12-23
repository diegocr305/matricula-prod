"""«Marcar repitente» sobre una matricula ya renovada: vuelve al grado del anio anterior y conserva la firma."""
import pytest
from fastapi import HTTPException

import services.matricula_service as ms
from services import proceso_anual_service, oferta_service


class Cur:
    """Cursor simulado: responde segun el texto de la consulta."""

    def __init__(self, mat, origen):
        self.mat = mat  # fila de la matricula (orden del SELECT de marcar/opciones)
        self.origen = origen
        self.ultimo = ""
        self.updates = []

    def execute(self, sql, params=None):
        self.ultimo = sql
        if sql.startswith("UPDATE"):
            self.updates.append(params)

    def fetchone(self):
        s = self.ultimo
        if "anio_escolar = %s AND estado <> 'Anulada'" in s:
            return self.origen
        if "numero_correlativo FROM matricula" in s:
            m = self.mat
            return (m["est"], m["alumno"], m["anio"], m["estado"], m["renov"], m["tipo"], m["grado"], m["curso"], m["nivel"], m["correl"])
        if "nivel_ensenanza FROM matricula WHERE id_matricula" in s:
            m = self.mat
            return (m["est"], m["alumno"], m["anio"], m["estado"], m["renov"], m["grado"], m["curso"], m["nivel"])
        return None

    def close(self):
        pass


class Conn:
    def __init__(self, cur):
        self.cur, self.commits = cur, 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


def _mat(**k):
    base = {"est": 27, "alumno": 5, "anio": 2027, "estado": "Activa", "renov": "Firmada", "tipo": 110, "grado": 3,
            "curso": "3° Básico B", "nivel": "Educación Básica", "correl": 295}
    base.update(k)
    return base


@pytest.fixture
def entorno(monkeypatch):
    def armar(mat, origen=(110, 2, "B", "2° básico B", "Educación Básica"), letras=("A", "B")):
        cur = Cur(mat, origen)
        conn = Conn(cur)
        monkeypatch.setattr(ms, "get_db_connection", lambda: conn)
        monkeypatch.setattr(ms, "verificar_acceso_matricula_db", lambda i, u: None)
        monkeypatch.setattr(ms, "_es_usuario_acotado", lambda u: False)
        monkeypatch.setattr(ms, "usa_correlativo_ede", lambda a: True)
        monkeypatch.setattr(ms, "correlativo_tras_cambio_curso", lambda c, e, a, t1, t2, act: act)
        monkeypatch.setattr(proceso_anual_service, "cursos_mismo_grado",
                            lambda c, e, a, t, g: [{"letra": l, "curso_etiqueta": f"{g}° Básico {l}"} for l in letras])
        llamadas = []
        monkeypatch.setattr(oferta_service, "exigir_vacante_curso", lambda *a, **k: llamadas.append(k))
        return cur, conn, llamadas
    return armar


USUARIO = {"rol": "Matriculador", "id_usuario": 1, "sub": "m@slepvalparaiso.cl", "id_establecimiento": 27}


def test_firmada_pasa_al_grado_de_origen_y_conserva_firma(entorno):
    cur, conn, vacantes = entorno(_mat())
    r = ms.marcar_repitente_matricula_db(10, USUARIO)
    assert r["ok"] and r["curso"] == "2° Básico B"
    params = cur.updates[0]
    assert params[:3] == (110, 2, "B") and params[5] == 295
    assert "estado_renovacion" not in cur.ultimo and "estado_firma" not in cur.ultimo
    assert conn.commits == 1 and vacantes and vacantes[0]["ya_cuenta"] is False


def test_letra_elegida(entorno):
    cur, _, _ = entorno(_mat())
    assert ms.marcar_repitente_matricula_db(10, USUARIO, "a")["curso"] == "2° Básico A"


def test_letra_inexistente_422(entorno):
    entorno(_mat())
    with pytest.raises(HTTPException) as e:
        ms.marcar_repitente_matricula_db(10, USUARIO, "Z")
    assert e.value.status_code == 422


def test_ya_en_el_mismo_grado_409(entorno):
    entorno(_mat(grado=2, curso="2° Básico B"))
    with pytest.raises(HTTPException) as e:
        ms.marcar_repitente_matricula_db(10, USUARIO)
    assert e.value.status_code == 409


def test_sin_matricula_del_anio_anterior_409(entorno):
    entorno(_mat(), origen=None)
    with pytest.raises(HTTPException) as e:
        ms.marcar_repitente_matricula_db(10, USUARIO)
    assert e.value.status_code == 409


def test_anulada_no_se_marca(entorno):
    entorno(_mat(estado="Anulada"))
    with pytest.raises(HTTPException) as e:
        ms.marcar_repitente_matricula_db(10, USUARIO)
    assert e.value.status_code == 409


def test_8_basico_a_1_medio_vuelve_a_8(entorno):
    cur, _, _ = entorno(_mat(tipo=310, grado=1, curso="1° Medio A", nivel="Educación Media", renov="Pendiente firma"),
                        origen=(110, 8, "A", "8° básico A", "Educación Básica"))
    r = ms.marcar_repitente_matricula_db(10, USUARIO)
    assert r["curso"] == "8° Básico A" and cur.updates[0][:3] == (110, 8, "A")


def test_media_tp_cambia_de_plan_entre_anios():
    """3° medio A 610 en 2026; en 2027 el 3° medio A es 810: repite en 3° A con el tipo del curso de 2027."""
    import services.proceso_anual_service as pas

    class C:
        def __init__(self):
            self.q = ""

        def execute(self, sql, p=None):
            self.q = sql

        def fetchall(self):
            return [(810, 3, "A", "3° Medio A"), (510, 3, "H", "3° Medio H")]

    orig = pas._estructura
    pas._estructura = lambda cur, e, a: []
    orig_tabla = pas.existe_tabla
    pas.existe_tabla = lambda cur, t: True
    try:
        cursos = pas.cursos_mismo_grado(C(), 22, 2027, 610, 3)
    finally:
        pas._estructura, pas.existe_tabla = orig, orig_tabla
    assert [(c["letra"], c["cod_tipo_ensenanza"]) for c in cursos] == [("A", 810), ("H", 510)]
