# -*- coding: utf-8 -*-
"""
HERRAMIENTA 16: cambiar TEMPORALMENTE el perfil de una cuenta de TI para probar el sistema como
Director/a, Matriculador o Profesor jefe de un colegio, y volver a admin_slep al terminar.

Por qué existe: el login es solo con Google y TI (admin_slep) solo lee el Libro de clases. Para probar
la toma de asistencia y la firma sin crear cuentas nuevas en Workspace, se cambia el perfil de la
cuenta de TI y luego se restaura.

Cómo funciona:
  - Modo de colegio (director | matriculador | profesor-jefe): usuario.rol pasa al rol de colegio con
    id_establecimiento del colegio, y se activa (o crea) su fila en acceso_establecimiento con ese rol.
    El JWT se emite al hacer login: la PRIMERA vez hay que cerrar sesión y volver a entrar. Después,
    alternar entre director / matriculador / profesor-jefe rige en <= 30 s sin volver a entrar.
  - admin: usuario.rol vuelve a admin_slep con id_establecimiento NULL y se desactiva el acceso de
    colegio (y se borran sus cursos). Hay que cerrar sesión y volver a entrar.
DRY-RUN por defecto; --apply escribe. Todo queda en la auditoría de la base.

Uso (desde backend/):
    python produccion/16_perfil_pruebas.py --correo diego.cabrera@slepvalparaiso.cl --modo director --rbd 1520 --apply
    python produccion/16_perfil_pruebas.py --correo ... --modo profesor-jefe --rbd 1520 --anio 2026 --curso "1° Medio A" --apply
    python produccion/16_perfil_pruebas.py --correo ... --modo matriculador --rbd 1520 --apply
    python produccion/16_perfil_pruebas.py --correo ... --modo admin --apply
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
import psycopg2  # noqa: E402
from alcance_cursos import clave_curso, etiqueta_curso  # noqa: E402

ROLES = {"director": "Colegio", "matriculador": "Matriculador", "profesor-jefe": "Docente_Jefe"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--correo", required=True)
    ap.add_argument("--modo", required=True, choices=list(ROLES) + ["admin"])
    ap.add_argument("--rbd")
    ap.add_argument("--anio", type=int)
    ap.add_argument("--curso", action="append", default=[], help="repetible; solo profesor-jefe o matriculador")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    correo = a.correo.strip().lower()

    c = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = c.cursor()
    cur.execute("SET search_path TO matriculas, public")
    cur.execute("SELECT id_usuario, rol, id_establecimiento, activo FROM usuario WHERE lower(email_institucional) = %s", (correo,))
    u = cur.fetchone()
    if not u:
        sys.exit(f"No existe el usuario {correo}.")
    print(f"Antes: usuario {u}")

    if a.modo == "admin":
        cur.execute("UPDATE usuario SET rol = 'admin_slep', id_establecimiento = NULL WHERE id_usuario = %s", (u[0],))
        cur.execute("SELECT id FROM acceso_establecimiento WHERE lower(correo) = %s", (correo,))
        ids = [r[0] for r in cur.fetchall()]
        if ids:
            cur.execute("SELECT to_regclass('acceso_curso') IS NOT NULL")
            if cur.fetchone()[0]:
                cur.execute("DELETE FROM acceso_curso WHERE id_acceso = ANY(%s)", (ids,))
            cur.execute("UPDATE acceso_establecimiento SET activo = false WHERE id = ANY(%s)", (ids,))
        print("Después: admin_slep, accesos de colegio desactivados:", ids)
    else:
        if not a.rbd:
            sys.exit("Falta --rbd.")
        rol = ROLES[a.modo]
        cur.execute("SELECT id_establecimiento, nombre FROM establecimiento WHERE rbd = %s", (a.rbd,))
        est = cur.fetchone()
        if not est:
            sys.exit(f"RBD {a.rbd} no existe.")
        if a.modo == "profesor-jefe" and not a.curso:
            sys.exit("El profesor jefe necesita al menos un --curso (y --anio).")
        if a.curso and a.modo == "director":
            sys.exit("Director/a no se limita a cursos.")
        cur.execute("UPDATE usuario SET rol = %s, id_establecimiento = %s, activo = true WHERE id_usuario = %s",
                    (rol, est[0], u[0]))
        cur.execute("""INSERT INTO acceso_establecimiento (correo, id_establecimiento, rol, es_principal, activo)
                       VALUES (%s, %s, %s, false, true)
                       ON CONFLICT (correo, id_establecimiento) DO UPDATE SET rol = EXCLUDED.rol, activo = true
                       RETURNING id""", (correo, est[0], rol))
        id_acceso = cur.fetchone()[0]
        cur.execute("DELETE FROM acceso_curso WHERE id_acceso = %s", (id_acceso,))
        for texto in a.curso:
            if not a.anio:
                sys.exit("Falta --anio para los cursos.")
            cur.execute("""SELECT DISTINCT curso, cod_tipo_ensenanza FROM matricula
                           WHERE id_establecimiento = %s AND anio_escolar = %s AND curso IS NOT NULL""", (est[0], a.anio))
            existentes = {clave_curso(r[0]): (etiqueta_curso(r[0]), r[1]) for r in cur.fetchall()}
            k = clave_curso(texto)
            if k not in existentes:
                sys.exit(f"El curso «{texto}» no existe en {a.rbd} para {a.anio}. Disponibles: {sorted(v[0] for v in existentes.values())}")
            cur.execute("""INSERT INTO acceso_curso (id_acceso, anio_escolar, curso_clave, curso_etiqueta, cod_tipo_ensenanza)
                           VALUES (%s, %s, %s, %s, %s)""", (id_acceso, a.anio, k, existentes[k][0], existentes[k][1]))
        print(f"Después: {rol} en {a.rbd} · {est[1]} (acceso {id_acceso}), cursos: {a.curso or 'todo el colegio'}")

    if a.apply:
        c.commit()
        print("APLICADO. Si cambiaste entre admin y un perfil de colegio: cierra sesión y vuelve a entrar.")
    else:
        c.rollback()
        print("DRY-RUN: no se guardó nada. Agrega --apply.")


if __name__ == "__main__":
    main()
