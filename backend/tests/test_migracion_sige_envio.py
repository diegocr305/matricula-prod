"""Migración de la bitácora SIGE: importable sin BD, idempotente, aditiva, sin secretos."""
import inspect

import apply_sige_envio_migration as mig


def _sql():
    return "\n".join(sql for _n, sql in mig.SQL)


def test_sql_idempotente_con_indices_rls_y_auditoria():
    todo = _sql()
    assert "CREATE TABLE IF NOT EXISTS matriculas.sige_envio" in todo
    assert "idx_sige_envio_establecimiento_fecha" in todo and "(id_establecimiento, fecha)" in todo
    assert "(codigo_envio)" in todo
    assert "ENABLE ROW LEVEL SECURITY" in todo
    assert "fn_auditoria_registro('id')" in todo
    for columna in ("operacion", "rbd", "codigo_respuesta", "codigo_envio", "estado_reporte", "mensaje", "id_usuario"):
        assert columna in todo


def test_no_guarda_credenciales_ni_semillas_ni_escribe_datos():
    todo = _sql().lower()
    for prohibido in ("semilla", "token", "password", "secret", "convenio"):
        assert prohibido not in todo
    for prohibido in ("INSERT INTO", "UPDATE MATRICULAS", "DELETE FROM", "DROP TABLE"):
        assert prohibido not in _sql().upper()


def test_dry_run_por_defecto():
    fuente = inspect.getsource(mig.main)
    assert '"--apply" in sys.argv' in fuente and "conn.rollback()" in fuente
