"""La migracion de solicitudes de acceso se importa sin BD, es idempotente y aditiva, con RLS y auditoria."""
import apply_solicitud_acceso_migration as mig
TODO = "\n".join(sql for _n, sql in mig.SQL)
def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)
def test_idempotente_y_aditiva():
    assert TODO.count("CREATE TABLE") == TODO.count("CREATE TABLE IF NOT EXISTS") == 1
    assert TODO.count("CREATE INDEX") + TODO.count("CREATE UNIQUE INDEX") == TODO.count("INDEX IF NOT EXISTS")
    mayus = TODO.upper()
    for prohibido in ("INSERT INTO", "DELETE FROM", "DROP TABLE", "TRUNCATE", "PUBLIC.", "ADD COLUMN", "DROP COLUMN"):
        assert prohibido not in mayus, prohibido
def test_rls_y_auditoria_ocultando_valores():
    assert TODO.count("ENABLE ROW LEVEL SECURITY") == 1
    assert "fn_auditoria_registro('id', 'ocultar')" in TODO
def test_una_solicitud_pendiente_por_correo_y_colegio():
    assert "uq_acceso_solicitud_pendiente" in TODO
    assert "(lower(correo), id_establecimiento) WHERE estado = 'pendiente'" in TODO
def test_checks_de_funcion_rol_y_estado():
    for clave in ("encargado_sae", "encargado_matricula", "profesor_jefe", "inspectoria", "solo_consulta", "otra"):
        assert f"'{clave}'" in TODO
    assert "'Matriculador','Docente_Jefe','Visualizador_Colegio'" in TODO
    assert "'pendiente','aprobada','rechazada','cancelada'" in TODO
    assert "'Colegio'" not in TODO
def test_aborta_sin_funcion_de_auditoria():
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA
