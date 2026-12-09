"""Educacion de adultos sin apoderado: solo RBD 12146 y 1507; el resto de los colegios exige apoderado."""
import pytest
from fastapi import HTTPException

import adultos_sin_apoderado as adultos
from services import estudiante_service as es, matricula_service as ms, pdf_ficha_firma_manual as pdf


@pytest.fixture(autouse=True)
def _sin_env(monkeypatch):
    monkeypatch.delenv("RBD_ADULTOS_SIN_APODERADO", raising=False)


# --- lista parametrizada ---------------------------------------------------------------------
def test_lista_por_defecto_solo_dos_rbd():
    assert adultos.rbd_adultos_sin_apoderado() == ("12146", "1507")
    assert adultos.es_rbd_sin_apoderado("12146") and adultos.es_rbd_sin_apoderado(1507)
    for otro in ("1520", "", None, "15070"):
        assert not adultos.es_rbd_sin_apoderado(otro)


def test_lista_se_amplia_por_entorno_sin_codigo(monkeypatch):
    monkeypatch.setenv("RBD_ADULTOS_SIN_APODERADO", "12146, 1507,999")
    assert adultos.es_rbd_sin_apoderado("999")
    assert adultos.sql_rbd_sin_apoderado() == "('12146', '1507', '999')"


def test_sql_ignora_valores_no_numericos(monkeypatch):
    monkeypatch.setenv("RBD_ADULTOS_SIN_APODERADO", "1507,x'); drop table a;--")
    assert adultos.sql_rbd_sin_apoderado() == "('1507')"


def test_endpoint_entrega_la_lista(monkeypatch):
    from routers import config_adultos
    monkeypatch.setattr(adultos, "ids_establecimiento_sin_apoderado", lambda: [17, 40])
    r = config_adultos.adultos_sin_apoderado({"rol": "Colegio"})
    assert r["rbds"] == ["12146", "1507"]
    assert r["ids_establecimiento"] == [17, 40]
    assert r["parentesco"] == adultos.PARENTESCO_ESTUDIANTE


# --- cursor simulado -------------------------------------------------------------------------
class Cur:
    def __init__(self, rbd, estudiante=None):
        self.rbd, self.sql, self.est, self.ultimo = rbd, [], estudiante, ""

    def execute(self, sql, params=None):
        self.ultimo = " ".join(sql.split())
        self.sql.append((self.ultimo, params))

    def fetchone(self):
        u = self.ultimo
        if u.startswith("SELECT rbd FROM establecimiento"):
            return (self.rbd,) if self.rbd else None
        if u.startswith("SELECT run_ipe, nombres"):
            return self.est
        if u.startswith("INSERT INTO apoderado"):
            return (77,)
        if u.startswith("INSERT INTO estudiante"):
            return (88,)
        return None

    def close(self):
        pass


class Conn:
    def __init__(self, cur):
        self._c, self.commits = cur, 0

    def cursor(self):
        return self._c

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


def _payload(**extra):
    p = {"run": "12345678-5", "nombres": "Ana", "apellido_paterno": "Soto", "apellido_materno": "Ruiz",
         "fecha_nacimiento": "1990-01-01", "sexo": "F", "domicilio": "Calle 1 10, Valparaiso",
         "calle": "Calle 1", "numero": "10", "comuna": "Valparaíso", "id_establecimiento": 5}
    p.update(extra)
    return p


def _crear(monkeypatch, rbd, payload):
    cur = Cur(rbd)
    monkeypatch.setattr(es, "get_db_connection", lambda: Conn(cur))
    return cur, es.crear_estudiante_db(payload)


@pytest.mark.parametrize("rbd", ["12146", "1507"])
def test_adulto_sin_apoderado_en_rbd_permitido(monkeypatch, rbd):
    cur, r = _crear(monkeypatch, rbd, _payload())
    assert r["id_estudiante"] == 88
    ins = [p for s, p in cur.sql if s.startswith("INSERT INTO apoderado")]
    assert len(ins) == 1
    assert ins[0][0] == "12345678-5"                 # el apoderado es el propio alumno (mismo RUN)
    assert adultos.PARENTESCO_ESTUDIANTE in ins[0]
    est = [p for s, p in cur.sql if s.startswith("INSERT INTO estudiante")][0]
    assert 77 in est                                   # id_apoderado_principal = apoderado propio


@pytest.mark.parametrize("rbd", ["1520", "999"])
def test_apoderado_exigido_en_otro_colegio(monkeypatch, rbd):
    with pytest.raises(HTTPException) as e:
        _crear(monkeypatch, rbd, _payload())
    assert e.value.status_code == 422 and "apoderado" in e.value.detail


def test_apoderado_exigido_si_no_se_conoce_el_colegio(monkeypatch):
    with pytest.raises(HTTPException) as e:
        _crear(monkeypatch, None, _payload(id_establecimiento=None))
    assert e.value.status_code == 422


