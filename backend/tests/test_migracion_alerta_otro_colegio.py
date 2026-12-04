"""La migración de alertas de otro colegio se importa sin BD, es idempotente y aditiva, con RLS y auditoría."""
import apply_alerta_otro_colegio_migration as mig

TODO = "\n".join(sql for _n, sql in mig.SQL)


def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)


def test_idempotente_y_aditiva():
    assert TODO.count("CREATE TABLE") == TODO.count("CREATE TABLE IF NOT EXISTS") == 1
    assert TODO.count("CREATE INDEX") + TODO.count("CREATE UNIQUE INDEX") == TODO.count("INDEX IF NOT EXISTS")
    mayus = TODO.upper()
    for prohibido in ("INSERT INTO", "DELETE FROM", "DROP TABLE", "TRUNCATE", "PUBLIC."):
        assert prohibido not in mayus, prohibido


def test_rls_auditoria_y_unicidad():
    assert "ENABLE ROW LEVEL SECURITY" in TODO
    assert "fn_auditoria_registro('id')" in TODO
    assert "uq_alerta_otro_colegio_par" in TODO and "(id_matricula_origen, id_matricula_destino)" in TODO
    assert "'abierta','informativa','resuelta'" in TODO


def test_aborta_sin_auditoria_ni_avisos():
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA
    assert "aviso_usuario" in mig.SQL_EXISTE_AVISO
