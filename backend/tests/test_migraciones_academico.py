"""Las migraciones del módulo académico se importan sin BD, son idempotentes, aditivas y auditan."""
import inspect

import pytest

import apply_calendario_escolar_migration as mig_cal
import apply_estructura_academica_migration as mig_est
import apply_calificaciones_migration as mig_cal_fin
from services.modulo_academico import MIGRACION_DE

MIGRACIONES = [mig_cal, mig_est, mig_cal_fin]


def _sql(mig):
    return "\n".join(sql for _n, sql in mig.SQL)


@pytest.mark.parametrize("mig", MIGRACIONES)
def test_importar_no_ejecuta_main_ni_conecta(mig):
    assert callable(mig.main)


@pytest.mark.parametrize("mig", MIGRACIONES)
def test_todo_es_idempotente(mig):
    todo = _sql(mig)
    assert todo.count("CREATE TABLE") == todo.count("CREATE TABLE IF NOT EXISTS")
    assert todo.count("CREATE INDEX") + todo.count("CREATE UNIQUE INDEX") == todo.count("INDEX IF NOT EXISTS")
    assert todo.count("CREATE TRIGGER") == todo.count("DROP TRIGGER IF EXISTS")


@pytest.mark.parametrize("mig", MIGRACIONES)
def test_no_escribe_datos_ni_toca_otras_tablas(mig):
    todo = _sql(mig).upper()
    for prohibido in ("INSERT INTO", "UPDATE MATRICULAS", "DELETE FROM", "DROP TABLE", "TRUNCATE", "ALTER TABLE MATRICULAS.MATRICULA ",
                      "PUBLIC."):
        assert prohibido not in todo, prohibido
    # Todo lo creado vive en el schema matriculas
    assert "CREATE TABLE IF NOT EXISTS matriculas." in _sql(mig)
    for linea in _sql(mig).splitlines():
        if linea.startswith("CREATE TABLE"):
            assert "matriculas." in linea


@pytest.mark.parametrize("mig", MIGRACIONES)
def test_dry_run_es_el_valor_por_defecto_y_aborta_sin_auditoria(mig):
    fuente = inspect.getsource(mig.main)
    assert '"--apply" in sys.argv' in fuente
    assert "conn.rollback()" in fuente and "conn.commit()" in fuente
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA
    assert "sys.exit(1)" in fuente


def test_calendario_tablas_y_reglas():
    todo = _sql(mig_cal)
    for tabla in ("calendario_periodo", "calendario_dia_especial", "colegio_regimen", "calendario_modificacion"):
        assert f"CREATE TABLE IF NOT EXISTS matriculas.{tabla}" in todo
    assert "PRIMARY KEY (id_establecimiento, anio)" in todo
    assert "btrim(rex_numero) <> ''" in todo and "rex_numero varchar(40) NOT NULL" in todo  # la REX es obligatoria
    assert "'semestral', 'trimestral'" in todo
    assert "cambio_actividad_con_asistencia" in todo
    assert "fn_auditoria_registro('id_establecimiento')" in todo and "fn_auditoria_registro('id')" in todo
    assert todo.count("ENABLE ROW LEVEL SECURITY") == 4


def test_estructura_tablas_y_reglas():
    todo = _sql(mig_est)
    for tabla in ("curso", "asignatura", "plan_estudios", "plan_asignatura", "curso_asignatura"):
        assert f"CREATE TABLE IF NOT EXISTS matriculas.{tabla}" in todo
    assert "curso_textos text[]" in todo
    assert "jornada IS NULL OR jornada BETWEEN 1 AND 4" in todo
    assert "UNIQUE (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra)" in todo
    assert "fn_auditoria_registro('id_curso')" in todo
    assert todo.count("ENABLE ROW LEVEL SECURITY") == 5


def test_cada_tabla_tolerada_apunta_a_su_migracion():
    # el 503 nombra el script correcto para las tablas creadas por estas dos migraciones
    for mig, archivo in ((mig_cal, "apply_calendario_escolar_migration.py"), (mig_est, "apply_estructura_academica_migration.py")):
        for tabla, script in MIGRACION_DE.items():
            if f"CREATE TABLE IF NOT EXISTS matriculas.{tabla} " in _sql(mig):
                assert script == archivo, tabla
