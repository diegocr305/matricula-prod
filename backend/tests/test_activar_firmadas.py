"""Pendiente Firma + estado_firma Firmada pasa a Activa (barrido) y cuenta como matriculada."""
import reglas_oferta as ro
from services import activar_firmadas_service as svc


class _Cur:
    def __init__(self, rowcount=3):
        self.sql = []
        self.rowcount = rowcount

    def execute(self, sql, params=None):
        self.sql.append(sql)

    def fetchone(self):
        return (7,)


def test_activar_es_un_update_condicional_idempotente():
    cur = _Cur(rowcount=3)
    assert svc.activar(cur) == 3
    sql = cur.sql[0]
    assert sql.startswith("UPDATE matricula SET estado = 'Activa'")
    assert "estado = 'Pendiente Firma'" in sql and "lower(COALESCE(estado_firma, '')) = 'firmada'" in sql
    assert "fecha_retiro IS NULL" in sql
    # Segunda corrida: nada que cambiar.
    assert svc.activar(_Cur(rowcount=0)) == 0


def test_contar_pendientes_usa_el_mismo_filtro():
    cur = _Cur()
    assert svc.contar_pendientes(cur) == 7
    assert "estado = 'Pendiente Firma'" in cur.sql[0] and "'firmada'" in cur.sql[0]


def test_barrer_no_lanza_ante_un_fallo_de_bd(monkeypatch):
    def falla():
        raise RuntimeError("sin BD")
    monkeypatch.setattr(svc, "get_db_connection", falla)
    assert svc.barrer() == 0


def test_firmada_pendiente_cuenta_como_matriculada_y_no_en_proceso():
    firmada = "m.estado = 'Pendiente Firma' AND lower(COALESCE(m.estado_firma, '')) = 'firmada'"
    assert firmada in ro.SQL_ES_MATRICULADO
    assert f"NOT ({firmada})" in ro.SQL_ES_EN_PROCESO
