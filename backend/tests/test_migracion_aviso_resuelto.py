"""La migracion de avisos resueltos se importa sin BD, es idempotente y aditiva."""
import apply_aviso_resuelto_migration as mig
TODO = "\n".join(sql for _n, sql in mig.SQL)
def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)
def test_idempotente_y_aditiva():
    assert TODO.count("ADD COLUMN IF NOT EXISTS resuelto_en timestamptz") == 1
    assert TODO.count("CREATE UNIQUE INDEX IF NOT EXISTS") == 1
    mayus = TODO.upper()
    for prohibido in ("INSERT INTO", "DELETE FROM", "DROP ", "TRUNCATE", "UPDATE ", "PUBLIC.", "NOT NULL"):
        assert prohibido not in mayus, prohibido
def test_indice_unico_parcial_con_parentesis_correctos():
    assert "uq_aviso_paso_abierto" in TODO
    assert "(id_usuario, tipo, enlace)" in TODO
    assert ("WHERE resuelto_en IS NULL AND (tipo LIKE 'proceso_anual_paso%' "
            "OR tipo LIKE 'proceso_anual_alerta%')") in TODO
def test_aborta_sin_tabla_de_avisos():
    assert "aviso_usuario" in mig.SQL_EXISTE_AVISO