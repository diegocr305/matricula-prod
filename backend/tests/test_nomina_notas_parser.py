"""Parser de la nómina de calificaciones SIGE (HTML con extensión .xls)."""
from decimal import Decimal
from pathlib import Path

import pytest

from services.nomina_notas_parser import parsear_nomina

ENCABEZADO = ["Año", "RBD", "Run", "Dígito Ver.", "Nombres", "Apellido Paterno", "Apellido Materno", "Cod Tipo Enseñanza",
              "Desc Tipo Enseñanza", "Cod Grado", "Desc Grado", "Letra Curso", "Cod. Subsector", "Desc Subsector",
              "Alumno Eximido", "Nota Conceptual", "Calificación"]


def _fila(run="12345678", dv="9", subsector=11224, eximido="", conceptual="", nota="5.5", letra="A"):
    return [2025, 1520, run, dv, "ANA", "PEREZ", "SOTO", 310, "Media HC", 4, "4° medio", letra, subsector, "LENGUA",
            eximido, conceptual, nota]


def _html(filas, encabezado=ENCABEZADO):
    ths = "".join(f'<th scope="col">{c}</th>' for c in encabezado)
    trs = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in f) + "</tr>" for f in filas)
    return f"<html><body><table border='1'><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table></body></html>"


def _archivo(tmp_path, filas, encabezado=ENCABEZADO):
    p = tmp_path / "nomina.xls"
    p.write_bytes(_html(filas, encabezado).encode("latin-1"))  # SIGE entrega latin-1
    return p


def test_nota_decimal_con_punto_y_con_coma(tmp_path):
    r = parsear_nomina(_archivo(tmp_path, [_fila(nota="5.5"), _fila(subsector=2, nota="6,8")]))
    assert not r["errores"]
    assert [f["nota"] for f in r["filas"]] == [Decimal("5.5"), Decimal("6.8")]


def test_conceptual_se_guarda_como_concepto_y_nunca_como_nota_cero(tmp_path):
    r = parsear_nomina(_archivo(tmp_path, [_fila(conceptual="MB", nota="0")]))
    assert not r["errores"]
    f = r["filas"][0]
    assert f["nota"] is None and f["concepto"] == "MB"
    assert r["conceptuales"] == 1
    assert all(x["nota"] != 0 for x in r["filas"])


def test_eximido_si_no(tmp_path):
    r = parsear_nomina(_archivo(tmp_path, [_fila(eximido="SI", nota="0"), _fila(subsector=2, eximido="NO", nota="4.0")]))
    assert not r["errores"]
    assert r["filas"][0]["eximido"] is True and r["filas"][0]["nota"] is None
    assert r["filas"][1]["eximido"] is False and r["filas"][1]["nota"] == Decimal("4.0")
    assert r["eximidos"] == 1


def test_run_normalizado_con_digito_verificador(tmp_path):
    r = parsear_nomina(_archivo(tmp_path, [_fila(run="9876543", dv="k")]))
    assert r["filas"][0]["run"] == "9876543-K"


def test_duplicado_alumno_subsector_es_error_y_no_se_incluye(tmp_path):
    r = parsear_nomina(_archivo(tmp_path, [_fila(), _fila(nota="6.0")]))
    assert len(r["filas"]) == 1
    assert len(r["errores"]) == 1 and "duplicado" in r["errores"][0]["motivo"]


def test_filas_invalidas_se_informan_sin_lanzar_excepcion(tmp_path):
    r = parsear_nomina(_archivo(tmp_path, [
        _fila(nota="9.5", subsector=1),            # fuera de rango
        _fila(nota="abc", subsector=2),            # no numérica
        _fila(nota="0", subsector=3),              # sin nota, sin concepto, no eximido
        _fila(conceptual="ZZ", nota="0", subsector=4),  # concepto desconocido
        _fila(subsector=5),                        # válida
    ]))
    assert len(r["filas"]) == 1 and len(r["errores"]) == 4
    assert r["total_leidas"] == 5


def test_faltan_columnas_obligatorias(tmp_path):
    with pytest.raises(ValueError, match="Faltan columnas"):
        parsear_nomina(_archivo(tmp_path, [[1, 2]], encabezado=["Año", "RBD"]))


def test_acepta_encabezados_dañados_por_la_codificacion(tmp_path):
    p = tmp_path / "n.xls"
    p.write_bytes(_html([_fila()]).encode("utf-8"))  # leído como utf-8
    assert len(parsear_nomina(p)["filas"]) == 1


EJEMPLO = Path(__file__).resolve().parents[2] / "csv pruebas" / "libro-digital" / "sige-web-service" / "acta-notas" / "nomina_calificaciones2025_310 (3).xls"
EJEMPLO_PRINCIPAL = Path(__file__).resolve().parents[4] / "csv pruebas" / "libro-digital" / "sige-web-service" / "acta-notas" / "nomina_calificaciones2025_310 (3).xls"


@pytest.mark.skipif(not (EJEMPLO.exists() or EJEMPLO_PRINCIPAL.exists()), reason="archivo de ejemplo no disponible")
def test_archivo_real_de_ejemplo():
    r = parsear_nomina(EJEMPLO if EJEMPLO.exists() else EJEMPLO_PRINCIPAL)
    assert len(r["filas"]) == 5107 and not r["errores"]
    assert r["alumnos"] == 465 and r["cursos"] == 17 and r["asignaturas"] == 32
    assert r["conceptuales"] == 370
    assert all(f["nota"] is None or f["nota"] >= 1 for f in r["filas"])