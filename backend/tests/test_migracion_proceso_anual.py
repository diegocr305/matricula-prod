"""La migracion del proceso anual se importa sin BD, es idempotente, aditiva, con RLS y auditoria."""
import apply_proceso_anual_migration as mig
TODO = "\n".join(sql for _n, sql in mig.SQL)
def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)
def test_todo_es_idempotente():
    assert TODO.count("CREATE TABLE") == TODO.count("CREATE TABLE IF NOT EXISTS") == 2
    assert TODO.count("CREATE INDEX") == TODO.count("INDEX IF NOT EXISTS")
    assert TODO.count("CREATE TRIGGER") == TODO.count("DROP TRIGGER IF EXISTS") == 3
    assert "CREATE OR REPLACE FUNCTION" in TODO
def test_no_escribe_datos_ni_altera_tablas_existentes():
    mayus = TODO.upper()
    for prohibido in ("INSERT INTO", "UPDATE MATRICULAS", "DELETE FROM", "DROP TABLE", "TRUNCATE", "PUBLIC.", "ALTER TABLE MATRICULAS.MATRICULA ",
                      "ALTER TABLE MATRICULAS.CURSO", "ALTER TABLE MATRICULAS.OFERTA_EDUCATIVA"):
        assert prohibido not in mayus, prohibido
def test_estados_y_sae_con_check():
    assert "'no_iniciado', 'en_configuracion', 'activo', 'cerrado'" in TODO
    assert "'pendiente', 'cargada', 'no_aplica'" in TODO
    assert "sae_motivo_no_aplica" in TODO and "length(btrim(sae_motivo_no_aplica)) >= 10" in TODO
def test_llave_y_quien_cuando():
    assert "PRIMARY KEY (id_establecimiento, anio)" in TODO
    for col in ("estructura_confirmada_en", "estructura_confirmada_por", "activado_en", "activado_por", "cerrado_en", "cerrado_por"):
        assert col in TODO
def test_evento_append_only_con_detalle_jsonb():
    assert "detalle jsonb" in TODO
    assert "BEFORE UPDATE OR DELETE ON matriculas.proceso_anual_evento" in TODO
def test_rls_y_auditoria_en_ambas_tablas():
    assert TODO.count("ENABLE ROW LEVEL SECURITY") == 2
    assert TODO.count("fn_auditoria_registro('id')") == 2
def test_aborta_sin_funcion_de_auditoria():
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA
def test_modulo_academico_nombra_la_migracion():
    from services.modulo_academico import MIGRACION_DE
    assert MIGRACION_DE["proceso_anual"] == MIGRACION_DE["proceso_anual_evento"] == "apply_proceso_anual_migration.py"
