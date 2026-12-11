"""Bloqueo de sobrecupo en servidor (steering 23), exclusion de retirados/trasladados/anulados del correo automatico
de matricula Firmada (steering 26) y tope de destinatarios del envio manual de certificados (steering 25).
BD y SMTP simulados: no se escribe nada."""
import pytest
from fastapi import HTTPException
import reglas_certificado_regular as regla_cert
import reglas_correo_estado as reglas_correo
import reglas_oferta
import roles
from services import certificado_regular_service as cert_svc
from services import correo_estado_service as correo_svc
from services import oferta_service


class CursorFalso:
    def __init__(self, filas=None, rowcount=0):
        self.sql = []
        self.filas = filas or []
        self.rowcount = rowcount

    def execute(self, sql, params=None):
        self.sql.append(sql)

    def fetchall(self):
        return self.filas

    def fetchone(self):
        return None


def _estado(capacidad, matriculados, en_proceso):
    return {"capacidad": capacidad, "matriculados": matriculados, "en_proceso": en_proceso}


# ------------------------------------------------------------------ reglas puras de sobrecupo
def test_bloquea_sobrecupo_cuenta_matriculados_mas_en_proceso():
    assert reglas_oferta.bloquea_sobrecupo(30, 28, 2) is True     # 30 de 30: otro lo deja en 31
    assert reglas_oferta.bloquea_sobrecupo(30, 29, 0) is False    # queda justo en 30
    assert reglas_oferta.bloquea_sobrecupo(30, 31, 0) is True
    assert reglas_oferta.bloquea_sobrecupo(30, 25, 5) is True


def test_sin_capacidad_registrada_no_bloquea_y_ya_cuenta_no_suma():
    assert reglas_oferta.bloquea_sobrecupo(None, 99, 99) is False
    assert reglas_oferta.bloquea_sobrecupo(30, 30, 0, ya_cuenta=True) is False


def test_mensaje_sobrecupo_indica_sin_vacantes_y_director():
    msg = reglas_oferta.mensaje_sobrecupo("1° Medio A", 30, 30)
    assert "no tiene vacantes" in msg and "Director/a" in msg


@pytest.mark.parametrize("rol,esperado", [
    ("Colegio", True), ("COLEGIO", True), ("Director", True), ("admin_slep", True),
    ("Matriculador", False), ("Docente_Jefe", False), ("Visualizador_Colegio", False),
    ("UATP", False), (None, False),
])
def test_permiso_matricular_sobre_capacidad(rol, esperado):
    assert roles.puede_matricular_sobre_capacidad(rol) is esperado


# ------------------------------------------------------------------ exigir_vacante_curso por rol
@pytest.mark.parametrize("rol", ["Matriculador", "Docente_Jefe", "matriculador"])
def test_matriculador_y_docente_jefe_reciben_409_en_curso_lleno(monkeypatch, rol):
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", lambda *a, **k: _estado(30, 30, 2))  # matriculados reales = cupos
    with pytest.raises(HTTPException) as exc:
        oferta_service.exigir_vacante_curso(CursorFalso(), {"rol": rol}, 17, 2027, "1° Medio A")
    assert exc.value.status_code == 409
    assert "no tiene vacantes" in exc.value.detail and "Director/a" in exc.value.detail


@pytest.mark.parametrize("rol", ["Colegio", "admin_slep"])
def test_director_y_ti_pueden_matricular_sobre_capacidad(monkeypatch, rol):
    def _no_debe_leer(*a, **k):
        raise AssertionError("no hace falta consultar la oferta")
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", _no_debe_leer)
    oferta_service.exigir_vacante_curso(CursorFalso(), {"rol": rol}, 17, 2027, "1° Medio A")


def test_hay_vacante_sin_capacidad_o_misma_matricula_no_bloquea(monkeypatch):
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", lambda *a, **k: _estado(30, 10, 0))
    oferta_service.exigir_vacante_curso(CursorFalso(), {"rol": "Matriculador"}, 17, 2027, "1° Medio A")
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", lambda *a, **k: _estado(None, 99, 0))
    oferta_service.exigir_vacante_curso(CursorFalso(), {"rol": "Matriculador"}, 17, 2027, "1° Medio A")
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", lambda *a, **k: _estado(30, 30, 0))
    oferta_service.exigir_vacante_curso(CursorFalso(), {"rol": "Matriculador"}, 17, 2027, "1° Medio A", ya_cuenta=True)


