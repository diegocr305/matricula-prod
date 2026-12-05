"""Script 22: siembra la estructura 2027 del RBD 1520 como borrador, sin pisar ni activar."""
import importlib.util
from pathlib import Path
from tests._proceso_fake import BD, Cur
RUTA = Path(__file__).resolve().parent.parent / "produccion" / "22_sembrar_estructura_1520.py"
spec = importlib.util.spec_from_file_location("sembrar_1520", RUTA)
sembrar_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sembrar_mod)
def test_estructura_informada_por_la_directora():
    cursos = sembrar_mod.cursos_a_sembrar()
    etiquetas = [c[3] for c in cursos]
    assert len(cursos) == 21 and len(set(etiquetas)) == 21
    assert "7° Básico A" in etiquetas and "8° Básico B" in etiquetas and "8° Básico C" not in etiquetas
    assert "1° Medio E" in etiquetas and "2° Medio E" in etiquetas and "3° Medio D" in etiquetas and "3° Medio E" not in etiquetas
    assert "4° Medio D" in etiquetas and "4° Medio E" not in etiquetas
    assert {c[0] for c in cursos} == {110, 310}
def test_siembra_sin_datos_y_sin_activar():
    bd = BD()
    r = sembrar_mod.sembrar(Cur(bd), 17, 2027, None, 9)
    assert r["cursos"] == 21 and r["nuevos"] == 21
    for sql, params in bd.ejecutado("INSERT INTO matriculas.oferta_educativa"):
        assert "ON CONFLICT (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra) DO NOTHING" in sql
        assert params[6] is None and params[7] is None  # capacidad y cupos NULL
    assert not bd.ejecutado("estado = 'activo'") and not bd.ejecutado("estructura_confirmada_en")
    assert "estado = 'no_iniciado'" in bd.ejecutado("SET estado = 'en_configuracion'")[0][0]
def test_capacidad_defecto_explicita():
    bd = BD()
    sembrar_mod.sembrar(Cur(bd), 17, 2027, 45, 9)
    assert all(p[6] == 45 and p[7] == 45 for _s, p in bd.ejecutado("INSERT INTO matriculas.oferta_educativa"))
def test_filas_existentes_no_se_cuentan_como_nuevas():
    class CurExistente(Cur):
        def execute(self, sql, params=None):
            super().execute(sql, params)
            if "INSERT INTO matriculas.oferta_educativa" in sql:
                self.rowcount = 0
    bd = BD()
    r = sembrar_mod.sembrar(CurExistente(bd), 17, 2027, None, 9)
    assert r["nuevos"] == 0 and r["existentes"] == 21
    assert not bd.ejecutado("INSERT INTO matriculas.proceso_anual_evento")
