# -*- coding: utf-8 -*-
"""La planilla de los colegios NO debe romper el pipeline aunque la modifiquen.

Se fabrican planillas ficticias (RUT sintéticos con DV válido) con las alteraciones reales que
hacen los colegios: columnas borradas, encabezados renombrados, sin fila de bandas, hoja con otro
nombre, columnas extra, filas de totales, celdas corruptas, archivo dañado.
"""
import datetime as dt

import openpyxl
import pytest

from etl.extraer_planilla import leer_planilla
from etl.rut import dv_rut

BASE = ["Nº Matrícula", "Nombres", "Apellido paterno", "Apellido materno",
        "RUT estudiante\n(En el caso de extranjeros solicitar IPE)", "Dígito Verificador estudiante",
        "Fecha Nacimiento", "Sexo", "Tipo de Enseñanza", "Curso", "Fecha de Matrícula",
        "¿Se retira el/la estudiante del establecimiento o del curso?", "Fecha de retiro",
        "Nombre completo del Apoderado Titular", "RUT Apoderado Titular", "Teléfono Apoderado Titular"]


def _alumnos(n=12, desde=10_000_001):
    filas = []
    for i in range(n):
        cuerpo = str(desde + i * 7)
        filas.append({
            "cuerpo": cuerpo, "dv": dv_rut(cuerpo), "nombres": f"Nombre{i}", "pat": f"Apellido{i}", "mat": "Prueba",
            "nac": dt.datetime(2012, 5, 1 + i % 20), "sexo": "Femenino" if i % 2 else "Masculino",
            "tipo": "110 - Ens. Básica", "curso": "5° Básico A", "matricula": dt.datetime(2026, 3, 4),
            "retira": "Sí" if i == 3 else "No", "f_retiro": dt.datetime(2026, 6, 1) if i == 3 else None,
            "apod": f"Apoderado{i}", "apod_rut": 12_000_000 + i, "apod_tel": f"9{i:08d}",
        })
    return filas


def _fila(a, headers):
    valores = {
        "Nº Matrícula": 1, "Nombres": a["nombres"], "Apellido paterno": a["pat"], "Apellido materno": a["mat"],
        BASE[4]: float(a["cuerpo"]), "Dígito Verificador estudiante": a["dv"], "Fecha Nacimiento": a["nac"],
        "Sexo": a["sexo"], "Tipo de Enseñanza": a["tipo"], "Curso": a["curso"], "Fecha de Matrícula": a["matricula"],
        BASE[11]: a["retira"], "Fecha de retiro": a["f_retiro"], "Nombre completo del Apoderado Titular": a["apod"],
        "RUT Apoderado Titular": float(a["apod_rut"]), "Teléfono Apoderado Titular": a["apod_tel"],
    }
    return [valores.get(h) for h in headers]


def crear(path, headers=None, banda=True, hoja="Nomina de estudiantes", alumnos=None, extra_filas=(), mapa=None):
    headers = headers or BASE
    alumnos = alumnos if alumnos is not None else _alumnos()
    wb = openpyxl.Workbook()
    wb.active.title = "Instrucciones de uso"
    wb.active.append(["Instrucciones: complete la hoja siguiente. Curso, RUT, etc."])
    ws = wb.create_sheet(hoja)
    if banda:
        ws.append(["", "ANTECEDENTES PERSONALES"] + [""] * (len(headers) - 2))
    ws.append(headers)
    for a in alumnos:
        fila = _fila(a, BASE)
        if mapa:                                   # reubica valores cuando se renombran/borran columnas
            fila = [fila[BASE.index(h_orig)] if h_orig in BASE else None for h_orig in mapa]
        ws.append(fila)
    for f in extra_filas:
        ws.append(list(f))
    wb.save(path)
    return path


def test_planilla_completa(tmp_path):
    regs, inf = leer_planilla(crear(tmp_path / "p.xlsx"))
    assert inf["utilizable"] and inf["hoja"] == "Nomina de estudiantes" and inf["fila_encabezado"] == 2
    assert len(regs) == 12 and inf["faltantes_criticos"] == []
    r = regs["10000001"]
    assert r["nombres"] == "Nombre0" and r["curso"] == "5° Básico A" and r["tipo_ensenanza_cod"] == 110
    assert r["fecha_matricula"] == dt.date(2026, 3, 4) and r["apt_rut"] == "12000000"
    assert [k for k, v in regs.items() if v["retirado"]] == ["10000022"]   # el alumno i=3


def test_sin_fila_de_bandas(tmp_path):
    regs, inf = leer_planilla(crear(tmp_path / "p.xlsx", banda=False))
    assert inf["fila_encabezado"] == 1 and len(regs) == 12


def test_hoja_con_otro_nombre(tmp_path):
    regs, inf = leer_planilla(crear(tmp_path / "p.xlsx", hoja="Hoja1"))
    assert inf["hoja"] == "Hoja1" and len(regs) == 12


