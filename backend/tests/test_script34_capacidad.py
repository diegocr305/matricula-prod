"""Script 34: plan puro de capacidad como total (sin BD)."""
import importlib.util
import pathlib
ruta = pathlib.Path(__file__).resolve().parent.parent / "produccion" / "34_capacidad_como_total.py"
spec = importlib.util.spec_from_file_location("script34", ruta)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
def fila(cap, cupos, m=0, p=0):
    return {"capacidad_autorizada": cap, "cupos_ofrecidos": cupos, "matriculados": m, "en_proceso": p}
def test_capacidad_nula_con_cupos_copia_cupos_a_capacidad():
    f = mod.planificar([fila(None, 30)])[0]
    assert f["cambia"] and f["nueva_capacidad"] == 30
def test_cupos_distintos_de_capacidad_se_igualan_a_la_capacidad():
    f = mod.planificar([fila(45, 9)])[0]
    assert f["cambia"] and f["nueva_capacidad"] == 45
def test_fila_ya_consistente_no_cambia_y_sin_datos_tampoco():
    a, b = mod.planificar([fila(45, 45), fila(None, None)])
    assert not a["cambia"] and not b["cambia"] and b["nueva_capacidad"] is None
def test_marca_capacidad_menor_que_alumnos():
    a, b = mod.planificar([fila(30, 30, m=10, p=21), fila(30, 30, m=10, p=20)])
    assert a["bajo_alumnos"] and not b["bajo_alumnos"]
