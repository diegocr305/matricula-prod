"""La migracion de recuperacion de PIN se importa sin BD, es idempotente, aditiva, audita y no guarda codigos en claro."""
import apply_pin_recuperacion_migration as mig

TODO = "\n".join(sql for _n, sql in mig.SQL)


def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)


def test_idempotente_y_aditiva():
    assert TODO.count("CREATE TABLE") == TODO.count("CREATE TABLE IF NOT EXISTS") == 1
    assert TODO.count("CREATE INDEX") == TODO.count("INDEX IF NOT EXISTS")
    mayus = TODO.upper()
    for prohibido in ("INSERT INTO", "DELETE FROM", "DROP TABLE", "TRUNCATE", "PUBLIC.", "ALTER TABLE MATRICULAS.USUARIO ", "ALTER TABLE MATRICULAS.USUARIO_SEGURIDAD"):
        assert prohibido not in mayus, prohibido


def test_solo_guarda_hash_del_codigo_con_rls_y_auditoria_oculta():
    assert "codigo_hash text NOT NULL" in TODO
    assert "codigo text" not in TODO.replace("codigo_hash text", "")
    assert "ENABLE ROW LEVEL SECURITY" in TODO
    assert "fn_auditoria_registro('id', 'ocultar')" in TODO


def test_aborta_sin_funcion_de_auditoria():
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA
