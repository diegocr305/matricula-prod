import io

import pytest
from fastapi import HTTPException

from services import carga_accesos_service as ca

TI = {"rol": "admin_slep", "sub": "ti@slepvalparaiso.cl"}
UATP = {"rol": "UATP", "sub": "uatp@slepvalparaiso.cl"}


def _csv(texto: str) -> bytes:
    return texto.encode("utf-8")


def test_lee_csv_con_punto_y_coma_y_alias():
    filas = ca.leer_planilla(_csv("Email;RBD;Perfil;Curso;Año\na@slepvalparaiso.cl;1520;Matriculador;;\n"), "x.csv")
    assert filas == [{"correo": "a@slepvalparaiso.cl", "rbd": "1520", "rol": "Matriculador",
                      "cursos": "", "anio": "", "fila": 2}]


def test_faltan_columnas_422():
    with pytest.raises(HTTPException) as e:
        ca.leer_planilla(_csv("correo,rol\na@slepvalparaiso.cl,Colegio\n"), "x.csv")
    assert e.value.status_code == 422 and "rbd" in e.value.detail


def test_formato_no_soportado():
    with pytest.raises(HTTPException):
        ca.leer_planilla(b"x", "x.pdf")


def test_omite_filas_vacias():
    filas = ca.leer_planilla(_csv("correo,rbd,rol\n,,\na@slepvalparaiso.cl,1520,Colegio\n"), "x.csv")
    assert len(filas) == 1 and filas[0]["fila"] == 3


def test_lee_xlsx_de_la_plantilla(monkeypatch):
    from openpyxl import Workbook
    libro = Workbook()
    h = libro.active
    h.title = "Accesos"
    h.append(ca.COLUMNAS)
    h.append(["p@slepvalparaiso.cl", 1520, "Docente_Jefe", "8° Básico A; 8° Básico B", 2027, "NO", "SI"])
    b = io.BytesIO()
    libro.save(b)
    filas = ca.leer_planilla(b.getvalue(), "plantilla.xlsx")
    assert filas[0]["rbd"] == "1520" and filas[0]["anio"] == "2027"
    assert ca._cursos_de(filas[0]) == [{"anio": 2027, "curso": "8° Básico A"}, {"anio": 2027, "curso": "8° Básico B"}]


@pytest.mark.parametrize("texto,canonico", [("Director/a", "Colegio"), ("directora", "Colegio"), ("Colegio", "Colegio"),
                                             ("Profesor jefe", "Docente_Jefe"), ("Visualizador colegio", "Visualizador_Colegio")])
def test_nombres_visibles_se_aceptan_en_la_planilla(texto, canonico):
    import roles
    assert roles.canonico(texto) == canonico
    assert roles.etiqueta_rol("Colegio") == "Director/a" and roles.etiqueta_rol("Docente_Jefe") == "Profesor jefe"


def test_cursos_sin_anio_es_error():
    with pytest.raises(ValueError):
        ca._cursos_de({"cursos": "8° Básico A", "anio": ""})


@pytest.mark.parametrize("v,esperado", [("SI", True), ("sí", True), ("x", True), ("NO", False), ("", None)])
def test_si_no(v, esperado):
    assert ca._si_no(v, None) is esperado


class Cur:
    """Cursor falso: responde según el texto de la consulta."""
    def __init__(self, accesos=None, usuarios=None, cursos=None):
        self.accesos = accesos or {}      # (correo, id_est) -> (id, rol, principal, activo)
        self.usuarios = usuarios or {}    # correo -> rol
        self.cursos = cursos or []        # [(anio, curso, cod)]
        self._r = None

    def execute(self, sql, p=None):
        s = " ".join(sql.split()).lower()
        if s.startswith("select id_establecimiento, rbd, nombre from establecimiento"):
            self._r = [(17, "1520", "LICEO MARITIMO"), (32, "1541", "ESC. EL SALVADOR")]
        elif "from usuario where" in s:
            self._r = [(self.usuarios[p[0]],)] if p[0] in self.usuarios else []
        elif "from acceso_establecimiento" in s:
            v = self.accesos.get((p[0], p[1]))
            self._r = [v] if v else []
        elif "from oferta_educativa" in s:
            self._r = []
        elif "from matricula" in s:
            self._r = list(self.cursos)
        elif "to_regclass" in s:
            self._r = [(True,)]
        elif "count(*) from acceso_curso" in s:
            self._r = [(0,)]
        else:
            raise AssertionError(sql)

    def fetchone(self):
        return self._r[0] if self._r else None

    def fetchall(self):
        return self._r


def _plan(filas, actor=UATP, **kw):
    return ca._planificar(Cur(**kw), actor, filas)


