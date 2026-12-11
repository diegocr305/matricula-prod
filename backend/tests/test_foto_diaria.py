"""Foto diaria: fila desde el monitoreo, UPSERT idempotente, sin tabla y reconstruccion. Cursores simulados, sin BD."""
from datetime import date

from services import foto_diaria_service as fds
from services import proyeccion_service

FILA = {"id_establecimiento": 17, "estado": "activo", "proyectados": 100, "matriculados": 999, "matriculados_proyeccion": 40,
        "por_confirmar": 30, "pendientes_firma": 10, "firmadas_clave_unica": 6, "firmadas_papel": 4, "nuevos_sae_pendientes": 12,
        "capacidad_total": 120}


class Cur:
    def __init__(self, existe=True, filas=None):
        self.ejecutadas, self.existe, self.filas = [], existe, filas or []

    def execute(self, sql, params=None):
        self.ejecutadas.append((sql, params))

    def fetchall(self):
        return self.filas

    def fetchone(self):
        return (1,) if self.existe else (None,)

    def close(self):
        pass


def _con_tabla(monkeypatch, existe=True):
    monkeypatch.setattr(fds, "tabla_existe", lambda cur: existe)


def test_fila_desde_monitoreo_usa_matriculados_proyeccion():
    f = fds.fila_desde_monitoreo(FILA, date(2026, 12, 11), 2027)
    assert f["matriculados"] == 40 and f["firmadas_cu"] == 6 and f["firmadas_papel"] == 4
    assert f["nuevos_sae_sin_matricular"] == 12 and f["capacidad"] == 120 and f["estado_proceso"] == "activo"
    assert f["fecha"] == date(2026, 12, 11) and f["anio"] == 2027


def test_capturar_dos_veces_emite_upsert(monkeypatch):
    _con_tabla(monkeypatch)
    monkeypatch.setattr(proyeccion_service, "monitoreo_slep", lambda anio, id_establecimiento=None, usar_cache=True: {"colegios": [FILA]})
    cur = Cur()
    r1 = fds.capturar(2027, date(2026, 12, 11), cur=cur)
    r2 = fds.capturar(2027, date(2026, 12, 11), cur=cur)
    assert r1["disponible"] and r1["filas"] == 1 and r1["totales"]["matriculados"] == 40 and r2["filas"] == 1
    assert len(cur.ejecutadas) == 2
    for sql, params in cur.ejecutadas:
        assert "ON CONFLICT (fecha, anio, id_establecimiento) DO UPDATE" in sql
    assert cur.ejecutadas[0][1] == cur.ejecutadas[1][1]  # misma llave: la BD deja una sola fila


def test_sin_tabla_no_falla(monkeypatch):
    _con_tabla(monkeypatch, existe=False)
    assert fds.capturar(2027, cur=Cur(existe=False)) == {"disponible": False}
    assert fds.reconstruir(Cur(existe=False), 2027) == {"disponible": False}

    class Conn:
        def cursor(self):
            return Cur(existe=False)

        def close(self):
            pass
    monkeypatch.setattr(fds, "get_db_connection", lambda: Conn())
    assert fds.serie(2027) == []


def test_acumular_dias():
    r = fds.acumular_dias(date(2026, 12, 1), date(2026, 12, 3), {date(2026, 11, 30): 2, date(2026, 12, 2): 3},
                          {date(2026, 12, 3): 1}, {})
    assert r == [(date(2026, 12, 1), 2, 0, 0), (date(2026, 12, 2), 5, 0, 0), (date(2026, 12, 3), 5, 1, 0)]


def test_reconstruir_no_pisa_fotos_reales(monkeypatch):
    _con_tabla(monkeypatch)
    monkeypatch.setattr(fds, "filas_reconstruidas", lambda cur, anio, hoy=None: [
        {"fecha": date(2026, 12, 1), "anio": 2027, "id_establecimiento": 17, "matriculados": 1, "firmadas_cu": 0, "firmadas_papel": 0},
        {"fecha": date(2026, 12, 2), "anio": 2027, "id_establecimiento": 17, "matriculados": 2, "firmadas_cu": 1, "firmadas_papel": 0}])
    cur = Cur()
    r = fds.reconstruir(cur, 2027)
    assert r["filas"] == 2 and r["dias"] == 2 and r["desde"] == "2026-12-01" and r["hasta"] == "2026-12-02"
    assert all("DO NOTHING" in s and "DO UPDATE" not in s for s, _ in cur.ejecutadas)
