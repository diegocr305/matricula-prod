"""Corrección puntual RBD 1520 (9-dic-2026). DRY-RUN por defecto; --apply para guardar.

1. Estructura 2027 del 1520 (según lista entregada por Tamar Rubina): agrega los cursos que faltan
   (8° Básico B, 1° Medio C, D y E) a `curso` y a `oferta_educativa` con capacidad y cupos 30, igual que
   los demás cursos que ya registró TI. El reconocimiento oficial se copia del curso hermano del mismo grado.
   No confirma la estructura: eso lo hace el Director/a en Proceso de matrícula 2027.
2. Matrícula de Millaray (id 103081), registrada por error en 2026 con el texto «6° basico a»: pasa a 2027,
   «7° Básico A», con el siguiente correlativo EDE 2027 del colegio. La firma en SIMPLE se conserva.
3. Su matrícula 2026 en la Escuela España (id 74940), que el sistema cerró como traslado por ese error:
   vuelve a 'Activa' sin fecha ni motivo de retiro.
4. La alerta de matrícula en otro colegio (id 1) queda resuelta con la nota del error.
Respaldo JSON de las filas tocadas en produccion/respaldo_24_<fecha>.json.
"""
import argparse, json, os, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import get_db_connection
from services.correlativo_service import siguiente_correlativo_ede
from alcance_cursos import clave_curso

ID_EST = 17
ANIO = 2027
FALTANTES = [(110, 8, "B", "8° Básico B"), (310, 1, "C", "1° Medio C"), (310, 1, "D", "1° Medio D"), (310, 1, "E", "1° Medio E")]
ID_MAT_1520 = 103081
ID_MAT_ORIGEN = 74940
ID_ALERTA = 1
CURSO_OK = "7° Básico A"
NOTA = "Año registrado por error (2026 en vez de 2027); la alumna sigue en su colegio en 2026. Corrección de TI 09-12-2026."


def filas(cur, sql, args):
    cur.execute(sql, args)
    cols = [d[0] for d in cur.description]
    return [{c: (v.isoformat() if hasattr(v, "isoformat") else v) for c, v in zip(cols, r)} for r in cur.fetchall()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id_usuario FROM usuario WHERE email_institucional='diego.cabrera@slepvalparaiso.cl'")
    id_ti = cur.fetchone()[0]

    respaldo = {
        "matricula": filas(cur, "SELECT * FROM matricula WHERE id_matricula IN (%s,%s)", (ID_MAT_1520, ID_MAT_ORIGEN)),
        "alerta": filas(cur, "SELECT * FROM alerta_matricula_otro_colegio WHERE id=%s", (ID_ALERTA,)),
    }
    m = respaldo["matricula"]
    m1520 = next(x for x in m if x["id_matricula"] == ID_MAT_1520)
    morig = next(x for x in m if x["id_matricula"] == ID_MAT_ORIGEN)
    assert m1520["anio_escolar"] == 2026 and m1520["id_establecimiento"] == ID_EST, "La matrícula 1520 ya no está como se esperaba"
    assert morig["estado"] == "Retirado", "La matrícula de origen ya no está Retirada"

    # 1. Estructura
    for tipo, grado, letra, etiqueta in FALTANTES:
        cur.execute("""INSERT INTO curso (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, curso_clave, curso_etiqueta, curso_textos)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra) DO NOTHING""",
                    (ANIO, ID_EST, tipo, grado, letra, clave_curso(etiqueta), etiqueta, [etiqueta]))
        nuevo_curso = cur.rowcount
        cur.execute("""SELECT reconocimiento_oficial, rex_reconocimiento_numero, rex_reconocimiento_fecha
                       FROM oferta_educativa WHERE id_establecimiento=%s AND anio=%s AND cod_tipo_ensenanza=%s AND cod_grado=%s
                       ORDER BY letra LIMIT 1""", (ID_EST, ANIO, tipo, grado))
        rec = cur.fetchone() or (None, None, None)
        cur.execute("""INSERT INTO oferta_educativa (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta,
                           reconocimiento_oficial, rex_reconocimiento_numero, rex_reconocimiento_fecha,
                           capacidad_autorizada, cupos_ofrecidos, actualizado_por, actualizado_en)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,30,30,%s,now())
                       ON CONFLICT (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra) DO NOTHING""",
                    (ID_EST, ANIO, tipo, grado, letra, etiqueta, rec[0], rec[1], rec[2], id_ti))
        print(f"  {etiqueta}: curso {'agregado' if nuevo_curso else 'ya existía'}, oferta {'agregada' if cur.rowcount else 'ya existía'} (30/30)")

    # 2. Matrícula 1520 a 2027
    correl = siguiente_correlativo_ede(cur, ID_EST, ANIO, m1520["cod_tipo_ensenanza"])
    cur.execute("""UPDATE matricula SET anio_escolar=%s, curso=%s, letra_curso='A', cod_grado=7, numero_correlativo=%s
                   WHERE id_matricula=%s AND anio_escolar=2026""", (ANIO, CURSO_OK, correl, ID_MAT_1520))
    print(f"  Matrícula {ID_MAT_1520}: 2026 '{m1520['curso']}' -> {ANIO} '{CURSO_OK}', correlativo {correl} ({cur.rowcount} fila)")
    cur.execute("""UPDATE curso SET curso_textos = array_append(curso_textos, %s)
                   WHERE anio=%s AND id_establecimiento=%s AND cod_tipo_ensenanza=110 AND cod_grado=7 AND letra='A'
                     AND NOT (%s = ANY(curso_textos))""", (CURSO_OK, ANIO, ID_EST, CURSO_OK))

    # 3. Origen vuelve a Activa
    cur.execute("""UPDATE matricula SET estado='Activa', fecha_retiro=NULL, motivo_retiro=NULL, observaciones=NULL
                   WHERE id_matricula=%s AND estado='Retirado'""", (ID_MAT_ORIGEN,))
    print(f"  Matrícula {ID_MAT_ORIGEN} (Escuela España 2026): Retirado -> Activa ({cur.rowcount} fila)")

    # 4. Alerta
    cur.execute("""UPDATE alerta_matricula_otro_colegio SET estado='resuelta', resuelta_por=%s, resuelta_en=now(), nota_resolucion=%s
                   WHERE id=%s""", (id_ti, NOTA, ID_ALERTA))
    print(f"  Alerta {ID_ALERTA}: resuelta ({cur.rowcount} fila)")

    if a.apply:
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"respaldo_24_{datetime.now():%Y%m%d_%H%M%S}.json")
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
