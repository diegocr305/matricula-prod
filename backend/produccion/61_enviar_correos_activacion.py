"""Envia los correos de la activacion centralizada 2027 (generados por 60_activacion_centralizada_2027.py en
salida/08_correos_activacion_pendientes.json) a los Directores/as cuyo establecimiento tuvo cambios de capacidad o regimen.
Correr en el SERVIDOR (necesita SMTP). DRY-RUN por defecto; --apply envia; --solo-a CORREO envia todo a un correo de prueba."""
import argparse
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
from dotenv import load_dotenv
load_dotenv(os.path.join(AQUI, "..", ".env"))

RUTA = os.path.join(AQUI, "..", "..", "csv pruebas", "declaracion_cupos_2027", "salida", "08_correos_activacion_pendientes.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--solo-a", default="")
    ap.add_argument("--archivo", default=RUTA)
    a = ap.parse_args()
    from config import FRONTEND_URL
    from services import correo_limitador
    from services.email_html import construir_correo, Bloque, _a_texto
    datos = json.load(open(a.archivo, encoding="utf-8"))
    for d in datos:
        destinos = [a.solo_a] if a.solo_a else d["correos_directores"]
        msg = construir_correo(
            asunto=f"Cupos 2027 actualizados según la declaración del Mineduc - {d['colegio']}",
            destinatarios=destinos, titulo="Cupos 2027 actualizados",
            parrafos=[d["colegio"],
                      "El proceso de matrícula 2027 de su establecimiento quedó activo. Sus cupos se cargaron según la "
                      "Declaración de Cupos oficial del Ministerio de Educación (comprobante final SAE 2026-2027) y el "
                      "régimen del calendario quedó semestral.",
                      "Algunos datos que estaban registrados en la plataforma fueron reemplazados. Revíselos y, si algún cupo "
                      "no corresponde, corríjalo en Proceso de matrícula > Cursos y cupos indicando el motivo."],
            boton=("Revisar cursos y cupos", f"{FRONTEND_URL}/proceso-anual?paso=cursos&anio=2027"),
            bloques=[Bloque(_h := (d["correo_html"]), _a_texto(_h))])
        print(d["colegio"], "->", destinos)
        if a.apply:
            correo_limitador.enviar(msg, urgente=False)
    print("ENVIADOS" if a.apply else "DRY-RUN: no se envio nada.")


if __name__ == "__main__":
    main()
