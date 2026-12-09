"""Pasa a 2027 matrículas nuevas registradas por error en 2026 (el formulario proponía el año actual).

Uso: python produccion/25_mover_matriculas_a_2027.py --id 103082 --id 103083 [--apply]
Por cada matrícula: exige que sea 2026, creada en diciembre de 2026 y que el alumno no tenga matrícula 2027;
la pasa a 2027 con el texto canónico del curso (tabla curso del colegio para el grado y letra), siguiente
correlativo EDE 2027 y conserva la firma. Si el sistema cerró como 'Retirado' por traslado la matrícula 2026
del colegio de origen en esa misma operación, la devuelve a 'Activa' y resuelve la alerta de otro colegio.
DRY-RUN por defecto. Respaldo JSON en produccion/respaldo_25_<fecha>.json.
"""
import argparse, json, os, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import get_db_connection
from services.correlativo_service import siguiente_correlativo_ede

NOTA = "Año registrado por error (2026 en vez de 2027); el alumno sigue en su colegio en 2026. Corrección de TI."


def filas(cur, sql, args):
    cur.execute(sql, args)
    cols = [d[0] for d in cur.description]
    return [{c: (v.isoformat() if hasattr(v, "isoformat") else v) for c, v in zip(cols, r)} for r in cur.fetchall()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", type=int, action="append", required=True)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id_usuario FROM usuario WHERE email_institucional='diego.cabrera@slepvalparaiso.cl'")
    id_ti = cur.fetchone()[0]
    respaldo = {"matricula": [], "alerta": []}
    for idm in a.id:
        m = filas(cur, "SELECT * FROM matricula WHERE id_matricula=%s", (idm,))
        if not m:
            print(f"{idm}: no existe"); continue
        m = m[0]
        if m["anio_escolar"] != 2026 or not str(m["fecha_matricula"]).startswith("2026-12"):
            print(f"{idm}: no es una matrícula 2026 creada en diciembre; se omite"); continue
        cur.execute("SELECT count(*) FROM matricula WHERE id_estudiante=%s AND anio_escolar=2027", (m["id_estudiante"],))
        if cur.fetchone()[0]:
            print(f"{idm}: el alumno ya tiene matrícula 2027; se omite"); continue
        cur.execute("""SELECT curso_etiqueta FROM curso WHERE anio=2027 AND id_establecimiento=%s AND cod_tipo_ensenanza=%s
                       AND cod_grado=%s AND letra=%s""", (m["id_establecimiento"], m["cod_tipo_ensenanza"], m["cod_grado"], m["letra_curso"]))
        c = cur.fetchone()
        if not c:
            print(f"{idm}: no existe el curso 2027 {m['cod_tipo_ensenanza']}/{m['cod_grado']}/{m['letra_curso']}; se omite"); continue
        etiqueta = c[0]
        cur.execute("SELECT estado_sae, cod_grado FROM sae_resultado WHERE anio=2027 AND id_establecimiento=%s AND run=(SELECT run_ipe FROM estudiante WHERE id_estudiante=%s)",
                    (m["id_establecimiento"], m["id_estudiante"]))
        sae = cur.fetchone()
        respaldo["matricula"].append(m)
        correl = siguiente_correlativo_ede(cur, m["id_establecimiento"], 2027, m["cod_tipo_ensenanza"])
        cur.execute("UPDATE matricula SET anio_escolar=2027, curso=%s, numero_correlativo=%s WHERE id_matricula=%s AND anio_escolar=2026",
                    (etiqueta, correl, idm))
        print(f"{idm}: 2026 '{m['curso']}' -> 2027 '{etiqueta}', correlativo {correl}. SAE: {sae}")
        orig = filas(cur, """SELECT * FROM matricula WHERE id_estudiante=%s AND anio_escolar=2026 AND id_matricula<>%s
                             AND estado='Retirado' AND motivo_retiro ILIKE 'Traslado%%' AND fecha_retiro=%s""",
                     (m["id_estudiante"], idm, m["fecha_matricula"]))
        for o in orig:
            respaldo["matricula"].append(o)
            cur.execute("UPDATE matricula SET estado='Activa', fecha_retiro=NULL, motivo_retiro=NULL, observaciones=NULL WHERE id_matricula=%s",
                        (o["id_matricula"],))
            print(f"   origen {o['id_matricula']} (colegio {o['id_establecimiento']}): Retirado -> Activa")
        al = filas(cur, "SELECT * FROM alerta_matricula_otro_colegio WHERE id_matricula_destino=%s AND resuelta_en IS NULL", (idm,))
        for x in al:
            respaldo["alerta"].append(x)
            cur.execute("UPDATE alerta_matricula_otro_colegio SET estado='resuelta', resuelta_por=%s, resuelta_en=now(), nota_resolucion=%s WHERE id=%s",
                        (id_ti, NOTA, x["id"]))
            print(f"   alerta {x['id']}: resuelta")
    if a.apply:
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"respaldo_25_{datetime.now():%Y%m%d_%H%M%S}.json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(respaldo, f, ensure_ascii=False, indent=1, default=str)
        conn.commit()
        print("APLICADO. Respaldo:", ruta)
    else:
        conn.rollback()
        print("DRY-RUN: se deshizo. Use --apply para guardar.")
    conn.close()


if __name__ == "__main__":
    main()
