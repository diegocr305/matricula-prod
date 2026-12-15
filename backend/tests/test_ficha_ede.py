"""Validación de la ficha EDE: padre/madre obligatorios salvo casilla 'no se cuenta con datos'."""
from services.ficha_ede_service import validar

SIN_PADRES = {"sin_datos_padre": True, "sin_datos_madre": True}
PADRE = {"nombres": "Juan", "apellido_paterno": "Pérez", "telefono": "912345678"}


def test_casillas_marcadas_no_exigen_datos():
    assert validar(SIN_PADRES) == []


def test_sin_casilla_exige_nombre_y_contacto():
    e = validar({"sin_datos_madre": True, "sin_datos_padre": False})
    assert len(e) == 1 and "padre" in e[0]
    e = validar({"sin_datos_madre": True, "padre": {"nombres": "Juan", "apellido_paterno": "Pérez"}})
    assert len(e) == 1 and "contacto" in e[0]
    assert validar({"sin_datos_madre": True, "padre": PADRE}) == []


def test_correo_y_catalogos():
    e = validar({"sin_datos_madre": True, "padre": {**PADRE, "correo": "malo"}})
    assert any("correo" in x for x in e)
    assert validar({**SIN_PADRES, "pueblo_originario": "Mapuche", "identidad_genero": "Cisgénero",
                    "vive_con": "Madre", "nivel_educacional_apoderado": "Media completa"}) == []
    assert len(validar({**SIN_PADRES, "pueblo_originario": "Vikingo", "identidad_genero": "x",
                        "vive_con": "x", "nivel_educacional_apoderado": "x"})) == 4


def test_solo_se_valida_la_seccion_enviada():
    assert validar({"pueblo_originario": "Mapuche"}) == []
    assert len(validar({"padre": {}, "sin_datos_madre": True})) == 1


def test_vinculo_con_apoderado_no_exige_datos():
    assert validar({"padre_es": "titular", "sin_datos_madre": True, "sin_datos_padre": False}) == []


# --- Padre y madre son personas distintas (bug: el titular "Madre" quedaba también como padre) ---
import pytest
from fastapi import HTTPException
from services import ficha_ede_service as ede


class CurGuardar:
    """Estudiante con titular 33882 y suplente 33883; relacion_estudiante por id."""
    def __init__(self, relaciones, padre=None, madre=None):
        self.relaciones, self.padre, self.madre, self.updates, self._r = relaciones, padre, madre, [], None
    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        if s.startswith("SELECT id_padre, id_madre"):
            self._r = (self.padre, self.madre, 33882, 33883)
        elif "SELECT relacion_estudiante" in s:
            self._r = (self.relaciones.get(params[0]),)
        elif s.startswith("UPDATE matriculas.estudiante"):
            self.updates.append((s, params))
    def fetchone(self):
        return self._r


def test_titular_madre_no_puede_ser_el_padre():
    cur = CurGuardar({33882: "Madre"})
    with pytest.raises(HTTPException) as e:
        ede.guardar(cur, 99929, "27954382-3", {"padre_es": "titular", "madre_es": "titular"})
    assert e.value.status_code == 422 and "Madre" in e.value.detail
    assert cur.updates == []


def test_titular_padre_no_puede_ser_la_madre():
    with pytest.raises(HTTPException) as e:
        ede.guardar(CurGuardar({33882: "Padre"}), 1, "1-9", {"madre_es": "titular", "sin_datos_padre": True})
    assert e.value.status_code == 422


def test_mismo_apoderado_como_padre_y_madre_da_422():
    cur = CurGuardar({33882: "Otro"})
    with pytest.raises(HTTPException) as e:
        ede.guardar(cur, 1, "1-9", {"padre_es": "titular", "madre_es": "titular"})
    assert e.value.status_code == 422 and "misma persona" in e.value.detail
    assert cur.updates == []


def test_cambiar_solo_la_madre_al_padre_vigente_da_422():
    with pytest.raises(HTTPException):
        ede.guardar(CurGuardar({33883: "Otro"}, padre=33883), 1, "1-9", {"madre_es": "suplente"})


def test_titular_madre_como_madre_y_suplente_padre_como_padre_se_guarda():
    cur = CurGuardar({33882: "Madre", 33883: "Padre"})
    ede.guardar(cur, 1, "1-9", {"madre_es": "titular", "padre_es": "suplente"})
    (sql, params), = cur.updates
    assert "id_padre" in sql and 33883 in params and 33882 in params


def test_parentesco_incompatible():
    assert ede.parentesco_incompatible("padre", " MADRE ")
    assert ede.parentesco_incompatible("madre", "Padre")
    assert not ede.parentesco_incompatible("madre", "Madre")
    assert not ede.parentesco_incompatible("padre", "Apoderado titular")


def test_script_40_decide_segun_parentesco():
    import importlib.util, pathlib
    ruta = pathlib.Path(__file__).resolve().parent.parent / "produccion" / "40_corregir_padre_igual_madre.py"
    spec = importlib.util.spec_from_file_location("s40", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.decidir(" Madre ") == "quitar_padre"
    assert m.decidir("PADRE") == "quitar_madre"
    assert m.decidir("Apoderado Titular") is None and m.decidir(None) is None
