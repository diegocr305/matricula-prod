"""La migracion de suspensiones se importa sin BD, es idempotente, aditiva y audita."""
import inspect

import apply_suspension_clases_migration as mig

TODO = "\n".join(sql for _n, sql in mig.SQL)


def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)


def test_todo_es_idempotente():
    assert TODO.count("CREATE TABLE") == TODO.count("CREATE TABLE IF NOT EXISTS") == 2
    assert TODO.count("CREATE INDEX") + TODO.count("CREATE UNIQUE INDEX") == TODO.count("INDEX IF NOT EXISTS")
    assert TODO.count("CREATE TRIGGER") == TODO.count("DROP TRIGGER IF EXISTS") == 2


def test_no_escribe_datos_ni_toca_otras_tablas():
    mayus = TODO.upper()
    for prohibido in ("INSERT INTO", "UPDATE MATRICULAS", "DELETE FROM", "DROP TABLE", "TRUNCATE", "PUBLIC.",
                      "ALTER TABLE MATRICULAS.MATRICULA ", "ALTER TABLE MATRICULAS.CALENDARIO_MODIFICACION"):
        assert prohibido not in mayus, prohibido
    for linea in TODO.splitlines():
        if linea.startswith("CREATE TABLE"):
            assert "matriculas." in linea


def test_estados_y_reglas():
    assert "CHECK (estado IN ('en_tramite', 'autorizada', 'rechazada'))" in TODO
    assert "DEFAULT 'en_tramite'" in TODO
    assert "estado <> 'autorizada' OR (rex_numero IS NOT NULL AND btrim(rex_numero) <> '')" in TODO
    assert "btrim(motivo) <> ''" in TODO and "btrim(oficio_numero) <> ''" in TODO
    assert "oficio_fecha date NOT NULL" in TODO


def test_unico_parcial_por_alcance_excluye_rechazadas():
    assert "CREATE UNIQUE INDEX IF NOT EXISTS uq_calendario_suspension_alcance" in TODO
    assert "COALESCE(cod_tipo_ensenanza, -1)" in TODO and "COALESCE(cod_grado, -1)" in TODO and "COALESCE(letra, '')" in TODO
    assert "WHERE estado <> 'rechazada'" in TODO


def test_recuperacion_cascada_y_unica():
    assert "REFERENCES matriculas.calendario_suspension(id) ON DELETE CASCADE" in TODO
    assert "UNIQUE (id_suspension, fecha_recuperacion)" in TODO
    assert "realizada boolean NOT NULL DEFAULT false" in TODO


def test_rls_y_auditoria_en_ambas_tablas():
    assert TODO.count("ENABLE ROW LEVEL SECURITY") == 2
    for tabla in ("calendario_suspension", "calendario_suspension_recuperacion"):
        assert f"CREATE TRIGGER trg_auditoria_registro AFTER INSERT OR UPDATE OR DELETE ON matriculas.{tabla}" in TODO
    assert TODO.count("fn_auditoria_registro('id')") == 2


def test_dry_run_por_defecto_y_aborta_sin_auditoria():
    fuente = inspect.getsource(mig.main)
    assert '"--apply" in sys.argv' in fuente
    assert "conn.rollback()" in fuente and "conn.commit()" in fuente
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA
    assert "sys.exit(1)" in fuente