def test_fallo_de_lectura_de_oferta_no_bloquea_y_revierte_el_savepoint(monkeypatch):
    def _falla(*a, **k):
        raise RuntimeError("tabla inexistente")
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur", _falla)
    cur = CursorFalso()
    oferta_service.exigir_vacante_curso(cur, {"rol": "Matriculador"}, 17, 2027, "1° Medio A")
    assert any("ROLLBACK TO SAVEPOINT" in s for s in cur.sql)


# ------------------------------------------------------------------ correo automatico: retirados y anulados
@pytest.mark.parametrize("estado,fecha_retiro", [
    ("Retirado", None), ("Trasladado", None), ("Anulada", None), ("Activa", "2027-05-01"),
])
def test_no_notifica_retirados_trasladados_ni_anulados(estado, fecha_retiro):
    assert reglas_correo.es_notificable(estado, fecha_retiro) is False
    assert reglas_correo.debe_enviar("Firmada", estado, None, "a@b.cl", fecha_retiro=fecha_retiro) is False


def test_activa_sin_retiro_sigue_siendo_notificable():
    assert reglas_correo.es_notificable("Activa", None) is True
    assert reglas_correo.debe_enviar("Firmada", "Activa", None, "a@b.cl") is True


def test_reclamo_del_barrido_excluye_retirados_trasladados_y_anulados():
    cur = CursorFalso(filas=[(1,)])
    assert correo_svc.reclamar_pendientes(cur, 20) == [1]
    sql = cur.sql[0]
    assert "NOT IN ('Anulada', 'Retirado', 'Trasladado')" in sql
    assert "fecha_retiro IS NULL" in sql


def test_marcar_no_notificables_deja_el_motivo_sin_marcar_como_enviado():
    cur = CursorFalso(rowcount=4)
    assert correo_svc.marcar_no_notificables(cur) == 4
    sql = cur.sql[0]
    assert "correo_estado_error" in sql and "IS DISTINCT FROM" in sql
    assert "SET correo_estado_enviado_en" not in sql  # nunca se envio: no se simula un envio
    assert "fecha_retiro IS NOT NULL" in sql


def test_barrido_marca_no_notificables_antes_de_reclamar(monkeypatch):
    llamadas = []

    class Conn:
        def cursor(self):
            return CursorFalso()

        def commit(self):
            llamadas.append("commit")

        def close(self):
            pass

    monkeypatch.setattr(correo_svc, "CORREO_ESTADO_AUTOMATICO", True)
    monkeypatch.setattr(correo_svc, "_smtp_configurado", lambda: True)
    monkeypatch.setattr(correo_svc, "get_db_connection", lambda: Conn())
    monkeypatch.setattr(correo_svc, "_columna_existe", lambda cur, col: True)
    monkeypatch.setattr(correo_svc, "marcar_no_notificables", lambda cur: llamadas.append("marcar") or 0)
    monkeypatch.setattr(correo_svc, "reclamar_pendientes", lambda cur, lote: llamadas.append("reclamar") or [])
    assert correo_svc.barrer() == 0
    assert llamadas == ["marcar", "reclamar", "commit"]


# ------------------------------------------------------------------ tope de destinatarios del certificado
def test_tope_por_defecto_es_tres():
    assert regla_cert.MAX_DESTINATARIOS_CERTIFICADO == 3
    assert regla_cert.excede_tope_destinatarios(["a@b.cl", "c@d.cl", "e@f.cl"]) is False
    assert regla_cert.excede_tope_destinatarios(["a@b.cl", "c@d.cl", "e@f.cl", "g@h.cl"]) is True


def test_normalizar_acepta_hasta_tres_destinatarios():
    r = cert_svc.normalizar_destinatarios(["a@b.cl", "c@d.cl", "e@f.cl"], "x@y.cl", automatico=False)
    assert len(r) == 3


def test_normalizar_rechaza_mas_de_tres_con_422():
    with pytest.raises(HTTPException) as exc:
        cert_svc.normalizar_destinatarios(["a@b.cl", "c@d.cl", "e@f.cl", "g@h.cl"], None, automatico=False)
    assert exc.value.status_code == 422 and "3 destinatarios" in exc.value.detail


def test_titular_agregado_por_envio_automatico_cuenta_para_el_tope():
    with pytest.raises(HTTPException) as exc:
        cert_svc.normalizar_destinatarios(["a@b.cl", "c@d.cl", "e@f.cl"], "titular@y.cl", automatico=True)
    assert exc.value.status_code == 422


def test_destinatarios_repetidos_no_cuentan_dos_veces():
    r = cert_svc.normalizar_destinatarios(["a@b.cl", "A@B.cl", "c@d.cl", "e@f.cl"], None, automatico=False)
    assert len(r) == 3
