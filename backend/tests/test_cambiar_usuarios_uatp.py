"""Sin BD: el script de cambio a UATP no ejecuta nada al importarse y su lista es correcta."""
import importlib.util
import sys
from pathlib import Path

RUTA = Path(__file__).resolve().parents[1] / "produccion" / "cambiar_usuarios_uatp.py"


def _cargar():
    spec = importlib.util.spec_from_file_location("cambiar_usuarios_uatp", RUTA)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_siete_correos_del_dominio():
    m = _cargar()
    assert len(m.CORREOS_UATP) == 7
    assert len(set(m.CORREOS_UATP)) == 7
    assert all(c.endswith("@slepvalparaiso.cl") and c == c.lower() for c in m.CORREOS_UATP)
    assert "ignacio.melo@slepvalparaiso.cl" in m.CORREOS_UATP
    assert "miguel.solis@slepvalparaiso.cl" not in m.CORREOS_UATP


def test_importar_no_conecta_a_la_bd():
    sys.modules.pop("database", None)
    _cargar()
    assert "database" not in sys.modules


def test_clasificar_solo_cambia_visualizador_slep():
    m = _cargar()
    filas = [
        (1, "ignacio.melo@slepvalparaiso.cl", "Visualizador_SLEP", True),
        (2, "anibal.galdames@slepvalparaiso.cl", "UATP", True),
        (3, "karina.ponce.ramirez@slepvalparaiso.cl", "admin_slep", True),
    ]
    a_cambiar, ya, otro, faltan = m.clasificar(filas)
    assert [f[0] for f in a_cambiar] == [1]
    assert [f[0] for f in ya] == [2]
    assert [f[0] for f in otro] == [3]
    assert len(faltan) == 4
