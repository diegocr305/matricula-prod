"""La migracion de oferta educativa se importa sin BD, es idempotente, aditiva y audita."""
import apply_oferta_educativa_migration as mig

TODO = "\n".join(sql for _n, sql in mig.SQL)


def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)


def test_todo_es_idempotente():
    assert TODO.count("CREATE TABLE") == TODO.count("CREATE TABLE IF NOT EXISTS") == 1
    assert TODO.count("CREATE INDEX") == TODO.count("INDEX IF NOT EXISTS")
    assert TODO.count("CREATE TRIGGER") == TODO.count("DROP TRIGGER IF EXISTS") == 1


def test_no_escribe_datos_ni_toca_otras_tablas():
    mayus = TODO.upper()
    for prohibido in ("INSERT INTO", "UPDATE MATRICULAS", "DELETE FROM", "DROP TABLE", "TRUNCATE", "PUBLIC.",
                      "ALTER TABLE MATRICULAS.MATRICULA ", "ALTER TABLE MATRICULAS.CURSO"):
        assert prohibido not in mayus, prohibido


def test_llave_natural_sin_fk_a_curso():
    assert "UNIQUE (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra)" in TODO
    assert "REFERENCES matriculas.curso" not in TODO
    assert "letra varchar(5) NOT NULL DEFAULT ''" in TODO


def test_reglas_de_datos():
    assert "reconocimiento_oficial boolean," in TODO  # NULL = no registrado
    assert "capacidad_autorizada >= 0" in TODO and "cupos_ofrecidos >= 0" in TODO
    assert "reconocimiento_oficial IS DISTINCT FROM true" in TODO
    assert "btrim(rex_reconocimiento_numero) <> ''" in TODO
    assert "ON DELETE CASCADE" in TODO


def test_rls_y_auditoria():
    assert "ENABLE ROW LEVEL SECURITY" in TODO
    assert "fn_auditoria_registro('id')" in TODO


def test_aborta_sin_funcion_de_auditoria():
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA
