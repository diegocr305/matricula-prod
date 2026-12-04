"""La migracion de anulacion de matricula se importa sin BD, es idempotente y aditiva, con RLS y auditoria."""
import apply_anulacion_matricula_migration as mig

TODO = "\n".join(sql for _n, sql in mig.SQL)


def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)


def test_idempotente_y_aditiva():
    assert TODO.count("CREATE TABLE") == TODO.count("CREATE TABLE IF NOT EXISTS") == 2
    assert TODO.count("CREATE INDEX") + TODO.count("CREATE UNIQUE INDEX") == TODO.count("INDEX IF NOT EXISTS")
    assert TODO.count("ADD COLUMN") == TODO.count("ADD COLUMN IF NOT EXISTS") == 4
    mayus = TODO.upper()
    for prohibido in ("INSERT INTO", "DELETE FROM", "DROP TABLE", "TRUNCATE", "PUBLIC."):
        assert prohibido not in mayus, prohibido


def test_rls_y_auditoria_en_las_tablas_nuevas():
    assert TODO.count("ENABLE ROW LEVEL SECURITY") == 2
    assert TODO.count("fn_auditoria_registro('id')") == 2


def test_una_solicitud_pendiente_por_matricula():
    assert "uq_anulacion_solicitud_pendiente" in TODO and "WHERE estado = 'pendiente'" in TODO


def test_buscar_matricula_excluye_anuladas():
    assert "IS DISTINCT FROM 'Anulada'" in mig.SQL_FUNCION_BUSCAR


def test_aborta_sin_funcion_de_auditoria():
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA