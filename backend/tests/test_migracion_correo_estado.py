"""La migracion del correo por estado se importa sin BD, es idempotente, aditiva y no toca historico en DRY-RUN."""
import apply_correo_estado_migration as mig

TODO = "\n".join(sql for _n, sql in mig.SQL)


def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)


def test_aditiva_e_idempotente():
    assert TODO.count("ADD COLUMN") == TODO.count("ADD COLUMN IF NOT EXISTS") == 5
    assert TODO.count("CREATE INDEX") == TODO.count("INDEX IF NOT EXISTS") == 1
    mayus = TODO.upper()
    for prohibido in ("INSERT INTO", "DELETE FROM", "DROP ", "TRUNCATE", "UPDATE ", "PUBLIC."):
        assert prohibido not in mayus, prohibido


def test_columnas_e_indice_parcial():
    for col in ("correo_estado_enviado_en", "correo_estado_error", "correo_estado_intentos",
                "invitacion_firma_enviada_en", "invitacion_firma_destino"):
        assert col in TODO
    assert "estado_renovacion = 'Firmada' AND correo_estado_enviado_en IS NULL" in TODO


def test_el_historico_solo_se_marca_con_apply():
    assert "UPDATE" not in TODO.upper()
    assert "estado_renovacion = 'Firmada'" in mig.SQL_MARCAR_HISTORICO
    assert "correo_estado_enviado_en = now()" in mig.SQL_MARCAR_HISTORICO
