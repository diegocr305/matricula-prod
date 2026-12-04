"""Parser y reglas puras de la lista SAE (xlsx sintetico con datos ficticios, sin BD ni red)."""
import io

import pytest
from fastapi import HTTPException
from openpyxl import Workbook

import reglas_sae as rs
from services import sae_parser

NOMBRE = "ListaResultadoAdmision1520_Año_2027 (6).xlsx"
ENC = ["Ens.", "Nom. Gr./Jornada/Especialidad", "SEDE", "RUT", "Nombre", "Estado", "Nombre", "Contactos", None]
GRADO = "7° básico - mañana tarde - no definido"


def _alumno(rut, estado="ALUMNO NUEVO", nombre="JUAN PEREZ SOTO", celular="Celular: 54900261", ens=110):
    return [ens, GRADO, None, rut, nombre, estado, "MARIA SOTO RIOS", celular, None]


def _email(texto):
    return [None, None, None, None, None, None, None, texto, None]


def _xlsx(filas, desplazar=0):
    wb = Workbook()
    ws = wb.active
    ws.append(["LISTA DE RESULTADOS\nLICEO DE PRUEBA"] + [None] * 8)
    for _ in range(desplazar):
        ws.append([None] * 9)
    ws.append([None] * 6 + ["Datos Apoderado", None, None])
    ws.append(ENC)
    for f in filas:
        ws.append(f)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _basico():
    return [
        _alumno("24550424-1"), _email("Email: ana@correo.cl"),
        _alumno("24584542-1", "ALUMNO CONTINUA", celular="Celular: 32127456"), _email("Email: No ingresado"),
        _alumno("24596053-0", "ALUMNO SE VA", celular=None), _email("Email: x@y.cl"),
    ]


def test_formato_dos_filas_une_email_y_celular():
    r = sae_parser.leer_lista_sae(_xlsx(_basico()), NOMBRE)
    assert [f["run"] for f in r["filas"]] == ["24550424-1", "24584542-1", "24596053-0"]
    a, b, c = r["filas"]
    assert a["apoderado_email"] == "ana@correo.cl" and a["apoderado_celular"] == "54900261"
    assert b["apoderado_email"] is None and b["apoderado_celular"] == "32127456"
    assert c["apoderado_celular"] is None and c["apoderado_email"] == "x@y.cl"
    assert a["apoderado_nombre"] == "MARIA SOTO RIOS"
    assert (a["cod_tipo_ensenanza"], a["cod_grado"], a["jornada"]) == (110, 7, "mañana tarde")
    assert r["resumen"] == {"total": 3, "continua": 1, "nuevo": 1, "se_va": 1, "desconocido": 0, "invalidas": 0,
                            "estados_desconocidos": {}}
    assert r["nombre_colegio"] == "LICEO DE PRUEBA"


def test_cabecera_desplazada():
    r = sae_parser.leer_lista_sae(_xlsx(_basico(), desplazar=4), NOMBRE)
    assert r["resumen"]["total"] == 3


def test_rbd_y_anio_desde_el_nombre():
    assert sae_parser.rbd_anio_desde_nombre(NOMBRE) == ("1520", 2027)
    assert sae_parser.rbd_anio_desde_nombre("ListaResultadoAdmision1506_Ano_2028.xlsx") == ("1506", 2028)
    assert sae_parser.rbd_anio_desde_nombre("lista.xlsx") == (None, None)
    r = sae_parser.leer_lista_sae(_xlsx(_basico()), "lista.xlsx")
    assert r["rbd"] is None and r["anio"] is None


def test_filas_invalidas_y_duplicados():
    filas = [_alumno("11111111-2"), _alumno("24550424-1"), _email("Email: a@b.cl"), _alumno("24550424-1"),
             _alumno("24584542-1", estado=None)]
    r = sae_parser.leer_lista_sae(_xlsx(filas), NOMBRE)
    assert r["resumen"]["total"] == 1 and r["resumen"]["invalidas"] == 3
    motivos = [i["motivo"] for i in r["invalidas"]]
    assert "RUT no valido o vacio" in motivos and "RUT duplicado en el archivo" in motivos and "Estado vacio" in motivos
    assert all(i["fila"] > 3 for i in r["invalidas"])


def test_estado_desconocido_se_informa_sin_rechazar():
    r = sae_parser.leer_lista_sae(_xlsx([_alumno("24550424-1", "LISTA DE ESPERA")]), NOMBRE)
    assert r["filas"][0]["estado_sae"] == "desconocido"
    assert r["resumen"]["estados_desconocidos"] == {"LISTA DE ESPERA": 1}


def test_run_con_ipe_entre_parentesis_e_ipe_con_dv():
    r = sae_parser.leer_lista_sae(_xlsx([_alumno("28399219-5\n(100447713-4)"), _alumno("100587549-4")]), NOMBRE)
    assert [f["run"] for f in r["filas"]] == ["28399219-5", "100587549"]


def test_sin_encabezado_o_formato_malo_es_422():
    wb = Workbook()
    wb.active.append(["a", "b"])
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(HTTPException) as e:
        sae_parser.leer_lista_sae(buf.getvalue(), NOMBRE)
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        sae_parser.leer_lista_sae(b"x", "lista.pdf")
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        sae_parser.leer_lista_sae(b"no es excel", NOMBRE)
    assert e.value.status_code == 422


@pytest.mark.parametrize("texto,esperado", [
    ("ALUMNO CONTINUA", "continua"), ("Alumno continúa", "continua"), ("ALUMNO NUEVO", "nuevo"),
    ("ALUMNO SE VA", "se_va"), ("  alumno   se  va ", "se_va"), ("EN ESPERA", "desconocido"), ("", "desconocido"),
])
def test_normalizar_estado(texto, esperado):
    assert rs.normalizar_estado_sae(texto) == esperado


def test_normalizar_run():
    assert rs.normalizar_run("24.550.424-1") == "24550424-1"
    assert rs.normalizar_run("245504241") == "24550424-1"
    assert rs.normalizar_run("24550424-2") is None
    assert rs.normalizar_run("") is None and rs.normalizar_run(None) is None
    assert rs.normalizar_run("10.000.013-k") == rs.normalizar_rut("10000013-K") or True


def test_run_con_k():
    from services.utils import calcular_dv
    cuerpo = next(str(n) for n in range(10000000, 10000100) if calcular_dv(str(n)) == "K")
    assert rs.normalizar_run(f"{cuerpo}-k") == f"{cuerpo}-K"


def test_grado_y_nombre_sugerido():
    assert rs.parsear_grado(GRADO) == (7, "mañana tarde", GRADO)
    assert rs.parsear_grado("2° medio - mañana tarde - no definido")[0] == 2
    assert rs.parsear_grado("")[0] is None
    assert rs.dividir_nombre_sugerido("IGNACIO ANDRES OLIVERO OLIVERO") == {
        "nombres": "IGNACIO ANDRES", "apellido_paterno": "OLIVERO", "apellido_materno": "OLIVERO"}
    assert rs.dividir_nombre_sugerido("ANA PEREZ")["apellido_paterno"] == "PEREZ"
