"""Genera el HTML y el texto de los informes semanales (UATP y Director/a) con DATOS FICTICIOS.
No usa base de datos ni correo. Las salidas NO se versionan.
Uso (desde backend/):  python produccion/generar_muestras_informes.py <carpeta_salida> [--plazo "22 de marzo"]
Escribe informe_uatp.html/.txt, informe_uatp_sin_historial.html, informe_director.html/.txt e informe_director_sin_historial.html.
"""
import argparse
import os
import sys
from datetime import date

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(AQUI, "..")))
import config  # noqa: E402
import reglas_informe as ri  # noqa: E402
from services import email_service  # noqa: E402


def _fila(i, nombre, estado, pro, mat, **kw):
    base = {"id_establecimiento": i, "rbd": str(1500 + i), "nombre": nombre, "estado": estado, "requiere_proceso": True,
            "estructura_confirmada": estado != "no_iniciado", "cursos_sin_capacidad": 0, "proyectados": pro,
            "matriculados_proyeccion": mat, "pendientes_firma": 12, "nuevos_sae_pendientes": 8, "por_confirmar": pro - mat,
            "pct_avance_proyectado": round(mat * 100.0 / pro, 1) if pro else None, "semaforo": "amarillo", "firmadas": 5,
            "accion_sugerida": "Revisar los pendientes de firma"}
    base.update(kw)
    return base


FILAS = [_fila(1, "Liceo Bicentenario Marítimo", "activo", 520, 310, semaforo="verde"),
         _fila(2, "Escuela Ficticia Playa Ancha", "activo", 410, 240, semaforo="verde"),
         _fila(3, "Liceo Ficticio Cerro Alegre", "activo", 380, 190, semaforo="amarillo", cursos_sin_capacidad=2),
         _fila(4, "Escuela Ficticia Barón", "no_iniciado", 300, 0, semaforo="rojo", estructura_confirmada=False),
         _fila(5, "Escuela Ficticia Placilla", "activo", 260, 20, semaforo="rojo", firmadas=0),
         _fila(6, "Liceo Ficticio Almendral", "en_configuracion", 350, 0, semaforo="rojo", estructura_confirmada=False),
         _fila(7, "Escuela Ficticia Rodelillo", "activo", 220, 150, semaforo="verde"),
         _fila(8, "Jardín Ficticio VTF", "activo", 60, 3, semaforo="verde", requiere_proceso=False)]
PREVIAS = {f["id_establecimiento"]: {"proyectados": f["proyectados"], "matriculados": max(f["matriculados_proyeccion"] - 12, 0)} for f in FILAS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("salida")
    ap.add_argument("--plazo", default="22 de marzo")
    args = ap.parse_args()
    os.makedirs(args.salida, exist_ok=True)
    corte = date(2027, 3, 8)
    base = "https://matricula.slepvalparaiso.gob.cl"
    enlaces = {"cursos": f"{base}/proceso-anual?paso=cursos&anio=2027", "revision": f"{base}/proceso-anual?paso=revision&anio=2027",
               "matriculas": f"{base}/matriculas", "oferta": f"{base}/oferta"}
    datos = {"anio": 2027, "colegios": FILAS}
    d3 = FILAS[2]
    director = ri.construir_resumen_director(d3, {"pendientes_firma_antiguos": 4, "variacion": ri.variacion([d3], PREVIAS, solo_proceso=False),
                                                  "cursos_pocas_vacantes": [{"curso": "1° Medio A", "capacidad": 40, "matriculados": 37, "vacantes": 3}]})
    sin_historial = ri.construir_resumen_director(d3, {"pendientes_firma_antiguos": 4})
    config.INFORME_FECHA_LIMITE_RENOVACION = args.plazo
    mensajes = {
        "informe_uatp": email_service.armar_informe_uatp("uatp@slepvalparaiso.cl", ri.construir_resumen_uatp(datos, PREVIAS), b"PK", 2027,
                                                         f"{base}/vista-ejecutiva?anio=2027", corte=corte),
        "informe_uatp_sin_historial": email_service.armar_informe_uatp("uatp@slepvalparaiso.cl", ri.construir_resumen_uatp(datos), b"PK", 2027,
                                                                       f"{base}/vista-ejecutiva?anio=2027", corte=corte),
        "informe_director": email_service.armar_informe_director("director@slepvalparaiso.cl", director, 2027, enlaces["revision"], enlaces, corte),
        "informe_director_sin_historial": email_service.armar_informe_director("director@slepvalparaiso.cl", sin_historial, 2027,
                                                                              enlaces["revision"], enlaces, corte),
    }
    for nombre, msg in mensajes.items():
        html = msg.get_body(("html",)).get_content()
        # el logo va por CID: en el navegador se ve la version con imagen bloqueada (texto alternativo), igual que en un cliente sin imagenes
        with open(os.path.join(args.salida, nombre + ".html"), "w", encoding="utf-8") as fh:
            fh.write(html)
        if "sin_historial" not in nombre:
            with open(os.path.join(args.salida, nombre + ".txt"), "w", encoding="utf-8") as fh:
                fh.write(msg["Subject"] + "\n\n" + msg.get_body(("plain",)).get_content())
        print("OK", nombre)


if __name__ == "__main__":
    main()
