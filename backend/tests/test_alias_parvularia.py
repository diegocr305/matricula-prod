"""Alias de parvularia en la clave de curso: «Kínder A» == «2° nivel de Transición (Kinder) A»."""
import pytest
from fastapi import HTTPException

import alcance_cursos as ac
import roles
from filtros_curso import sql_clave
from services import admin_usuarios_service as svc

KINDER = ["Kínder A", "Kinder A", "kinder a", "KINDER  A", "NT2 A", "2° nivel de Transición A",
          "2° Nivel de Transición (Kinder) A", "2do nivel de transicion (kínder) A", "Segundo nivel de transición A"]
PREKINDER = ["Pre-kínder B", "Prekinder B", "Pre kinder B", "NT1 B", "1er nivel de transición B",
             "1° Nivel de Transición (Pre-Kinder) B", "Primer nivel de transición B"]


@pytest.mark.parametrize("texto", KINDER)
def test_kinder_con_letra_es_la_misma_clave(texto):
    assert ac.clave_curso(texto) == ac.clave_curso("2° nivel de Transición (Kinder) A") == "nt2 a"


@pytest.mark.parametrize("texto", PREKINDER)
def test_prekinder_con_letra_es_la_misma_clave(texto):
    assert ac.clave_curso(texto) == ac.clave_curso("1er nivel de Transición (Pre-Kinder) B") == "nt1 b"


def test_kinder_y_prekinder_no_se_mezclan_ni_cambian_de_letra():
    assert ac.clave_curso("Kínder A") != ac.clave_curso("Pre-kínder A")
    assert ac.clave_curso("Kínder A") != ac.clave_curso("Kínder B")


def test_clave_es_idempotente():
    for t in KINDER + PREKINDER:
        k = ac.clave_curso(t)
        assert ac.alias_parvularia(k) == k


@pytest.mark.parametrize("texto,esperada", [
    ("8° Básico A", "8 basico a"), ("8º BASICO  A", "8 basico a"), ("1° Medio A", "1 medio a"),
    ("3° medio b", "3 medio b"), ("1° nivel medio", "1 nivel medio"), ("7° Básico C", "7 basico c"),
])
def test_basica_y_media_no_cambian(texto, esperada):
    assert ac.clave_curso(texto) == esperada


def test_sql_clave_traduce_los_mismos_alias():
    sql = sql_clave("m.curso")
    assert "\\y" in sql and "\\b" not in sql
    assert "'nt2'" in sql and "'nt1'" in sql
    # un patron SQL por cada alias de Python
    assert sql.count("regexp_replace(") >= len(ac.ALIAS_PARVULARIA) + 2


def test_alcance_con_clave_antigua_kinder_a_ve_el_curso_real():
    # acceso_curso guardado antes del alias: 'kinder a'
    alcance = ac.alcance_efectivo(roles.MATRICULADOR, [(2027, "kinder a"), (2027, "8 basico a")])
    assert ac.curso_en_alcance(alcance, 2027, "2° nivel de Transición (Kinder) A")
    assert ac.curso_en_alcance(alcance, 2027, "Kínder A")
    assert ac.curso_en_alcance(alcance, 2027, "8° Básico A")
    assert not ac.curso_en_alcance(alcance, 2027, "Kínder B")
    assert not ac.curso_en_alcance(alcance, 2027, "1° nivel de Transición (Pre-Kinder) A")
    ac.exigir_curso_en_alcance({"alcance_cursos": alcance}, 2027, "2° nivel de Transición (Kinder) A")
    with pytest.raises(HTTPException) as e:
        ac.exigir_curso_en_alcance({"alcance_cursos": alcance}, 2027, "Kínder B")
    assert e.value.status_code == 403


def test_alcance_filtra_cursos_existentes_con_alias():
    alcance = ac.alcance_efectivo(roles.MATRICULADOR, [(2027, "kinder a")])
    existentes = ["2° nivel de Transición (Kinder) A", "2° nivel de Transición (Kinder) B", "1° Medio A"]
    assert ac.filtrar_cursos_permitidos(alcance, 2027, existentes) == ["2° nivel de Transición (Kinder) A"]


def test_resolver_cursos_acepta_kinder_a_si_la_matricula_dice_nivel_de_transicion():
    existentes = [(2027, "2° nivel de Transición (Kinder) A", 10), (2027, "8° Básico A", 110)]
    res = svc.resolver_cursos([{"anio": 2027, "curso": "Kínder A"}], existentes)
    assert len(res) == 1 and res[0][0] == 2027 and res[0][1] == "nt2 a" and res[0][3] == 10
    # la etiqueta guardada es la real de la matrícula, no la tipeada
    assert "Transici" in res[0][2]


