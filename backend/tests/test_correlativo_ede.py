"""Correlativo EDE (Res. Ex. 0030/2021, 5.1): por (colegio, año, nivel EDE), desde 2027.
Lógica pura con un cursor simulado: no toca la base."""
from catalogo_ensenanza import TIPOS_ENSENANZA, nivel_ede
from services import correlativo_service as cs


class CursorFalso:
    """Simula el contador atómico (INSERT ... ON CONFLICT ... RETURNING ultimo)."""

    def __init__(self):
        self.contador, self._ultimo = {}, None

    def execute(self, sql, params):
        clave = tuple(params)
        self.contador[clave] = self.contador.get(clave, 0) + 1
        self._ultimo = self.contador[clave]

    def fetchone(self):
        return (self._ultimo,)


def test_solo_desde_2027():
    assert not cs.usa_correlativo_ede(2026)
    assert cs.usa_correlativo_ede(2027) and cs.usa_correlativo_ede("2028")
    assert not cs.usa_correlativo_ede(None)


def test_niveles_ede_del_catalogo():
    assert nivel_ede(10) == "01" and nivel_ede(110) == "02" and nivel_ede(310) == "05"
    assert nivel_ede(410) == nivel_ede(510) == "07"
    assert nivel_ede(999) is None
    assert all(len(v[1]) == 2 for v in TIPOS_ENSENANZA.values())


def test_numeracion_independiente_por_nivel_y_colegio():
    cur = CursorFalso()
    basica = [cs.siguiente_correlativo_ede(cur, 17, 2027, 110) for _ in range(3)]
    media = [cs.siguiente_correlativo_ede(cur, 17, 2027, 310) for _ in range(2)]
    otro = cs.siguiente_correlativo_ede(cur, 18, 2027, 110)
    assert basica == [1, 2, 3] and media == [1, 2] and otro == 1


def test_tp_comparte_nivel_aunque_cambie_el_codigo():
    cur = CursorFalso()
    assert cs.siguiente_correlativo_ede(cur, 17, 2027, 410) == 1
    assert cs.siguiente_correlativo_ede(cur, 17, 2027, 610) == 2


def test_cambio_de_curso_mismo_nivel_conserva_numero():
    cur = CursorFalso()
    assert cs.correlativo_tras_cambio_curso(cur, 17, 2027, 110, 110, 25) == 25
    assert cur.contador == {}


def test_cambio_de_nivel_toma_el_siguiente_del_nivel_nuevo():
    cur = CursorFalso()
    cs.siguiente_correlativo_ede(cur, 17, 2027, 212)
    assert cs.correlativo_tras_cambio_curso(cur, 17, 2027, 110, 212, 25) == 2


def test_sin_numero_previo_asigna_uno():
    cur = CursorFalso()
    assert cs.correlativo_tras_cambio_curso(cur, 17, 2027, 110, 110, None) == 1
