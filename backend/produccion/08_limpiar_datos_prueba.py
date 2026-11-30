"""Limpieza de datos de prueba (nov 2026). DRY-RUN por defecto; --apply para ejecutar.

  python produccion/08_limpiar_datos_prueba.py            # muestra el plan, no cambia nada
  python produccion/08_limpiar_datos_prueba.py --apply    # respalda en produccion/respaldo_limpieza_*.json y aplica

1. Repone el apoderado real (según la planilla 2026 del colegio) en alumnos que quedaron con apoderados
   de prueba: Diego Cabrera (24039623-8), "andres moya" (13851438-2), "Diego Amones" (24096448-1).
   Si la planilla trae un apoderado que no existe en la BD, se crea con sus datos (nombre, RUT, teléfono, correo).
   Si no hay dato real, el vínculo queda vacío.
2. Borra el alumno de prueba 24039623-8 (Diego Cabrera) con su matrícula, documento, firma y ficha.
3. Borra el alumno de prueba 20845517-6 (Bastian Leandro Aravena, practicante) con sus 7 matrículas de prueba.
4. Borra los apoderados de prueba que queden sin vínculos.
Todo en una transacción. Los cambios quedan en auditoria_registro con origen 'script:limpieza datos de prueba'.
"""
import glob
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database import get_db_connection  # noqa: E402
from etl import ficha as fch  # noqa: E402
from etl.extraer_planilla import leer_planilla  # noqa: E402
from etl.rut import dv_rut  # noqa: E402

APODERADOS_PRUEBA = (8, 9, 10)  # Diego Cabrera, andres moya, "Diego Amones"
ALUMNOS_PRUEBA = (97817, 2838)  # 24039623-8 (Diego), 20845517-6 (Bastian Aravena)
# id_estudiante -> RBD de su planilla 2026 (None = sin planilla: el vínculo de prueba queda vacío)
REPONER = {220: "1504", 4243: None, 31151: "1520", 31159: "1520", 31165: "1520", 31169: "1520",
           31780: "1520", 31805: "1520", 74392: "1502", 92821: None}
BASE = os.path.join(os.path.dirname(__file__), "..", "..", "csv pruebas", "matricula_2026")
DEPENDIENTES_MATRICULA = ("documento_matricula", "firma_matricula", "encuesta_retiro", "sige_conciliacion",
                          "gestion_ausencia", "seguimiento_ausencia", "auditoria_matricula")


def fk_hijas(cur, tabla_padre):
    cur.execute("""SELECT tc.table_name, kcu.column_name FROM information_schema.table_constraints tc
                   JOIN information_schema.key_column_usage kcu USING (constraint_name, table_schema)
                   JOIN information_schema.constraint_column_usage ccu USING (constraint_name, table_schema)
                   WHERE tc.constraint_type='FOREIGN KEY' AND tc.table_schema='matriculas' AND ccu.table_name=%s""",
                (tabla_padre,))
    return cur.fetchall()


def filas(cur, tabla, col, valores):
    cur.execute(f"SELECT to_jsonb(t) FROM matriculas.{tabla} t WHERE {col} = ANY(%s)", (list(valores),))
    return [r[0] for r in cur.fetchall()]