def test_adulto_con_apoderado_informado_sigue_validando(monkeypatch):
    with pytest.raises(HTTPException) as e:        # informa RUN de apoderado pero faltan sus datos
        _crear(monkeypatch, "12146", _payload(run_apoderado="9999999-3"))
    assert e.value.status_code == 422


# --- asegurar apoderado propio ---------------------------------------------------------------
def test_asegurar_apoderado_propio_crea_y_vincula():
    cur = Cur("12146", ("12345678-5", "Ana", "Soto", "Ruiz", "Calle 1 10", "Calle 1", "10", None, "Valparaíso", None))
    assert adultos.asegurar_apoderado_propio(cur, 4) is True
    assert any(s.startswith("UPDATE estudiante SET id_apoderado_principal") for s, _ in cur.sql)


def test_asegurar_apoderado_propio_no_pisa_titular_existente():
    cur = Cur("12146", ("12345678-5", "Ana", "Soto", "Ruiz", "d", None, None, None, None, 9))
    assert adultos.asegurar_apoderado_propio(cur, 4) is False
    assert not any(s.startswith(("INSERT", "UPDATE")) for s, _ in cur.sql)


# --- confirmar renovacion ----------------------------------------------------------------------
class CurRenov(Cur):
    def __init__(self, rbd):
        super().__init__(rbd, ("12345678-5", "Ana", "Soto", "Ruiz", "d", None, None, None, None, None))

    def fetchone(self):
        if self.ultimo.startswith("SELECT m.id_establecimiento, m.estado_renovacion"):
            return (5, "Por renovar", 2027, "12345678-5", None, None, "1° Medio A", 363, 4)
        return super().fetchone()


def _confirmar(monkeypatch, rbd):
    cur = CurRenov(rbd)
    monkeypatch.setattr(ms, "get_db_connection", lambda: Conn(cur))
    from services import proceso_anual_service, sae_service, correo_estado_service
    monkeypatch.setattr(proceso_anual_service, "exigir_proceso_activo", lambda *a, **k: None)
    monkeypatch.setattr(sae_service, "exigir_permiso_matricula", lambda *a, **k: None)
    monkeypatch.setattr(sae_service, "cerrar_tras_matricula", lambda *a, **k: None)
    monkeypatch.setattr(correo_estado_service, "preparar_invitacion", lambda *a, **k: None)
    monkeypatch.setattr(ms, "usa_correlativo_ede", lambda anio: False)
    usuario = {"rol": "Colegio", "id_establecimiento": 5, "id_usuario": 1}
    return cur, ms.confirmar_renovacion_db(10, usuario)


def test_confirmar_renovacion_adulto_sin_apoderado(monkeypatch):
    cur, r = _confirmar(monkeypatch, "12146")
    assert r["estado_renovacion"] == "Pendiente firma"
    assert any(s.startswith("INSERT INTO apoderado") for s, _ in cur.sql)


def test_confirmar_renovacion_otro_colegio_exige_apoderado(monkeypatch):
    with pytest.raises(HTTPException) as e:
        _confirmar(monkeypatch, "1520")
    assert e.value.status_code == 422


# --- ficha de firma manual ----------------------------------------------------------------------
def _textos(monkeypatch, rbd):
    from reportlab.pdfgen import canvas
    dichos = []
    original = canvas.Canvas.drawString
    monkeypatch.setattr(canvas.Canvas, "drawString",
                        lambda self, x, y, t, *a, **k: (dichos.append(t), original(self, x, y, t, *a, **k))[1])
    pdf.generar_ficha_firma_manual_pdf({"nombre_alumno": "Ana Soto", "rut_alumno": "1-9", "curso": "1° Medio A", "anio": 2027,
                                        "nombre_colegio": "CEIA", "rbd": rbd, "nombre_apoderado": "Ana Soto",
                                        "rut_apoderado": "1-9", "id_matricula": 1})
    return dichos


def test_ficha_firma_del_estudiante_en_adultos(monkeypatch):
    t = _textos(monkeypatch, "12146")
    assert "Firma del/la estudiante" in t and "Firma del apoderado/a" not in t


def test_ficha_firma_del_apoderado_en_otro_colegio(monkeypatch):
    t = _textos(monkeypatch, "1520")
    assert "Firma del apoderado/a" in t and "Firma del/la estudiante" not in t


# --- calidad del dato ----------------------------------------------------------------------------
def test_calidad_no_penaliza_adultos():
    from services import dashboard_service as d
    c = d._cond_sin_apoderado_m()
    assert "'12146'" in c and "'1507'" in c and "'1520'" not in c


def test_parentesco_del_alumno_adulto_es_del_catalogo():
    from parentescos import PARENTESCOS, validar_parentesco
    assert adultos.PARENTESCO_ESTUDIANTE in PARENTESCOS
    validar_parentesco(adultos.PARENTESCO_ESTUDIANTE)  # no lanza 422