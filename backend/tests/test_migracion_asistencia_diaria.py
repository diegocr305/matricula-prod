"""Migración de asistencia diaria: importable sin BD, idempotente, aditiva."""
import apply_asistencia_diaria_migration as mig


def test_sql_idempotente_con_unicidad_y_auditoria():
    todo = "\n".join(sql for _n, sql in mig.SQL)
    assert "CREATE TABLE IF NOT EXISTS matriculas.asistencia_diaria " in todo
    assert "CREATE TABLE IF NOT EXISTS matriculas.asistencia_diaria_curso" in todo
    assert "UNIQUE (id_curso, fecha, id_bloque, id_estudiante)" in todo
    assert "CHECK (estado IN ('P', 'A'))" in todo
    assert "id_bloque smallint NOT NULL DEFAULT 0" in todo
    assert "PRIMARY KEY (id_curso, fecha, id_bloque)" in todo
    assert "(id_curso, fecha)" in todo and "(id_estudiante, fecha)" in todo
    assert "fn_auditoria_registro('id')" in todo


def test_no_toca_asistencia_mensual_ni_escribe_datos():
    todo = "\n".join(sql for _n, sql in mig.SQL).upper()
    assert "ASISTENCIA_MENSUAL" not in todo
    for prohibido in ("INSERT INTO", "UPDATE MATRICULAS", "DELETE FROM", "DROP TABLE"):
        assert prohibido not in todo


def test_dry_run_por_defecto():
    import inspect
    fuente = inspect.getsource(mig.main)
    assert '"--apply" in sys.argv' in fuente and "conn.rollback()" in fuente