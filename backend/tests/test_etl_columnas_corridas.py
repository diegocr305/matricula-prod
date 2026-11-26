# -*- coding: utf-8 -*-
"""Planillas donde los datos del apoderado quedaron corridos respecto de sus encabezados (caso real del RBD 1515)."""
import openpyxl

from etl.extraer_planilla import leer_planilla
from etl.ficha import nombre_valido
from etl.rut import dv_rut

HEADERS = ["Nombres", "Apellido paterno", "RUT estudiante", "Curso",
           "Nombre completo del Apoderado Titular", "RUT Apoderado Titular", "Dígito Verificador Apoderado Titular",
           "Teléfono Apoderado Titular", "Correo Electrónico Apoderado Titular"]


def _planilla(tmp_path, corrimiento, n=12):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(HEADERS)
    for i in range(n):
        cuerpo = 10_000_001 + i * 7
        apo = [f"Madre Numero Uno{'abcdefghijkl'[i]}", float(12_000_000 + i), dv_rut(str(12_000_000 + i)), f"9{i:08d}", f"madre{i}@gmail.com"]
        fila = ["Ana", "Prueba", float(cuerpo), "5° Básico A"] + [None] * corrimiento + apo
        ws.append(fila[:len(HEADERS)] if corrimiento == 0 else fila)
    ruta = tmp_path / "p.xlsx"
    wb.save(ruta)
    return ruta


def test_planilla_sin_corrimiento_no_se_toca(tmp_path):
    regs, inf = leer_planilla(_planilla(tmp_path, 0))
    assert not inf.get("desalineados")
    r = regs["10000001"]
    assert r["apt_nombre"].startswith("Madre") and r["apt_rut"] == "12000000" and r["apt_correo"] == "madre0@gmail.com"


def test_bloque_corrido_una_columna_se_realinea_por_el_contenido(tmp_path):
    regs, inf = leer_planilla(_planilla(tmp_path, 1))
    assert inf["desalineados"] == [{"hoja": "Sheet", "bloque": "apt", "desplazamiento": 1}]
    r = regs["10000001"]
    assert r["apt_nombre"].startswith("Madre") and r["apt_rut"] == "12000000" and r["apt_telefono"] == "900000000"
    assert r["apt_correo"] == "madre0@gmail.com"


def test_un_correo_o_un_marcador_no_es_un_nombre_de_apoderado():
    for malo in ("danissacerda2k19@gmail.com", "#N/D", "NO TIENE", "NN", "12345678", "Juan 2"):
        assert not nombre_valido(malo), malo
    for bueno in ("Brenda Mejias Mejias", "María José", "Ana Pérez"):
        assert nombre_valido(bueno), bueno
