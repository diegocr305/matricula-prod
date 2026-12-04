"""Genera PDF de muestra con DATOS FICTICIOS (certificado, acta cerrada y memorandum).
No usa base de datos ni correo. Las salidas NO se versionan.

Uso (desde backend/):  python produccion/generar_muestras_documentos.py <carpeta_salida>
Opcional: --png convierte cada PDF a PNG con pymupdf para revisarlo visualmente.
"""
import argparse
import os
import sys
from datetime import datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(AQUI, "..")))

import reglas_documental as reglas  # noqa: E402
from services.pdf_documento_service import generar_pdf_documento  # noqa: E402
from services.pdf_service import generar_certificado_pdf  # noqa: E402

CODIGO_CERT = "RGM-7K2M-9QX4-AB3D"
CODIGO_ACTA = "RGM-3H8P-1WN5-ZC6T"
CODIGO_MEMO = "RGM-5R4E-8JY2-KD7V"


def _datos_certificado() -> dict:
    return {
        "anio": 2027, "nombre_colegio": "Liceo Bicentenario Marítimo de Valparaíso (Ficticio)",
        "nombre_completo": "Alumno Ficticio de Prueba", "rut": "11.111.111-1", "curso": "3° Medio A",
        "domicilio": "Calle Ficticia 123, Valparaíso", "nombre_apoderado": "Apoderada Ficticia de Prueba",
        "rut_apoderado": "22.222.222-2", "fecha_nacimiento": "2010-05-04", "telefono_apoderado": "+56 9 0000 0000",
        "correo_apoderado": "apoderado@example.com", "rbd_colegio": "1520",
        "fecha_matricula": "2027-03-01", "usuario_ejecutor": "Funcionario Ficticio",
    }


def _firmantes() -> list:
    ahora = datetime(2027, 4, 12, 10, 30)
    return [
        {"nombre": "Docente Ficticio Uno", "rol_firma": "Redactor", "via": "mineduc", "firmado_en": ahora, "estado": "firmado"},
        {"nombre": "Directora Ficticia Dos", "rol_firma": "Director/a", "via": "mineduc", "firmado_en": ahora, "estado": "firmado"},
    ]


def _base(tipo: str, contenido: dict, folio: str) -> dict:
    return {
        "tipo": tipo, "contenido": contenido, "folio_texto": folio, "anio": 2027,
        "nombre_establecimiento": "Liceo Bicentenario Marítimo de Valparaíso (Ficticio)", "rbd": "1520",
        "estado": "firmado", "huella_contenido": reglas.huella_contenido(contenido), "es_adenda": False,
    }


def generar(carpeta: str) -> list:
    os.makedirs(carpeta, exist_ok=True)
    acta = _base("acta_entrevista_apoderado", {
        "fecha": "2027-04-12", "hora_inicio": "10:00", "hora_termino": "10:45", "lugar": "Oficina de Inspectoría",
        "asistentes": [{"nombre": "Apoderada Ficticia de Prueba", "cargo": "Apoderada"}, "Docente Ficticio Uno (Profesor jefe)"],
        "temas": [{"titulo": "Asistencia", "desarrollo": "Se conversa sobre las inasistencias del último mes y sus causas."},
                  "Plan de apoyo pedagógico"],
        "acuerdos": [{"descripcion": "Enviar justificativos médicos.", "responsable": "Apoderada", "plazo": "2027-04-26"},
                     {"descripcion": "Seguimiento semanal de asistencia.", "responsable": "Profesor jefe", "plazo": "2027-05-31"}],
        "observaciones": "Documento de muestra con datos ficticios.",
    }, "ACT-ENT-1520-2027-0001")
    memo = _base("memorandum", {
        "remitente": "Dirección, Liceo Bicentenario Marítimo (Ficticio)", "materia": "Calendario de reuniones de apoderados",
        "fecha": "2027-04-13", "cuerpo": "Se informa que las reuniones de apoderados del primer semestre se realizarán según el calendario adjunto.",
        "destinatarios": [{"nombre": "Docentes de 3° Medio"}], "copias": [{"nombre": "UATP SLEP Valparaíso"}],
    }, "MEM-1520-2027-0001")
    salidas = [
        ("certificado.pdf", generar_certificado_pdf(_datos_certificado(), "MATRICULA", CODIGO_CERT)[0]),
        ("acta.pdf", generar_pdf_documento(acta, _firmantes(), codigo=CODIGO_ACTA)),
        ("memorandum.pdf", generar_pdf_documento(memo, _firmantes()[:1], codigo=CODIGO_MEMO)),
    ]
    rutas = []
    for nombre, contenido in salidas:
        if hasattr(contenido, "getvalue"):
            contenido = contenido.getvalue()
        ruta = os.path.join(carpeta, nombre)
        with open(ruta, "wb") as f:
            f.write(contenido)
        rutas.append(ruta)
    return rutas


def a_png(rutas: list) -> list:
    import pymupdf
    pngs = []
    for ruta in rutas:
        with pymupdf.open(ruta) as pdf:
            for i, pagina in enumerate(pdf, start=1):
                salida = f"{os.path.splitext(ruta)[0]}_p{i}.png"
                pagina.get_pixmap(dpi=110).save(salida)
                pngs.append(salida)
    return pngs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("carpeta")
    ap.add_argument("--png", action="store_true")
    args = ap.parse_args()
    rutas = generar(args.carpeta)
    for r in rutas + (a_png(rutas) if args.png else []):
        print(r)


if __name__ == "__main__":
    main()
