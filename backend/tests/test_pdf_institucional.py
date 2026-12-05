"""PDF institucional: certificados sin marca de agua, con QR, sello de firma electrónica simple y leyenda legal."""
import pytest

pymupdf = pytest.importorskip("pymupdf")

from services import pdf_institucional as inst
from services.pdf_service import generar_certificado_pdf

DATOS = dict(anio=2027, nombre_colegio="Liceo Bicentenario Marítimo (RBD 1520)", nombre_completo="Ana Pérez Soto",
             rut="12.345.678-5", curso="1° Medio A", domicilio="Calle Falsa 123", nombre_apoderado="Luisa Soto",
             rut_apoderado="9.876.543-2", fecha_nacimiento="2010-05-01", telefono_apoderado="1", correo_apoderado="a@b.cl",
             rbd_colegio="1520")
CODIGO = "RGM-ABCD-EFGH-JKMN"


def _doc(tipo, codigo=CODIGO):
    buf, titulo = generar_certificado_pdf(DATOS, tipo, codigo)
    datos = buf.getvalue()
    assert datos.startswith(b"%PDF")
    return pymupdf.open(stream=datos, filetype="pdf"), titulo


@pytest.mark.parametrize("tipo", ["MATRICULA", "RETIRO", "CAMBIO_CURSO", "COMPROBANTE_INGRESO"])
def test_todos_los_tipos_generan_con_sello_leyenda_y_codigo(tipo):
    doc, titulo = _doc(tipo)
    texto = doc[0].get_text()
    assert titulo and "FIRMA ELECTRÓNICA SIMPLE" in texto
    assert CODIGO in texto and "Ley N° 21.180" in texto and "Ley N° 19.799" in texto
    assert "Huella SHA-256" in texto


def test_certificado_dice_direccion_y_establecimiento_sin_timbre():
    doc, _ = _doc("MATRICULA")
    texto = doc[0].get_text()
    assert "Dirección" in texto and "LICEO BICENTENARIO MARÍTIMO" in texto
    assert "TIMBRE" not in texto.upper()


def test_negritas_en_datos_clave():
    doc, _ = _doc("MATRICULA")
    negritas = set()
    for bloque in doc[0].get_text("dict")["blocks"]:
        for linea in bloque.get("lines", []):
            for span in linea["spans"]:
                if "bold" in span["font"].lower():
                    negritas.add(span["text"].strip())
    texto = " ".join(negritas)
    for esperado in ("ANA PÉREZ SOTO", "12.345.678-5", "1° MEDIO", "2027", "LUISA SOTO"):
        assert esperado in texto


def test_tres_imagenes_logos_y_sello_sin_marca_de_agua():
    doc, _ = _doc("MATRICULA")
    imagenes = doc[0].get_images(full=True)
    # Mineduc y logo E02 (encabezado) y sello circular de firma. El QR es vector; no hay marca de agua grande.
    assert len(imagenes) == 3
    for info in doc[0].get_image_info():
        assert info["bbox"][2] - info["bbox"][0] < 200  # la marca de agua medía 450 pt de ancho y se eliminó
    assert len(doc[0].get_drawings()) > 100  # el QR genera cientos de rectángulos


def test_sin_codigo_no_hay_qr_ni_sello():
    doc, _ = _doc("MATRICULA", codigo=None)
    texto = doc[0].get_text()
    assert "FIRMA ELECTRÓNICA SIMPLE" not in texto and "Escanee para verificar" not in texto
    assert "Ley N° 21.180" in texto
    assert len(doc[0].get_drawings()) < 20


def test_url_de_verificacion_y_huella():
    assert inst.url_verificacion(CODIGO).endswith(f"/verificar?c={CODIGO}")
    h1 = inst.huella_datos(DATOS, "MATRICULA", CODIGO)
    assert len(h1) == 64 and h1 == inst.huella_datos(dict(DATOS), "MATRICULA", CODIGO)
    assert h1 != inst.huella_datos(DATOS, "RETIRO", CODIGO)


def test_logo_establecimiento_es_extension_sin_efecto():
    assert inst.logo_establecimiento(17) is None


def test_libro_pdf_usa_pie_institucional():
    from services import libro_matricula_service as libro
    filas = [{clave: "x" for clave, _ in libro.LIBRO_COLUMNAS}]
    buf = libro.generar_pdf_libro(filas, {"establecimiento_texto": "Liceo", "emitido": "hoy", "usuario": "u"})
    doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    texto = doc[0].get_text()
    assert "SERVICIO LOCAL DE EDUCACIÓN PÚBLICA VALPARAÍSO" in texto and "0030/2021" in texto
    assert len(doc[0].get_images()) == 1


def test_leyenda_cita_el_decreto_10_de_2023_y_cabe_sobre_el_logo():
    from reportlab.platypus import Paragraph
    assert "Decreto N° 10 de 2023" in inst.LEYENDA_LEGAL
    doc, _ = _doc("MATRICULA")
    assert "Decreto N° 10 de 2023" in " ".join(doc[0].get_text().split())
    st = inst.estilo("ley", tam=6.2, color=(0.3, 0.3, 0.3), alinear=4)
    _, alto = Paragraph(inst.LEYENDA_LEGAL, st).wrap(595.27 - 100, 100)
    assert 68 - alto > 6 + 100 * 1223 / 3862  # termina por encima del logo (y=6 + alto del logo)