"""La migración de acceso_curso se puede importar sin tocar la BD y es idempotente."""
import apply_acceso_curso_migration as mig


def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)


def test_sql_es_idempotente_y_audita():
    todo = "\n".join(sql for _n, sql in mig.SQL)
    assert "CREATE TABLE IF NOT EXISTS matriculas.acceso_curso" in todo
    assert "CREATE INDEX IF NOT EXISTS" in todo
    assert todo.count("DROP TRIGGER IF EXISTS trg_auditoria_registro") == 3
    assert "fn_auditoria_registro('id_acceso_curso')" in todo
    assert "fn_auditoria_registro('id')" in todo
    assert "fn_auditoria_registro('id_usuario', 'ocultar')" in todo
    assert "ON DELETE CASCADE" in todo
    assert "UNIQUE (id_acceso, anio_escolar, curso_clave)" in todo


def test_no_escribe_datos():
    todo = "\n".join(sql for _n, sql in mig.SQL).upper()
    for prohibido in ("INSERT INTO", "UPDATE MATRICULAS", "DELETE FROM"):
        assert prohibido not in todo


def test_dry_run_es_el_valor_por_defecto():
    import inspect
    fuente = inspect.getsource(mig.main)
    assert '"--apply" in sys.argv' in fuente
    assert "conn.rollback()" in fuente


def test_check_de_rol_admite_los_roles_nuevos():
    assert not mig.definicion_admite_roles("CHECK (rol IN ('admin_slep','Colegio'))")
    assert mig.definicion_admite_roles("CHECK (rol IN ('UATP','Docente_Jefe'))")
    sql = mig.sql_check_rol("usuario")
    assert "'uatp'" in sql and "'docente_jefe'" in sql and "NOT VALID" in sql