def test_columnas_borradas_no_rompen(tmp_path):
    quitar = {"Sexo", "Fecha Nacimiento", "Dígito Verificador estudiante", "Nombre completo del Apoderado Titular",
              "RUT Apoderado Titular", "Teléfono Apoderado Titular", "Fecha de Matrícula"}
    headers = [h for h in BASE if h not in quitar]
    regs, inf = leer_planilla(crear(tmp_path / "p.xlsx", headers=headers, mapa=headers))
    assert inf["utilizable"] and len(regs) == 12
    for faltante in ("sexo", "fecha_nacimiento", "apt_nombre", "fecha_matricula"):
        assert faltante in inf["faltantes_opcionales"]
    assert regs["10000001"]["sexo"] is None and regs["10000001"]["fecha_matricula"] is None
    assert regs["10000001"]["nombres"] == "Nombre0"


def test_columnas_reordenadas_y_extra_y_vacia(tmp_path):
    headers = ["Observaciones del colegio", "Curso", None, "Nombres", "RUT estudiante", "Beca interna", "Apellido paterno"]
    alumnos = _alumnos()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Nomina"
    ws.append(headers)
    for a in alumnos:
        ws.append(["texto libre", a["curso"], None, a["nombres"], a["cuerpo"], "si", a["pat"]])
    ws.append(["TOTAL", None, None, None, None, None, None])      # fila de totales
    ruta = tmp_path / "p.xlsx"
    wb.save(ruta)
    regs, inf = leer_planilla(ruta)
    assert inf["utilizable"] and len(regs) == 12
    assert regs["10000008"]["curso"] == "5° Básico A"
    assert "Observaciones del colegio" in inf["no_reconocidas"]


def test_rut_con_dv_dentro_de_la_celda_y_encabezado_renombrado(tmp_path):
    headers = ["Nombres", "Apellido paterno", "Run alumno", "Curso"]
    alumnos = _alumnos()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for a in alumnos:
        ws.append([a["nombres"], a["pat"], f"{a['cuerpo'][:2]}.{a['cuerpo'][2:5]}.{a['cuerpo'][5:]}-{a['dv']}", a["curso"]])
    ruta = tmp_path / "p.xlsx"
    wb.save(ruta)
    regs, inf = leer_planilla(ruta)
    assert len(regs) == 12 and inf["dv_invalidos"] == []
    assert "10000001" in regs


def test_sin_encabezado_de_rut_se_busca_por_contenido(tmp_path):
    headers = ["Nombres", "Apellido paterno", "Identificación", "Curso"]
    alumnos = _alumnos()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for a in alumnos:
        ws.append([a["nombres"], a["pat"], a["cuerpo"], a["curso"]])
    ruta = tmp_path / "p.xlsx"
    wb.save(ruta)
    regs, inf = leer_planilla(ruta)
    assert len(regs) == 12
    assert inf["columnas"]["run"]["metodo"] == "contenido"


def test_dv_invalido_se_reporta_sin_descartar(tmp_path):
    alumnos = _alumnos()
    alumnos[2]["dv"] = "9" if alumnos[2]["dv"] != "9" else "8"
    regs, inf = leer_planilla(crear(tmp_path / "p.xlsx", alumnos=alumnos))
    assert len(regs) == 12 and inf["dv_invalidos"] == [alumnos[2]["cuerpo"]]


def test_celdas_corruptas_y_repetidos(tmp_path):
    alumnos = _alumnos()
    alumnos[1]["nac"] = "esto no es fecha"
    alumnos.append(dict(alumnos[0]))                              # RUT repetido
    regs, inf = leer_planilla(crear(tmp_path / "p.xlsx", alumnos=alumnos))
    assert len(regs) == 12 and inf["duplicados"] == ["10000001"] and inf["fechas_invalidas"] == 1
    assert regs[alumnos[1]["cuerpo"]]["fecha_nacimiento"] is None


def test_filas_sin_rut_se_omiten(tmp_path):
    alumnos = _alumnos()
    extra = [[None, "Sin", "Rut", "Nadie"] + [None] * 12]
    regs, inf = leer_planilla(crear(tmp_path / "p.xlsx", alumnos=alumnos, extra_filas=extra))
    assert len(regs) == 12 and inf["filas_sin_run_con_datos"] == 1


def test_archivo_irrecuperable_no_lanza_excepcion(tmp_path):
    ruta = tmp_path / "danado.xlsx"
    ruta.write_bytes(b"esto no es un excel")
    regs, inf = leer_planilla(ruta)
    assert regs == {} and not inf["utilizable"] and "no se pudo abrir" in inf["motivo"]


def test_hoja_sin_datos_utiles(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.append(["Hola", "esto", "no", "es", "una", "nomina"])
    ruta = tmp_path / "x.xlsx"
    wb.save(ruta)
    regs, inf = leer_planilla(ruta)
    assert regs == {} and not inf["utilizable"] and inf["motivo"]


def test_planilla_sin_nombres_ni_curso_no_es_utilizable(tmp_path):
    headers = ["Identificación", "Fecha Nacimiento", "Sexo"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for a in _alumnos():
        ws.append([a["cuerpo"], a["nac"], a["sexo"]])
    ruta = tmp_path / "p.xlsx"
    wb.save(ruta)
    regs, inf = leer_planilla(ruta)
    assert regs == {} and not inf["utilizable"]
