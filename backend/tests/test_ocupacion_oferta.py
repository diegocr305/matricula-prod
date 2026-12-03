"""La ocupacion de sala (grilla de Admision Escolar y wizard) usa la capacidad registrada en la Oferta educativa."""
import pytest

from services import oferta_service

CURSO = {"id_establecimiento": 17, "cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A",
         "curso_etiqueta": "1° Medio A", "matriculados": 20, "en_proceso": 5}
OFERTA = {"id_establecimiento": 17, "cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1° Medio A",
          "reconocimiento_oficial": True, "rex_reconocimiento_numero": "123", "rex_reconocimiento_fecha": "2020-01-01",
          "capacidad_autorizada": 29, "cupos_ofrecidos": 29, "observaciones": None}


class Cursor:
    def execute(self, sql, params=()):
        pass

    def fetchone(self):
        return (310, 1, "A")

    def close(self):
        pass


class Conexion:
    def cursor(self):
        return Cursor()

    def close(self):
        pass


@pytest.fixture
def base(monkeypatch):
    monkeypatch.setattr(oferta_service, "get_db_connection", lambda: Conexion())
    monkeypatch.setattr(oferta_service, "existe_tabla", lambda cur, tabla: True)


def con(monkeypatch, cursos, ofertas):
    monkeypatch.setattr(oferta_service, "_leer", lambda cur, anio, id_est: (cursos, ofertas))
    return oferta_service.estado_curso_destino(17, 2027, "1° medio A")


def test_usa_la_capacidad_autorizada_registrada_no_el_45(base, monkeypatch):
    r = con(monkeypatch, [CURSO], [OFERTA])
    assert r["capacidad"] == 29 and r["capacidad_registrada"] is True and r["curso_encontrado"] is True
    assert r["matriculados"] == 20 and r["en_proceso"] == 5 and r["vacantes"] == 9


def test_sin_capacidad_registrada_lo_indica_para_mostrar_el_valor_referencial(base, monkeypatch):
    r = con(monkeypatch, [CURSO], [])
    assert r["capacidad"] is None and r["capacidad_registrada"] is False and r["curso_encontrado"] is True
    assert r["matriculados"] == 20 and r["en_proceso"] == 5


def test_aviso_del_wizard_suma_matriculados_y_en_proceso(base, monkeypatch):
    lleno = {**CURSO, "matriculados": 26, "en_proceso": 4}
    r = con(monkeypatch, [lleno], [OFERTA])
    assert r["estado"] == "ok"  # el semaforo cuenta solo matriculados\n    assert any(a["nivel"] == "rojo" for a in r["avisos"])


def test_curso_inexistente_no_inventa_capacidad(base, monkeypatch):
    r = con(monkeypatch, [], [])
    assert r["capacidad"] is None and r["capacidad_registrada"] is False and r["curso_encontrado"] is False


def test_sin_migracion_degrada_sin_romper(monkeypatch):
    monkeypatch.setattr(oferta_service, "get_db_connection", lambda: Conexion())
    monkeypatch.setattr(oferta_service, "existe_tabla", lambda cur, tabla: False)
    r = oferta_service.estado_curso_destino(17, 2027, "1° Medio A")
    assert r["no_disponible"] is True and r["capacidad_registrada"] is False
