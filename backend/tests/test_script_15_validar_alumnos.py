"""Script 15: validación en lote contra ValidaAlumnoSige. Sin red ni BD (lector y cliente falsos)."""
import importlib.util
from pathlib import Path

import pytest

import config
from services.sige_ws import cliente as cliente_mod
from services.sige_ws.xml_parsers import RespValidaAlumno

RUTA = Path(__file__).resolve().parent.parent / "produccion" / "15_validar_alumnos_sige.py"
spec = importlib.util.spec_from_file_location("script15", RUTA)
s15 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s15)


def fila(run, rbd="1520", curso="1° Medio A", nombres="ANA", pat="PEREZ", mat="SOTO"):
    return {"run_ipe": run, "nombres": nombres, "apellido_paterno": pat, "apellido_materno": mat, "rbd": rbd, "curso": curso}


FILAS = [fila("12345678-5"), fila("20167845-5"), fila("100123456789"), fila("19139111-K", rbd="1506"),
         fila("12345678-0"), fila("11111111-1", nombres="")]


def test_seleccion_separa_ipe_invalidos_y_sin_nombre():
    consultables, sin_run, sin_nombre = s15.seleccionar(FILAS)
    assert [r for _, r in consultables] == [(12345678, "5"), (20167845, "5"), (19139111, "K")]
    assert sin_run == 2 and sin_nombre == 1
    assert len(s15.seleccionar(FILAS, limite=2)[0]) == 2


class ClienteFalso:
    def __init__(self, codigos):
        self.codigos, self.consultas = list(codigos), []

    def valida_alumno(self, run, n, p, m):
        self.consultas.append(run)
        c = self.codigos.pop(0)
        if isinstance(c, Exception):
            raise c
        return RespValidaAlumno(c, f"glosa {c}")


def test_validar_escribe_solo_codigos_2_4_5_y_respeta_la_pausa():
    consultables, _, _ = s15.seleccionar(FILAS)
    pausas = []
    revision, conteo, errores = s15.validar(ClienteFalso([1, 4, RuntimeError("x")]), consultables, 0.7, sleep=pausas.append)
    assert [r["codigo"] for r in revision] == [4] and revision[0]["run"] == "20167845-5" and revision[0]["rbd"] == "1520"
    assert dict(conteo) == {1: 1, 4: 1} and errores == 1
    assert pausas == [0.7, 0.7]   # entre llamadas, no antes de la primera


def test_csv_con_columnas_pedidas(tmp_path):
    ruta = tmp_path / "x" / "salida.csv"
    s15.escribir_csv(ruta, [{"run": "1-9", "nombres": "A B C", "rbd": "1520", "curso": "1A", "codigo": 2, "glosa": "g"}])
    lineas = ruta.read_text(encoding="utf-8-sig").splitlines()
    assert lineas[0] == "run;nombres;rbd;curso;codigo;glosa" and lineas[1] == "1-9;A B C;1520;1A;2;g"


def _leer(anio, est, lim):
    return FILAS


def _sin_cliente():
    raise AssertionError("el cliente no debe construirse")


def test_sin_apply_no_construye_cliente_ni_pide_credenciales(monkeypatch):
    monkeypatch.setattr(cliente_mod, "obtener_cliente", _sin_cliente)
    salida = []
    assert s15.main(["--anio", "2027"], leer=_leer, salida=salida.append) == 0
    texto = "\n".join(salida)
    assert "3 a consultar" in texto and "DRY-RUN" in texto and "RBD 1520: 2" in texto


def test_apply_sin_credenciales_termina_con_error(monkeypatch):
    for v in ("SIGE_WS_CLIENTE_ID", "SIGE_WS_CONVENIO_ID", "SIGE_WS_CONVENIO_TOKEN"):
        monkeypatch.setattr(config, v, "")
    monkeypatch.setattr(cliente_mod, "obtener_cliente", _sin_cliente)
    salida = []
    assert s15.main(["--apply"], leer=_leer, salida=salida.append) == 2
    assert "no configurada" in salida[-1] and "SIGE_WS_CONVENIO_TOKEN" in salida[-1]


def test_apply_con_credenciales_valida_y_escribe_csv(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SIGE_WS_CLIENTE_ID", "93")
    monkeypatch.setattr(config, "SIGE_WS_CONVENIO_ID", "188")
    monkeypatch.setattr(config, "SIGE_WS_CONVENIO_TOKEN", "secreto-no-imprimir")
    pausas, salida = [], []
    falso = ClienteFalso([1, 2, 5])
    destino = tmp_path / "rev.csv"
    rc = s15.main(["--apply", "--pausa", "0.25", "--salida", str(destino)], leer=_leer, sleep=pausas.append,
                  fabrica_cliente=lambda: falso, salida=salida.append)
    assert rc == 0 and pausas == [0.25, 0.25] and len(falso.consultas) == 3
    assert len(destino.read_text(encoding="utf-8-sig").splitlines()) == 3
    assert "secreto-no-imprimir" not in "\n".join(salida)


def test_el_script_solo_lee_la_base():
    fuente = RUTA.read_text(encoding="utf-8")
    assert "SET TRANSACTION READ ONLY" in fuente
    for prohibido in ("INSERT INTO", "UPDATE matriculas", "DELETE FROM", ".commit()"):
        assert prohibido not in fuente
