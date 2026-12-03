"""Migración de firma docente: importable sin BD, idempotente, aditiva."""
import apply_firma_docente_migration as mig


def _todo():
    return "\n".join(sql for _n, sql in mig.SQL)


def test_tablas_idempotentes_e_indice_unico_parcial():
    todo = _todo()
    for t in ("firma_docente_perfil", "firma_asistencia", "firma_verificacion_log"):
        assert f"CREATE TABLE IF NOT EXISTS matriculas.{t}" in todo
    assert "CREATE UNIQUE INDEX IF NOT EXISTS" in todo and "WHERE estado = 'vigente'" in todo
    assert "(id_curso, fecha, id_bloque)" in todo
    assert "CHECK (via IN ('mineduc', 'totp_rgm'))" in todo
    assert "CHECK (estado IN ('vigente', 'reemplazada'))" in todo
    assert todo.count("ENABLE ROW LEVEL SECURITY") == 3


def test_auditoria_oculta_valores_del_perfil():
    todo = _todo()
    assert "fn_auditoria_registro('id')" in todo
    assert "fn_auditoria_registro('id_usuario', 'ocultar')" in todo


def test_no_escribe_datos():
    todo = _todo().upper()
    for prohibido in ("INSERT INTO", "DELETE FROM", "DROP TABLE", "UPDATE MATRICULAS"):
        assert prohibido not in todo


def test_dry_run_por_defecto_y_exige_auditoria():
    import inspect
    fuente = inspect.getsource(mig.main)
    assert '"--apply" in sys.argv' in fuente and "conn.rollback()" in fuente
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA


def test_tablas_registradas_para_tolerancia():
    from services.modulo_academico import MIGRACION_DE
    for t in ("firma_docente_perfil", "firma_asistencia", "firma_verificacion_log"):
        assert MIGRACION_DE[t] == "apply_firma_docente_migration.py"