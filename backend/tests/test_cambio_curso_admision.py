"""Cambio de curso en el anio de admision (2027) y con la matricula en «Pendiente Firma» (sin BD)."""
import pytest
from fastapi import HTTPException
from services import matricula_service, oferta_service

# m.anio_escolar, estado, curso, observaciones, nombres, correo, correlativo, nivel, fecha_matricula, run, ap_pat, ap_mat, sexo,
# fecha_retiro, colegio, rbd, rut_apod, nom_apod, ap_apod, am_apod, domicilio, id_establecimiento
def _fila(anio=2027, estado="Pendiente Firma"):
    return (anio, estado, "1\u00b0 Medio A", "", "Ana", None, 7, "Educaci\u00f3n Media", None, "1-9", "X", "Y", "F", None,
            "Liceo", "1520", None, None, None, None, "dom", 17)


class _Cur:
    def __init__(self, fila, log):
        self.fila, self.log, self.ultimo = fila, log, ""

    def execute(self, sql, params=()):
        self.ultimo = " ".join(sql.split())
        self.log.append((self.ultimo, params))

    def fetchone(self):
        if "FROM matricula m" in self.ultimo:
            return self.fila
        return (0,)

    def fetchall(self):
        return [(1, "B", "1\u00b0 Medio B", ["1\u00b0 Medio B"])]

    def close(self):
        pass


class _Con:
    def __init__(self, fila, log):
        self.fila, self.log = fila, log

    def cursor(self):
        return _Cur(self.fila, self.log)

    def commit(self):
        self.log.append(("COMMIT", ()))

    def rollback(self):
        pass

    def close(self):
        pass


class _Req:
    nuevo_curso = "1\u00b0 medio B"
    cod_tipo_ensenanza = 310
    motivo_cambio_curso = "error de digitacion"
    correo_destino = None


def _preparar(monkeypatch, fila):
    log = []
    monkeypatch.setattr(matricula_service, "get_db_connection", lambda: _Con(fila, log))
    monkeypatch.setattr(matricula_service, "anios_matricula_permitidos", lambda *a, **k: [2026, 2027])
    monkeypatch.setattr(matricula_service, "obtener_capacidad_curso", lambda *a, **k: 45)
    monkeypatch.setattr(matricula_service, "_cod_actual_matricula", lambda cur, i: 310)
    monkeypatch.setattr(matricula_service, "correlativo_tras_cambio_curso", lambda cur, e, a, c0, c1, actual: actual)
    return log


USUARIO_DIRECTOR = {"rol": "Colegio", "id_establecimiento": 17, "id_usuario": 3, "alcance_cursos": None}
USUARIO_MATRICULADOR = {"rol": "Matriculador", "id_establecimiento": 17, "id_usuario": 4, "alcance_cursos": None}


@pytest.mark.parametrize("estado", ["Pendiente Firma", "Activa"])
def test_acepta_2027_y_pendiente_firma(monkeypatch, estado):
    log = _preparar(monkeypatch, _fila(2027, estado))
    monkeypatch.setattr(oferta_service, "exigir_vacante_curso", lambda *a, **k: None)
    r = matricula_service.registrar_cambio_curso_db(1, _Req(), USUARIO_DIRECTOR)
    assert r["status"] == "success"
    sql, params = next((s, p) for s, p in log if s.startswith("UPDATE matricula"))
    # no toca el estado ni la firma; conserva el correlativo
    assert "estado =" not in sql and "firma" not in sql
    nuevo_cod, curso, correlativo, grado, letra, nivel = params[:6]
    assert (nuevo_cod, curso, correlativo, grado, letra) == (310, "1\u00b0 Medio B", 7, 1, "B")
    assert nivel == "Educaci\u00f3n Media"


def test_rechaza_anio_pasado(monkeypatch):
    _preparar(monkeypatch, _fila(2025, "Activa"))
    with pytest.raises(HTTPException) as e:
        matricula_service.registrar_cambio_curso_db(1, _Req(), USUARIO_DIRECTOR)
    assert e.value.status_code == 400


@pytest.mark.parametrize("estado", ["Anulada", "Retirado", "Trasladado"])
def test_rechaza_estados_cerrados(monkeypatch, estado):
    _preparar(monkeypatch, _fila(2027, estado))
    with pytest.raises(HTTPException) as e:
        matricula_service.registrar_cambio_curso_db(1, _Req(), USUARIO_DIRECTOR)
    assert e.value.status_code == 400


def test_matriculador_sin_vacantes_409(monkeypatch):
    _preparar(monkeypatch, _fila(2027, "Pendiente Firma"))
    monkeypatch.setattr(oferta_service, "_estado_curso_destino_cur",
                        lambda *a, **k: {"cupos": 40, "capacidad": 40, "matriculados": 40})
    with pytest.raises(HTTPException) as e:
        matricula_service.registrar_cambio_curso_db(1, _Req(), USUARIO_MATRICULADOR)
    assert e.value.status_code == 409


def test_otro_colegio_403(monkeypatch):
    _preparar(monkeypatch, _fila(2027, "Pendiente Firma"))
    usuario = dict(USUARIO_MATRICULADOR, id_establecimiento=99)
    with pytest.raises(HTTPException) as e:
        matricula_service.registrar_cambio_curso_db(1, _Req(), usuario)
    assert e.value.status_code == 403


class _ReqNivel:
    nuevo_curso = "8\u00b0 B\u00e1sico B"
    cod_tipo_ensenanza = 110
    corregir_nivel = True
    correo_destino = None

    def __init__(self, motivo):
        self.motivo_cambio_curso = motivo


def _fila_7mo():
    return (2027, "Activa", "7\u00b0 basico a", "", "Ana", None, 7, "Educaci\u00f3n B\u00e1sica", None, "1-9", "X", "Y", "F", None,
            "Liceo", "1520", None, None, None, None, "dom", 17)


def test_corregir_nivel_exige_motivo(monkeypatch):
    _preparar(monkeypatch, _fila_7mo())
    with pytest.raises(HTTPException) as e:
        matricula_service.registrar_cambio_curso_db(5, _ReqNivel("corto"), USUARIO_MATRICULADOR)
    assert e.value.status_code == 422


def test_corregir_nivel_permite_cambiar_de_grado_con_motivo(monkeypatch):
    log = _preparar(monkeypatch, _fila_7mo())
    monkeypatch.setattr(oferta_service, "exigir_vacante_curso", lambda *a, **k: None)
    r = matricula_service.registrar_cambio_curso_db(5, _ReqNivel("Se matricul\u00f3 en 7\u00b0 por error, corresponde 8\u00b0"), USUARIO_MATRICULADOR)
    assert r["status"] == "success"
    assert any("Correcci\u00f3n de nivel" in str(p) for _, p in log)


def test_sin_corregir_nivel_sigue_bloqueando_el_retroceso(monkeypatch):
    class R(_ReqNivel):
        nuevo_curso = "6\u00b0 B\u00e1sico A"
        corregir_nivel = False
    _preparar(monkeypatch, _fila_7mo())
    with pytest.raises(HTTPException) as e:
        matricula_service.registrar_cambio_curso_db(5, R("x" * 20), USUARIO_MATRICULADOR)
    assert e.value.status_code == 400
