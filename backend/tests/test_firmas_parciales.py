from datetime import date

from services import activar_firmadas_service as svc


class Cur:
    def __init__(self, ids):
        self.ids = ids
        self.sqls = []

    def execute(self, sql, args=None):
        self.sqls.append(sql)

    def fetchall(self):
        return [(i,) for i in self.ids]


def test_revision_corre_una_vez_por_dia(monkeypatch):
    monkeypatch.setattr(svc, "_ultima_revision", None)
    avisos = []
    monkeypatch.setattr(svc, "_avisar_ti", lambda cur, ids: avisos.append(ids))
    cur = Cur([101, 102])
    assert svc.revisar_parciales_diario(cur, hoy=date(2026, 12, 10)) == [101, 102]
    assert svc.revisar_parciales_diario(cur, hoy=date(2026, 12, 10)) == []
    assert avisos == [[101, 102]]


def test_sin_parciales_no_avisa(monkeypatch):
    monkeypatch.setattr(svc, "_ultima_revision", None)
    avisos = []
    monkeypatch.setattr(svc, "_avisar_ti", lambda cur, ids: avisos.append(ids))
    assert svc.revisar_parciales_diario(Cur([]), hoy=date(2026, 12, 11)) == []
    assert avisos == []


def test_la_consulta_excluye_anuladas():
    assert "m.estado <> 'Anulada'" in svc.SQL_FIRMAS_PARCIALES
    assert "f.estado = 'firmado'" in svc.SQL_FIRMAS_PARCIALES