def main():
    aplicar = "--apply" in sys.argv
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT set_config('app.origen','script:limpieza datos de prueba',false), "
                "set_config('app.motivo','Limpieza de datos de prueba (TI)',false)")
    respaldo, plan = {}, []
    planillas = {}

    def apoderado_de_planilla(rbd, cuerpo_alumno, pref):
        if rbd not in planillas:
            planillas[rbd] = {}
            for f in glob.glob(os.path.join(BASE, rbd, "*.xlsx")):
                planillas[rbd].update(leer_planilla(f)[0])
        p = planillas[rbd].get(cuerpo_alumno) or {}
        cuerpo = p.get(f"{pref}_rut")
        if not cuerpo or not (p.get(f"{pref}_nombre") or "").strip():
            return None, None  # sin RUT o sin nombre en la planilla: el vínculo queda vacío
        rut = f"{cuerpo}-{dv_rut(cuerpo)}"
        cur.execute("SELECT id_apoderado FROM matriculas.apoderado "
                    "WHERE regexp_replace(split_part(rut_pasaporte,'-',1),'[^0-9]','','g') = %s", (cuerpo,))
        f = cur.fetchone()
        if f:
            return f[0], None
        nom, pat, mat = fch.separar_nombre(p.get(f"{pref}_nombre"))
        nuevo = {"rut_pasaporte": rut, "nombres": nom or "Sin nombre", "apellido_paterno": pat or "Sin apellido",
                 "apellido_materno": mat or None, "telefono": fch.telefono(p.get(f"{pref}_telefono")) or None,
                 "correo_electronico": fch.correo(p.get(f"{pref}_correo")) or None,
                 "relacion_estudiante": "Apoderado titular" if pref == "apt" else "Apoderado suplente"}
        return None, nuevo

    # ---- 1. reponer apoderados
    respaldo["estudiante_antes"] = filas(cur, "estudiante", "id_estudiante", REPONER.keys())
    for ide, rbd in REPONER.items():
        cur.execute("SELECT run_ipe, id_apoderado_principal, id_apoderado_suplente, domicilio FROM matriculas.estudiante "
                    "WHERE id_estudiante=%s", (ide,))
        run, idp, ids_, dom = cur.fetchone()
        cuerpo_al = run.split("-")[0]
        cambios = {}
        for col, actual, pref in (("id_apoderado_principal", idp, "apt"), ("id_apoderado_suplente", ids_, "aps")):
            if actual not in APODERADOS_PRUEBA:
                continue
            nuevo_id, nuevo = apoderado_de_planilla(rbd, cuerpo_al, pref) if rbd else (None, None)
            if nuevo:
                plan.append(f"  crear apoderado {nuevo['rut_pasaporte']} {nuevo['nombres']} {nuevo['apellido_paterno']} (planilla {rbd})")
                cur.execute("""INSERT INTO matriculas.apoderado (rut_pasaporte, nombres, apellido_paterno, apellido_materno,
                                   domicilio, telefono, correo_electronico, relacion_estudiante)
                               VALUES (%(rut_pasaporte)s, %(nombres)s, %(apellido_paterno)s, %(apellido_materno)s,
                                       %(dom)s, %(telefono)s, %(correo_electronico)s, %(relacion_estudiante)s)
                               RETURNING id_apoderado""", {**nuevo, "dom": dom or "Sin registro"})
                nuevo_id = cur.fetchone()[0]
            cambios[col] = nuevo_id
        if cambios:
            plan.append(f"  alumno {ide} {run}: {cambios}")
            sets = ", ".join(f"{k} = %s" for k in cambios)
            cur.execute(f"UPDATE matriculas.estudiante SET {sets} WHERE id_estudiante = %s", (*cambios.values(), ide))

    # ---- 2 y 3. borrar alumnos de prueba
    cur.execute("SELECT id_matricula FROM matriculas.matricula WHERE id_estudiante = ANY(%s)", (list(ALUMNOS_PRUEBA),))
    mats = [r[0] for r in cur.fetchall()]
    respaldo["matricula"] = filas(cur, "matricula", "id_matricula", mats)
    respaldo["estudiante_borrado"] = filas(cur, "estudiante", "id_estudiante", ALUMNOS_PRUEBA)
    respaldo["ficha_salud"] = filas(cur, "ficha_salud", "id_estudiante", ALUMNOS_PRUEBA)
    rutas = []
    for tabla, col in fk_hijas(cur, "matricula"):
        respaldo.setdefault(tabla, []).extend(filas(cur, tabla, col, mats))
        if tabla == "documento_matricula":
            cur.execute("SELECT ruta FROM matriculas.documento_matricula WHERE id_matricula = ANY(%s)", (mats,))
            rutas = [r[0] for r in cur.fetchall()]
        if tabla == "gestion_ausencia":
            continue
        if tabla == "seguimiento_ausencia":
            cur.execute("DELETE FROM matriculas.gestion_ausencia WHERE id_seguimiento IN "
                        "(SELECT id_seguimiento FROM matriculas.seguimiento_ausencia WHERE id_matricula = ANY(%s))", (mats,))
        cur.execute(f"DELETE FROM matriculas.{tabla} WHERE {col} = ANY(%s)", (mats,))
        if cur.rowcount:
            plan.append(f"  borrar {cur.rowcount} fila(s) de {tabla}")
    cur.execute("DELETE FROM matriculas.matricula WHERE id_matricula = ANY(%s)", (mats,))
    plan.append(f"  borrar {cur.rowcount} matrícula(s) de prueba: {mats}")
    for tabla, col in fk_hijas(cur, "estudiante"):
        if tabla == "matricula":
            continue
        respaldo.setdefault(f"{tabla}_por_estudiante", []).extend(filas(cur, tabla, col, ALUMNOS_PRUEBA))
        cur.execute(f"DELETE FROM matriculas.{tabla} WHERE {col} = ANY(%s)", (list(ALUMNOS_PRUEBA),))
        if cur.rowcount:
            plan.append(f"  borrar {cur.rowcount} fila(s) de {tabla}")
    cur.execute("SELECT id_apoderado_principal, id_apoderado_suplente FROM matriculas.estudiante WHERE id_estudiante = ANY(%s)",
                (list(ALUMNOS_PRUEBA),))
    apods_de_prueba = {a for fila in cur.fetchall() for a in fila if a}
    cur.execute("DELETE FROM matriculas.estudiante WHERE id_estudiante = ANY(%s)", (list(ALUMNOS_PRUEBA),))
    plan.append(f"  borrar {cur.rowcount} alumno(s) de prueba (24039623-8, 20845517-6)")

    # ---- 4. apoderados de prueba sin vínculos
    candidatos = sorted(set(APODERADOS_PRUEBA) | apods_de_prueba)
    respaldo["apoderado"] = filas(cur, "apoderado", "id_apoderado", candidatos)
    for ida in candidatos:
        cur.execute("""SELECT count(*) FROM matriculas.estudiante WHERE %s IN
                       (id_apoderado_principal, id_apoderado_suplente, id_padre, id_madre)""", (ida,))
        if cur.fetchone()[0] == 0:
            cur.execute("DELETE FROM matriculas.apoderado WHERE id_apoderado = %s RETURNING rut_pasaporte, nombres", (ida,))
            r = cur.fetchone()
            plan.append(f"  borrar apoderado de prueba {ida} {r}")
        else:
            plan.append(f"  apoderado {ida} sigue vinculado a otros alumnos: se conserva")

    print("PLAN:")
    print("\n".join(plan))
    print("Archivos en almacenamiento a borrar:", rutas)
    if not aplicar:
        conn.rollback()
        print("\nDRY-RUN: no se cambió nada. Use --apply para aplicar.")
        return
    ruta = Path(__file__).with_name(f"respaldo_limpieza_{datetime.now():%Y%m%d_%H%M%S}.json")
    ruta.write_text(json.dumps(respaldo, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
    conn.commit()
    from services import storage_service
    for r in rutas:
        storage_service.eliminar_archivo(r)
    print(f"\nAPLICADO. Respaldo: {ruta}")


if __name__ == "__main__":
    main()