def _f(n, correo, rbd, rol, cursos="", anio="", activo="", principal=""):
    return {"fila": n, "correo": correo, "rbd": rbd, "rol": rol, "cursos": cursos, "anio": anio,
            "activo": activo, "principal": principal}


def test_plan_crear_y_errores():
    plan = _plan([
        _f(2, "Nuevo@SlepValparaiso.cl", "1520", "Matriculador"),
        _f(3, "x@gmail.com", "1520", "Colegio"),
        _f(4, "y@slepvalparaiso.cl", "9999", "Colegio"),
        _f(5, "z@slepvalparaiso.cl", "1520", "admin_slep"),
        _f(6, "nuevo@slepvalparaiso.cl", "1520", "Colegio"),
    ])
    assert plan[0]["accion"] == "crear" and plan[0]["correo"] == "nuevo@slepvalparaiso.cl"
    assert all(p["accion"] == "error" for p in plan[1:])
    assert "institucional" in plan[1]["error"]
    assert "9999" in plan[2]["error"]
    assert "repetidos" in plan[4]["error"]


def test_plan_correo_slep_no_es_acceso_de_colegio():
    plan = _plan([_f(2, "jefe@slepvalparaiso.cl", "1520", "Colegio")], usuarios={"jefe@slepvalparaiso.cl": "admin_slep"})
    assert plan[0]["accion"] == "error" and "nivel central" in plan[0]["error"]


def test_plan_docente_jefe_exige_curso_existente():
    sin = _plan([_f(2, "p@slepvalparaiso.cl", "1520", "Docente_Jefe")])
    assert sin[0]["accion"] == "error"
    malo = _plan([_f(2, "p@slepvalparaiso.cl", "1520", "Docente_Jefe", "9° Básico Z", "2027")],
                 cursos=[(2027, "8° Básico A", 110)])
    assert malo[0]["accion"] == "error" and "no existe" in malo[0]["error"]
    ok = _plan([_f(2, "p@slepvalparaiso.cl", "1520", "Docente_Jefe", "8° basico a", "2027")],
               cursos=[(2027, "8° Básico A", 110)])
    assert ok[0]["accion"] == "crear"


def test_plan_colegio_no_acepta_cursos():
    plan = _plan([_f(2, "d@slepvalparaiso.cl", "1520", "Colegio", "8° Básico A", "2027")], cursos=[(2027, "8° Básico A", 110)])
    assert plan[0]["accion"] == "error"


def test_plan_existente_actualiza_reactiva_desactiva_sin_cambios():
    acc = {("a@slepvalparaiso.cl", 17): (5, "Matriculador", False, True),
           ("b@slepvalparaiso.cl", 17): (6, "Colegio", False, False),
           ("c@slepvalparaiso.cl", 17): (7, "Colegio", False, True)}
    plan = _plan([
        _f(2, "a@slepvalparaiso.cl", "1520", "Matriculador"),
        _f(3, "b@slepvalparaiso.cl", "1520", "Colegio"),
        _f(4, "c@slepvalparaiso.cl", "1520", "Colegio", activo="NO"),
        _f(5, "a@slepvalparaiso.cl", "1541", "Visualizador_Colegio"),
        _f(6, "c@slepvalparaiso.cl", "1541", "Colegio", activo="NO"),
    ], accesos=acc)
    assert plan[0]["accion"] == "sin cambios"
    assert plan[1]["accion"].startswith("actualizar") and "reactivar" in plan[1]["accion"]
    assert plan[2]["accion"] == "desactivar"
    assert plan[3]["accion"] == "crear"
    assert plan[4]["accion"] == "error"


def test_resumen_y_publico_ocultan_internos():
    plan = _plan([_f(2, "n@slepvalparaiso.cl", "1520", "Matriculador"), _f(3, "x@gmail.com", "1520", "Colegio")])
    assert ca._resumen(plan) == {"total": 2, "crear": 1, "actualizar": 0, "desactivar": 0, "sin_cambios": 0, "errores": 1}
    assert not any(k.startswith("_") for k in ca._publico(plan[0]))


def test_procesar_vista_previa_no_escribe(monkeypatch):
    llamados = []
    monkeypatch.setattr(ca.adm, "_con_conexion", lambda op: op(Cur()))
    monkeypatch.setattr(ca.adm, "crear_acceso", lambda *a: llamados.append(a) or {"id": 1})
    r = ca.procesar(UATP, _csv("correo,rbd,rol\nn@slepvalparaiso.cl,1520,Matriculador\n"), "x.csv", aplicar=False)
    assert r["aplicado"] is False and r["resumen"]["crear"] == 1 and not llamados
    r = ca.procesar(UATP, _csv("correo,rbd,rol\nn@slepvalparaiso.cl,1520,Matriculador\n"), "x.csv", aplicar=True)
    assert len(llamados) == 1 and r["filas"][0]["aplicado"] is True