def test_resolver_cursos_sigue_rechazando_un_curso_inexistente():
    existentes = [(2027, "2° nivel de Transición (Kinder) A", 10)]
    with pytest.raises(HTTPException) as e:
        svc.resolver_cursos([{"anio": 2027, "curso": "Kínder B"}], existentes)
    assert e.value.status_code == 422


def test_deduplicar_cursos_une_alias_y_conserva_el_texto_real_primero():
    filas = [("2° nivel de Transición (Kinder) A", 10), ("Kínder A", 10), ("8° Básico A", 110)]
    out = svc.deduplicar_cursos(filas)
    assert len(out) == 2
    assert any("Transici" in c["etiqueta"] for c in out)
    assert not any(c["etiqueta"] == "Kínder A" for c in out)


class _CurFalso:
    """Cursor mínimo para crear_acceso: una matrícula con el texto real de parvularia y sin oferta educativa."""
    def __init__(self, cursos_matricula):
        self.cursos = cursos_matricula
        self.insertados = []
        self._fila = None
        self._filas = []

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        self._fila, self._filas = None, []
        if s.startswith("SELECT 1 FROM establecimiento"):
            self._fila = (1,)
        elif s.startswith("SELECT rol FROM usuario") or s.startswith("SELECT 1 FROM acceso_establecimiento"):
            self._fila = None
        elif s.startswith("INSERT INTO acceso_establecimiento"):
            self._fila = (77,)
        elif "to_regclass" in s:
            self._fila = (s.count("acceso_curso") > 0,)
        elif s.startswith("SELECT DISTINCT anio_escolar, curso, cod_tipo_ensenanza FROM matricula"):
            self._filas = list(self.cursos)
        elif s.startswith("INSERT INTO acceso_curso"):
            self.insertados.append(params)

    def fetchone(self):
        return self._fila

    def fetchall(self):
        return self._filas


def test_crear_acceso_acepta_kinder_a_cuando_la_matricula_dice_nivel_de_transicion(monkeypatch):
    from services import modulo_academico
    monkeypatch.setattr(modulo_academico, "existe_tabla", lambda cur, nombre: False)
    cur = _CurFalso([(2027, "2° nivel de Transición (Kinder) A", 10), (2027, "8° Básico A", 110)])
    actor = {"rol": "UATP", "sub": "uatp@slepvalparaiso.cl"}
    datos = {"correo": "silvia.molina@slepvalparaiso.cl", "id_establecimiento": 17, "rol": "Matriculador",
             "cursos": [{"anio": 2027, "curso": "Kínder A"}, {"anio": 2027, "curso": "8° Básico A"}]}
    res = svc.crear_acceso(actor, datos, cur=cur)
    assert res["id"] == 77
    claves = {p[2] for p in cur.insertados}
    assert claves == {"nt2 a", "8 basico a"}
    etiquetas = {p[3] for p in cur.insertados}
    assert any("Transici" in e for e in etiquetas)


def test_crear_acceso_rechaza_kinder_b_inexistente(monkeypatch):
    from services import modulo_academico
    monkeypatch.setattr(modulo_academico, "existe_tabla", lambda cur, nombre: False)
    cur = _CurFalso([(2027, "2° nivel de Transición (Kinder) A", 10)])
    actor = {"rol": "UATP", "sub": "uatp@slepvalparaiso.cl"}
    datos = {"correo": "x.y@slepvalparaiso.cl", "id_establecimiento": 17, "rol": "Matriculador",
             "cursos": [{"anio": 2027, "curso": "Kínder B"}]}
    with pytest.raises(HTTPException) as e:
        svc.crear_acceso(actor, datos, cur=cur)
    assert e.value.status_code == 422


def test_listar_cursos_ofrece_el_texto_real_que_valida_crear_acceso(monkeypatch):
    from services import modulo_academico
    monkeypatch.setattr(modulo_academico, "existe_tabla", lambda cur, nombre: False)
    cur = _CurFalso([(2027, "2° nivel de Transición (Kinder) A", 10), (2027, "8° Básico A", 110)])
    monkeypatch.setattr(svc, "_con_conexion", lambda op: op(cur))
    ofrecidos = svc.listar_cursos(17, 2027)
    assert len(ofrecidos) == 2
    for c in ofrecidos:
        svc.resolver_cursos([{"anio": 2027, "curso": c["etiqueta"]}], cur.cursos)
