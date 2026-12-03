"""Exportación de la grilla de asistencia a Excel y CSV: cabeceras y filas."""
import io

import openpyxl

from services import asistencia_diaria_service as svc

GRILLA = {
    "id_curso": 5, "curso": "1° Medio A", "anio": 2027, "mes": 5, "mes_nombre": "Mayo",
    "dias": [{"dia": d} for d in range(1, 32)],
    "dias_trabajados_mes": 20,
    "alumnos": [
        {"id_estudiante": 1, "run": "11111111-1", "nombre": "Pérez Soto, Ana", "celdas": ["NL"] * 2 + ["P"] * 28 + ["A"],
         "presentes": 28, "ausentes": 1, "sin_asistencia": 0, "dias_trabajados": 29, "porcentaje": 96.6},
        {"id_estudiante": 2, "run": None, "nombre": "Rojas, Luis", "celdas": ["NM"] * 31,
         "presentes": 0, "ausentes": 0, "sin_asistencia": 0, "dias_trabajados": 0, "porcentaje": None},
    ],
}


def test_excel_cabeceras_y_filas():
    wb = openpyxl.load_workbook(svc.exportar_grilla_excel(GRILLA))
    ws = wb.active
    assert ws["A1"].value == "Asistencia Mayo 2027 - 1° Medio A"
    cab = [c.value for c in ws[3]]
    assert cab[:3] == ["N°", "RUN", "Nombre"]
    assert cab[3:34] == [str(d) for d in range(1, 32)]
    assert cab[34:] == ["Días trabajados", "Asistentes", "% asistencia"]
    fila1 = [c.value for c in ws[4]]
    assert fila1[:3] == [1, "11111111-1", "Pérez Soto, Ana"]
    assert fila1[3:5] == ["NL", "NL"] and fila1[33] == "A"
    assert fila1[34:] == [29, 28, 96.6]
    fila2 = [c.value for c in ws[5]]
    assert fila2[1] is None or fila2[1] == ""
    assert fila2[34:] == [0, 0, None] or fila2[36] in (None, "")
    assert ws.max_row == 5


def test_csv_cabeceras_filas_y_bom():
    datos = svc.exportar_grilla_csv(GRILLA).getvalue()
    assert datos.startswith(b"\xef\xbb\xbf")
    lineas = datos.decode("utf-8-sig").splitlines()
    assert lineas[0] == "Asistencia Mayo 2027 - 1° Medio A"
    assert "Días trabajados del mes: 20" in lineas[1]
    cab = lineas[2].split(";")
    assert cab[:3] == ["N°", "RUN", "Nombre"] and cab[-3:] == ["Días trabajados", "Asistentes", "% asistencia"]
    assert len(cab) == 3 + 31 + 3
    f1 = lineas[3].split(";")
    assert f1[:3] == ["1", "11111111-1", "Pérez Soto, Ana"] and f1[-3:] == ["29", "28", "96.6"]
    f2 = lineas[4].split(";")
    assert f2[-1] == "" and f2[-3] == "0"
    assert len(lineas) == 5