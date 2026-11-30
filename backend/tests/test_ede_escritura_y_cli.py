"""Escritura de CSV, guarda de solo lectura y CLI (sin BD: la lectura se reemplaza por datos sintéticos)."""
import csv
import json
import os

import pytest

from ede_export import cli, escritura_csv, lectura_rgm
from ede_export.constantes import COLUMNAS
from ede_fixtures import apo as _apo, lectura as _lectura, mat as _mat


@pytest.mark.parametrize("sql", [
    "UPDATE matriculas.estudiante SET nombres = 'x'", "INSERT INTO matriculas.estudiante VALUES (1)",
    "DELETE FROM matriculas.matricula", "DROP TABLE matriculas.matricula", "ALTER TABLE matriculas.matricula ADD c int",
    "SELECT 1; DROP TABLE x", "CREATE TABLE t (a int)", "TRUNCATE matriculas.matricula",
    "WITH x AS (DELETE FROM matriculas.matricula RETURNING 1) SELECT * FROM x", "   ", "COPY t TO STDOUT",
])
def test_guarda_solo_lectura_rechaza_todo_lo_que_no_es_select(sql):
    class Cur:
        def execute(self, *a):
            raise AssertionError("no debe llegar a la BD")
    with pytest.raises(ValueError):
        lectura_rgm.ejecutar_select(Cur(), sql)


def test_guarda_acepta_select_y_with():
    ejecutadas = []

    class Cur:
        description = [("a",)]

        def execute(self, sql, params=None):
            ejecutadas.append(sql)

        def fetchall(self):
            return [(1,)]
    assert lectura_rgm.ejecutar_select(Cur(), "SELECT 1 AS a;") == [{"a": 1}]
    assert lectura_rgm.ejecutar_select(Cur(), "WITH x AS (SELECT 1) SELECT * FROM x") == [{"a": 1}]
    assert ejecutadas[0] == "SELECT 1 AS a"


def test_csv_formato(tmp_path):
    tablas = {"Person": [{"PersonId": 1, "FirstName": "Ana; María", "LastName": 'Pe"rez', "MiddleName": None,
                          "Birthdate": "2010-01-02", "RefSexId": 2}]}
    escritos = escritura_csv.escribir(tablas, str(tmp_path))
    assert escritos == {"Person": 1}
    crudo = (tmp_path / "Person.csv").read_bytes()
    assert not crudo.startswith(b"\xef\xbb\xbf") and b"\r" not in crudo
    filas = list(csv.reader(crudo.decode("utf-8").splitlines(), delimiter=";"))
    assert filas[0] == COLUMNAS["Person"]
    fila = dict(zip(filas[0], filas[1]))
    assert fila["FirstName"] == "Ana; María" and fila["LastName"] == 'Pe"rez' and fila["MiddleName"] == ""
    assert not (tmp_path / "Role.csv").exists()


def test_csv_rechaza_columnas_fuera_de_contrato(tmp_path):
    with pytest.raises(ValueError):
        escritura_csv.escribir({"Person": [{"PersonId": 1, "Columna": 1}]}, str(tmp_path))


def test_csv_borra_solo_sus_archivos(tmp_path):
    (tmp_path / "Person.csv").write_text("viejo")
    (tmp_path / "otro.txt").write_text("se queda")
    escritura_csv.escribir({}, str(tmp_path))
    assert not (tmp_path / "Person.csv").exists() and (tmp_path / "otro.txt").exists()


def test_cli_rbd_excluido_codigo_2_sin_conexion(monkeypatch, tmp_path, capsys):
    def no_conectar(*a, **k):
        raise AssertionError("no debe abrir conexión")
    monkeypatch.setattr(lectura_rgm, "abrir_conexion", no_conectar)
    for rbd in ("1234-5", "33425", "33442"):
        assert cli.main(["--rbd", rbd, "--anio", "2026", "--salida", str(tmp_path)]) == 2
    assert "excluido" in capsys.readouterr().err


def test_cli_faltan_datos_del_local_codigo_2(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(lectura_rgm, "abrir_conexion", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sin conexión")))
    assert cli.main(["--rbd", "1520", "--anio", "2026", "--salida", str(tmp_path)]) == 2
    assert "Faltan datos del local" in capsys.readouterr().err


def test_cli_extremo_a_extremo_con_lectura_simulada(monkeypatch, tmp_path):
    class Conn:
        def close(self):
            pass
    lectura = _lectura([_mat(1), _mat(2)], [_apo(101), _apo(102)])
    monkeypatch.setattr(lectura_rgm, "abrir_conexion", lambda env_file=None: Conn())
    monkeypatch.setattr(lectura_rgm, "leer", lambda conn, rbd, anio, **kw: lectura)
    salida = tmp_path / "csv"
    assert cli.main(["--rbd", "1520", "--anio", "2026", "--salida", str(salida), "--relleno-validador"]) == 0
    for t in ("Organization", "OrganizationRelationship", "OrganizationIdentifier", "Person", "PersonIdentifier",
              "OrganizationPersonRole", "PersonStatus", "PersonAddress", "PersonTelephone", "PersonEmailAddress",
              "PersonRelationship", "PersonBirthplace", "K12StudentEnrollment"):
        assert (salida / f"{t}.csv").exists(), t
    assert not (salida / "Role.csv").exists()
    resumen = json.loads((salida / "resumen_exportacion.json").read_text(encoding="utf-8"))
    assert resumen["omitidos_por_motivo"]["alumnos_exportados"] == 2 and resumen["opciones"]["relleno_validador"]
    assert "direccion.calle" in resumen["datos_local_rellenados_con_placeholder"]
    # ninguna organización nueva usa el id 1 (Mineduc)
    with open(salida / "Organization.csv", encoding="utf-8", newline="") as f:
        ids = [int(r["OrganizationId"]) for r in csv.DictReader(f, delimiter=";")]
    assert 1 not in ids and min(ids) == 2


def test_cli_rbd_inexistente_codigo_2(monkeypatch, tmp_path, capsys):
    class Conn:
        def close(self):
            pass
    monkeypatch.setattr(lectura_rgm, "abrir_conexion", lambda env_file=None: Conn())
    monkeypatch.setattr(lectura_rgm, "leer", lambda *a, **k: None)
    assert cli.main(["--rbd", "9999", "--anio", "2026", "--salida", str(tmp_path), "--relleno-validador"]) == 2
    assert "No existe" in capsys.readouterr().err


def test_no_se_imprime_la_url(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("DATABASE_URL", "postgresql://usuario:secreto@host.invalido:5432/db")
    assert cli.main(["--rbd", "1520", "--anio", "2026", "--salida", str(tmp_path), "--relleno-validador"]) == 2
    salida = capsys.readouterr()
    assert "secreto" not in salida.out + salida.err and "host.invalido" not in salida.out + salida.err
