"""Comunicado del cierre del SAE (23-12-2026) a Directores/as y Matriculadores de los colegios con lista SAE vigente 2027.
  * Campana: un aviso tipo 'cierre_sae' por usuario (no se repite si ya lo tiene). Se marca leido solo al abrir la campana.
  * Correo: uno por persona, una sola vez (--correos; correr en el SERVIDOR, necesita SMTP). --solo-a CORREO para probar.
DRY-RUN por defecto; --apply escribe avisos (y envia correos si --correos)."""
import argparse
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
from dotenv import load_dotenv
load_dotenv(os.path.join(AQUI, "..", ".env"))
import psycopg2

ANIO = 2027
TIPO = "cierre_sae"
TITULO = "Terminó el período SAE: ingresos nuevos por «Anótate en la lista»"
MENSAJE = ("Desde hoy, 23 de diciembre, terminó el período del SAE. Los ingresos de estudiantes nuevos al establecimiento son por "
           "«Anótate en la lista». Al matricular, el sistema les pedirá declarar que el estudiante figura en la lista final del "
           "proceso. Si la matrícula ya estaba registrada en papel antes de hoy, elijan la opción «Matrícula acordada antes del "
           "cierre del SAE» e indiquen la fecha. Los estudiantes que continúan en el establecimiento renuevan como siempre.")
ENLACE = "/matriculas"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--correos", action="store_true")
    ap.add_argument("--solo-a", default="")
    a = ap.parse_args()
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = con.cursor()
    cur.execute("""
        SELECT DISTINCT u.id_usuario, lower(u.email_institucional), e.nombre
        FROM matriculas.sae_carga c
        JOIN matriculas.establecimiento e ON e.id_establecimiento = c.id_establecimiento
        JOIN matriculas.acceso_establecimiento ac ON ac.id_establecimiento = c.id_establecimiento AND ac.activo
        JOIN matriculas.usuario u ON lower(u.email_institucional) = lower(ac.correo) AND u.activo
        WHERE c.anio = %s AND c.estado = 'vigente' AND lower(ac.rol) IN ('colegio', 'director', 'matriculador')
    """, (ANIO,))
    dest = cur.fetchall()
    cur.execute("SELECT id_usuario FROM matriculas.aviso_usuario WHERE tipo = %s", (TIPO,))
    ya = {r[0] for r in cur.fetchall()}
    nuevos = [d for d in dest if d[0] not in ya]
    correos = sorted({d[1] for d in dest if d[1]})
    print(f"Destinatarios: {len(dest)} usuarios ({len(correos)} correos) en {len({d[2] for d in dest})} colegios; avisos nuevos: {len(nuevos)}")
    if not a.apply:
        con.rollback()
        print("DRY-RUN: no se escribio nada.")
        return
    for id_u, _, _ in nuevos:
        cur.execute("INSERT INTO matriculas.aviso_usuario (id_usuario, tipo, titulo, mensaje, enlace) VALUES (%s,%s,%s,%s,%s)",
                    (id_u, TIPO, TITULO, MENSAJE, ENLACE))
    con.commit()
    print(f"Avisos creados: {len(nuevos)}")
    if not a.correos:
        print("Correos NO enviados (use --correos en el servidor).")
        return
    from config import FRONTEND_URL
    from services import correo_limitador
    from services.email_html import construir_correo
    lista = [a.solo_a] if a.solo_a else correos
    for c in lista:
        msg = construir_correo(
            asunto="Cierre del período SAE: ingresos nuevos por «Anótate en la lista»", destinatarios=c,
            titulo="Terminó el período del SAE",
            parrafos=["Desde hoy, 23 de diciembre, terminó el período del Sistema de Admisión Escolar (SAE).",
                      "Los ingresos de estudiantes nuevos al establecimiento son por «Anótate en la lista». Al matricular, el "
                      "sistema les pedirá declarar que el estudiante figura en la lista final del proceso.",
                      "Si la matrícula ya estaba registrada en papel antes de hoy, elijan la opción «Matrícula acordada antes "
                      "del cierre del SAE» e indiquen la fecha.",
                      "Los estudiantes que continúan en el establecimiento renuevan como siempre."],
            boton=("Ir a Admisión Escolar", f"{FRONTEND_URL}/matriculas"))
        correo_limitador.enviar(msg, urgente=False)
    print(f"Correos enviados: {len(lista)}")


if __name__ == "__main__":
    main()
