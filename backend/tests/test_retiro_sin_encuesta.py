"""Formalizar un retiro 'Pendiente Retiro' sin la encuesta del apoderado: solo Director/a, TI y Admision SLEP, con motivo."""
import pytest
from fastapi import HTTPException

import services.matricula_service as ms


class Cur:
    def __init__(self, estado):
        self.estado, self.updates = estado, []
        self.ultimo = ""

    def execute(self, sql, params=None):
        self.ultimo = sql
        if sql.startswith("UPDATE"):
            self.updates.append((sql, params))

    def fetchone(self):
        return (self.estado, None, "") if "FROM matricula WHERE" in self.ultimo else None

    def close(self):
        pass


class Con:
    def __init__(self, cur):
        self.cur, self.commits = cur, 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


def armar(monkeypatch, estado="Pendiente Retiro"):
    cur = Cur(estado)
    con = Con(cur)
    monkeypatch.setattr(ms, "get_db_connection", lambda: con)
    monkeypatch.setattr(ms, "verificar_acceso_matricula_db", lambda i, u: None)
    return cur, con


DIRECTOR = {"rol": "Colegio", "id_usuario": 3, "sub": "d@slepvalparaiso.cl", "id_establecimiento": 17}
MATRICULADOR = {"rol": "Matriculador", "id_usuario": 4, "sub": "m@slepvalparaiso.cl", "id_establecimiento": 17}
MOTIVO = "El apoderado informó el retiro por escrito y no responde la encuesta"


def test_director_formaliza_el_retiro(monkeypatch):
    cur, con = armar(monkeypatch)
    r = ms.formalizar_retiro_sin_encuesta_db(9, DIRECTOR, MOTIVO)
    assert r["ok"] and con.commits == 1
    sql, params = cur.updates[0]
    assert "estado = 'Retirado'" in sql and params[0] == MOTIVO


def test_matriculador_no_puede(monkeypatch):
    armar(monkeypatch)
    with pytest.raises(HTTPException) as e:
        ms.formalizar_retiro_sin_encuesta_db(9, MATRICULADOR, MOTIVO)
    assert e.value.status_code == 403


def test_exige_motivo(monkeypatch):
    armar(monkeypatch)
    with pytest.raises(HTTPException) as e:
        ms.formalizar_retiro_sin_encuesta_db(9, DIRECTOR, "corto")
    assert e.value.status_code == 422


def test_solo_si_esta_pendiente_de_retiro(monkeypatch):
    armar(monkeypatch, estado="Activa")
    with pytest.raises(HTTPException) as e:
        ms.formalizar_retiro_sin_encuesta_db(9, DIRECTOR, MOTIVO)
    assert e.value.status_code == 409
