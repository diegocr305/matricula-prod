"""La migracion de gestion documental se importa sin BD, es idempotente, aditiva, audita y protege la inmutabilidad."""
import re

import apply_gestion_documental_migration as mig

TODO = "\n".join(sql for _n, sql in mig.SQL)
TABLAS = ["documento", "documento_firmante", "documento_destinatario", "documento_acceso", "documento_evento",
          "documento_acuerdo", "documento_folio_contador", "documento_verificacion"]


def test_importar_no_ejecuta_main_ni_conecta():
    assert callable(mig.main)


def test_crea_las_ocho_tablas_idempotente():
    for t in TABLAS:
        assert f"CREATE TABLE IF NOT EXISTS matriculas.{t} (" in TODO, t
    assert TODO.count("CREATE TABLE") == TODO.count("CREATE TABLE IF NOT EXISTS") == len(TABLAS)
    assert TODO.count("CREATE INDEX") == TODO.count("INDEX IF NOT EXISTS") - TODO.count("CREATE UNIQUE INDEX IF NOT EXISTS")
    assert TODO.count("CREATE UNIQUE INDEX") == TODO.count("CREATE UNIQUE INDEX IF NOT EXISTS")
    assert TODO.count("CREATE TRIGGER") == TODO.count("DROP TRIGGER IF EXISTS")
    assert "CREATE FUNCTION" not in TODO and TODO.count("CREATE OR REPLACE FUNCTION") == 2


def test_no_escribe_datos_ni_toca_otras_tablas():
    mayus = re.sub(r"\$fn\$.*?\$fn\$", "", TODO.upper(), flags=re.S)  # el cuerpo de las funciones no escribe tablas
    for prohibido in ("INSERT INTO", "UPDATE MATRICULAS", "DELETE FROM", "DROP TABLE", "TRUNCATE", "PUBLIC.",
                      "ALTER TABLE MATRICULAS.MATRICULA ", "ALTER TABLE MATRICULAS.ESTUDIANTE", "ALTER TABLE MATRICULAS.USUARIO"):
        assert prohibido not in mayus, prohibido
    for sentencia in re.findall(r"ALTER TABLE (\S+)", TODO):
        assert sentencia.split(".")[-1] in TABLAS, sentencia


def test_solo_referencia_establecimiento_usuario_y_estudiante():
    refs = set(re.findall(r"REFERENCES matriculas\.(\w+)", TODO))
    assert refs <= set(TABLAS) | {"establecimiento", "usuario", "estudiante"}


def test_estados_y_reglas_de_datos():
    assert "CHECK (estado IN ('borrador','en_firma','firmado','rechazado','anulado'))" in TODO
    assert "estado NOT IN ('en_firma','firmado') OR folio_texto IS NOT NULL" in TODO
    assert "CHECK (via IS NULL OR via IN ('mineduc','totp_rgm'))" in TODO
    assert "UNIQUE (id_documento, id_usuario)" in TODO  # un firmante por documento
    assert "CHECK ((id_usuario IS NULL) <> (rol IS NULL))" in TODO  # acceso a usuario o a rol, no ambos
    assert "id_usuario IS NOT NULL OR correo IS NOT NULL" in TODO
    assert "codigo_verificacion varchar(20) UNIQUE" in TODO
    assert "codigo varchar(20) PRIMARY KEY" in TODO
    assert "PRIMARY KEY (id_establecimiento, anio, tipo)" in TODO  # contador atomico por colegio/anio/tipo
    for tipo in ("acta_entrevista_apoderado", "acta_consejo_profesores", "acta_reunion_apoderados", "acta_consejo_escolar",
                 "acta_compromiso", "memorandum"):
        assert f"'{tipo}'" in TODO
    assert "id_estudiante integer REFERENCES matriculas.estudiante(id_estudiante)," in TODO  # reservado para el expediente V2


def test_folio_unico_por_colegio_anio_tipo_y_global():
    assert "uq_documento_folio_texto ON matriculas.documento (folio_texto) WHERE folio_texto IS NOT NULL" in TODO
    assert "(id_establecimiento, anio, tipo, folio_numero)" in TODO and "NOT es_adenda" in TODO
    assert "uq_documento_adenda" in TODO


def test_trigger_de_inmutabilidad():
    assert "fn_documento_inmutable" in TODO and "trg_documento_inmutable" in TODO
    assert "BEFORE UPDATE OR DELETE ON matriculas.documento\n" in TODO
    cuerpo = TODO[TODO.index("fn_documento_inmutable() RETURNS"):TODO.index("trg_documento_inmutable")]
    assert "OLD.estado IN ('firmado','anulado')" in cuerpo
    for campo in ("contenido", "huella_contenido", "huella_pdf", "ruta_pdf", "folio_numero", "folio_texto", "tipo", "id_establecimiento",
                  "id_redactor", "codigo_verificacion", "sensible"):
        assert f"NEW.{campo} IS DISTINCT FROM OLD.{campo}" in cuerpo, campo
    assert "TG_OP = 'DELETE'" in cuerpo and "OLD.folio_texto IS NOT NULL" in cuerpo  # no se borra un documento con folio
    assert "Un documento anulado no se reabre" in cuerpo and "solo puede anularse" in cuerpo


def test_bitacora_append_only():
    assert "fn_documento_evento_append_only" in TODO and "trg_documento_evento_append_only" in TODO
    assert "BEFORE UPDATE OR DELETE ON matriculas.documento_evento" in TODO
    assert "pg_trigger_depth() > 1" in TODO  # el borrado en cascada de un borrador sin folio sigue permitido


def test_rls_en_todas_y_auditoria_en_las_tablas_con_datos():
    assert TODO.count("ENABLE ROW LEVEL SECURITY") == len(TABLAS)
    for t in TABLAS:
        assert f"ALTER TABLE matriculas.{t} ENABLE ROW LEVEL SECURITY" in TODO, t
    for t, pk in (("documento", "id"), ("documento_firmante", "id"), ("documento_destinatario", "id"), ("documento_acceso", "id"),
                  ("documento_acuerdo", "id"), ("documento_verificacion", "codigo")):
        assert re.search(rf"ON matriculas\.{t}\n\s+FOR EACH ROW EXECUTE FUNCTION matriculas\.fn_auditoria_registro\('{pk}'(, 'ocultar')?\)", TODO), t


def test_aborta_sin_funcion_de_auditoria():
    assert "fn_auditoria_registro" in mig.SQL_EXISTE_FN_AUDITORIA


def test_modulo_nombra_su_migracion():
    from services import documento_repo
    assert documento_repo.MIGRACION == "apply_gestion_documental_migration.py"
    assert set(documento_repo.TABLAS) == set(TABLAS)


def test_auditoria_oculta_los_valores_de_documentos_y_destinatarios():
    # documento.contenido (actas sensibles) y correos de destinatarios no se copian a auditoria_registro.
    for tabla in ("documento", "documento_destinatario", "documento_acuerdo"):
        assert (f"ON matriculas.{tabla}\n    FOR EACH ROW EXECUTE FUNCTION matriculas.fn_auditoria_registro('id', 'ocultar');") in TODO, tabla