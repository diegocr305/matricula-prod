# -*- coding: utf-8 -*-
"""SIGE exporta un archivo por tipo de enseñanza: el ETL debe combinarlos. Datos ficticios."""
import os
import time

from etl.extraer_sige import leer_sige
from etl.rut import dv_rut

COLS = ["Año", "RBD", "Cod Tipo Enseñanza", "Cod Grado", "Desc Grado", "Letra Curso", "Run", "Dígito Ver.", "Genero",
        "Nombres", "Apellido Paterno", "Apellido Materno", "Dirección", "Comuna Residencia", "Fecha Nacimiento",
        "Fecha Incorporación Curso", "Fecha Retiro"]


def _html(alumnos, cod):
    filas = ["<tr>" + "".join(f"<td>{c}</td>" for c in COLS) + "</tr>"]
    for cuerpo, curso in alumnos:
        celdas = ["2026", "9999", cod, "1", curso, "A", cuerpo, dv_rut(cuerpo), "F", "Ana", "Prueba", "Uno",
                  "Calle 1", "Valparaíso", "2012-05-01", "2026-03-01", "1900-01-01"]
        filas.append("<tr>" + "".join(f"<td>{c}</td>" for c in celdas) + "</tr>")
    return ("<html><body><table>" + "".join(filas) + "</table></body></html>").encode("latin-1")


def _escribir(ruta, contenido, antiguedad=0):
    ruta.write_bytes(contenido)
    t = time.time() - antiguedad
    os.utime(ruta, (t, t))
    return ruta


def test_se_combinan_archivos_de_distinta_ensenanza(tmp_path):
    a = _escribir(tmp_path / "n1.xls", _html([("10000001", "5° básico"), ("10000002", "6° básico")], "110"))
    b = _escribir(tmp_path / "n2.xls", _html([("10000003", "1° medio"), ("10000004", "2° medio")], "310"))
    S, dup, inf = leer_sige([a, b])
    assert sorted(S) == ["10000001", "10000002", "10000003", "10000004"] and not dup
    assert inf["codigos_ensenanza"] == [110, 310] and all(x["usado"] for x in inf["archivos"])


def test_un_solo_archivo_como_ruta_simple(tmp_path):
    a = _escribir(tmp_path / "n1.xls", _html([("10000001", "5° básico")], "110"))
    S, dup, inf = leer_sige(a)
    assert list(S) == ["10000001"] and inf["utilizable"]


def test_exportacion_vieja_y_nueva_del_mismo_codigo_usa_la_mas_reciente(tmp_path):
    vieja = _escribir(tmp_path / "vieja.xls", _html([("10000001", "5° básico"), ("10000002", "6° básico")], "110"), antiguedad=3600)
    nueva = _escribir(tmp_path / "nueva.xls", _html([("10000001", "5° básico"), ("10000005", "7° básico")], "110"))
    S, _dup, inf = leer_sige([vieja, nueva])
    assert sorted(S) == ["10000001", "10000005"]            # la vieja no se mezcla
    assert [x["usado"] for x in inf["archivos"]] == [True, False] and inf["avisos"]


def test_archivo_identico_duplicado_no_cuenta_dos_veces(tmp_path):
    cont = _html([("10000001", "5° básico")], "110")
    a = _escribir(tmp_path / "a.xls", cont, antiguedad=10)
    b = _escribir(tmp_path / "b.xls", cont)
    S, dup, inf = leer_sige([a, b])
    assert list(S) == ["10000001"] and not dup and sum(1 for x in inf["archivos"] if x["usado"]) == 1


def test_mismo_alumno_en_dos_ensenanzas_queda_como_duplicado(tmp_path):
    a = _escribir(tmp_path / "n1.xls", _html([("10000001", "8° básico")], "110"))
    b = _escribir(tmp_path / "n2.xls", _html([("10000001", "1° medio")], "310"))
    S, dup, _inf = leer_sige([a, b])
    assert list(dup) == ["10000001"] and S["10000001"]["n_filas"] == 2


def test_archivo_vacio_no_detiene_a_los_demas(tmp_path):
    ok = _escribir(tmp_path / "ok.xls", _html([("10000001", "5° básico")], "110"))
    vacio = _escribir(tmp_path / "vacio.xls", b"")
    sin_tabla = _escribir(tmp_path / "sin_tabla.xls", b"<html><body>Sin registros</body></html>")
    S, _dup, inf = leer_sige([ok, vacio, sin_tabla])
    assert list(S) == ["10000001"] and inf["utilizable"] and len(inf["avisos"]) == 2


def test_todos_los_archivos_ilegibles(tmp_path):
    vacio = _escribir(tmp_path / "vacio.xls", b"")
    S, dup, inf = leer_sige([vacio])
    assert S == {} and not inf["utilizable"] and inf["motivo"]


def test_binario_xls_se_reporta_sin_romper(tmp_path):
    f = _escribir(tmp_path / "b.xls", bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 50)
    S, _dup, inf = leer_sige([f])
    assert S == {} and not inf["utilizable"]


def test_archivo_viejo_parcialmente_cubierto_solo_aporta_lo_que_no_esta_en_el_nuevo(tmp_path):
    # exportación vieja con 2 tipos de enseñanza en un archivo; la nueva solo trae la enseñanza 110
    h110 = _html([("10000001", "5° básico"), ("10000002", "6° básico")], "110").decode("latin-1")
    h310 = _html([("10000003", "1° medio")], "310").decode("latin-1")
    cab = h110.split("</tr>", 1)[0]
    filas_110 = h110.split("</tr>", 1)[1].rsplit("</table>", 1)[0]
    filas_310 = h310.split("</tr>", 1)[1].rsplit("</table>", 1)[0]
    mixto = (cab + "</tr>" + filas_110 + filas_310 + "</table></body></html>").encode("latin-1")
    viejo = _escribir(tmp_path / "viejo.xls", mixto, antiguedad=3600)
    nuevo = _escribir(tmp_path / "nuevo.xls", _html([("10000001", "5° básico"), ("10000009", "7° básico")], "110"))
    S, dup, inf = leer_sige([viejo, nuevo])
    assert sorted(S) == ["10000001", "10000003", "10000009"]     # 10000002 era de 110 en el archivo viejo: se descarta
    assert not dup and inf["codigos_ensenanza"] == [110, 310]

