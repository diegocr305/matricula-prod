"""Corrige matrículas de educación especial (tipos 212 a 218) cuyo cod_grado no corresponde a su curso.
Causa: el wizard tomaba el primer número del texto del curso como grado («Nivel de Transición 1 A» quedaba en el grado 1 en vez del 24).
Uso: python produccion/29_corregir_grado_especial.py [--anio 2027] [--rbd 1510] [--apply]
Por cada matrícula del año y tipo 212-218 (incluidas las anuladas, para que el historial quede coherente): lee el grado real del texto del curso (etiquetas de reglas_promocion.ETIQUETA_ESPECIAL),
y si difiere de cod_grado corrige cod_grado, letra_curso y el texto del curso (el texto canónico de la tabla curso del colegio
si existe; si no, «Nivel de Transición 1 A»). Lo que no se puede resolver solo se informa. No toca estado, firma ni correlativo.
DRY-RUN por defecto (transacción deshecha; imprime solo conteos e id_matricula). Con --apply guarda un respaldo JSON en
produccion/respaldo_29_<fecha>.json (datos de menores: no se versiona).
"""
import argparse, json, os, re, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alcance_cursos import clave_curso
from database import get_db_connection
import reglas_promocion as rp
def _separar(texto: str):
    partes = (texto or "").strip().split()
    if len(partes) > 1 and re.fullmatch(r"[A-Za-zÑñ]{1,2}", partes[-1]):
        return " ".join(partes[:-1]), partes[-1].upper()
    return (texto or "").strip(), ""
def grado_y_letra(texto: str, letra_bd):
    """(cod_grado, letra) según el texto del curso, o None si el texto no calza con una etiqueta de educación especial."""
    base, letra = _separar(texto)
    k = clave_curso(base)
    for grado, etiqueta in rp.ETIQUETA_ESPECIAL.items():
        if clave_curso(etiqueta) == k:
            return grado, (letra or (letra_bd or "A")).upper()
    return None
def filas(cur, sql, args):
    cur.execute(sql, args)
    cols = [d[0] for d in cur.description]
    return [{c: (v.isoformat() if hasattr(v, "isoformat") else v) for c, v in zip(cols, r)} for r in cur.fetchall()]
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anio", type=int, default=2027)
    ap.add_argument("--rbd", help="limita a un RBD")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    conn = get_db_connection()
    cur = conn.cursor()
    sql = ("SELECT m.id_matricula, m.id_establecimiento, e.rbd, m.cod_tipo_ensenanza, m.cod_grado, m.letra_curso, m.curso, m.estado "
           "FROM matricula m JOIN establecimiento e ON e.id_establecimiento = m.id_establecimiento "
           "WHERE m.anio_escolar = %s AND m.cod_tipo_ensenanza BETWEEN 212 AND 218")
    args = [a.anio]
    if a.rbd:
        sql += " AND e.rbd = %s"
        args.append(a.rbd)
    cur.execute(sql + " ORDER BY m.id_matricula", args)
    rows = cur.fetchall()
    ok, corregir, sin_resolver = [], [], []
    for idm, id_est, rbd, tipo, grado, letra_bd, curso, estado in rows:
        r = grado_y_letra(curso, letra_bd)
        if r is None:
            sin_resolver.append((idm, rbd, tipo, grado, curso, estado))
        elif r[0] == grado and r[1] == (letra_bd or "").upper():
            ok.append(idm)
        else:
            corregir.append((idm, id_est, rbd, tipo, grado, letra_bd, curso, r[0], r[1], estado))
    print(f"Año {a.anio}, tipos 212-218: {len(rows)} matrículas; correctas {len(ok)}; a corregir {len(corregir)}; sin resolver {len(sin_resolver)}.")
    respaldo = {"matricula": []}
    for idm, id_est, rbd, tipo, grado, letra_bd, curso, g2, l2, estado in corregir:
        cur.execute("SELECT curso_etiqueta FROM curso WHERE anio=%s AND id_establecimiento=%s AND cod_tipo_ensenanza=%s AND cod_grado=%s AND letra=%s",
                    (a.anio, id_est, tipo, g2, l2))
        c = cur.fetchone()
        nuevo = c[0] if c else rp.construir_curso(rp.ETIQUETA_ESPECIAL[g2], l2)
        respaldo["matricula"] += filas(cur, "SELECT * FROM matricula WHERE id_matricula=%s", (idm,))
        cur.execute("UPDATE matricula SET cod_grado=%s, letra_curso=%s, curso=%s WHERE id_matricula=%s AND anio_escolar=%s",
                    (g2, l2, nuevo, idm, a.anio))
        print(f"  id_matricula {idm} (RBD {rbd}, tipo {tipo}, {estado}): grado {grado} -> {g2}, letra {letra_bd or '-'} -> {l2}, curso '{curso}' -> '{nuevo}'")
    for idm, rbd, tipo, grado, curso, estado in sin_resolver:
        print(f"  SIN RESOLVER id_matricula {idm} (RBD {rbd}, tipo {tipo}, {estado}, grado {grado}): '{curso}'")
    if a.apply:
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"respaldo_29_{datetime.now():%Y%m%d_%H%M%S}.json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(respaldo, f, ensure_ascii=False, indent=1, default=str)
        conn.commit()
        print("APLICADO. Respaldo:", ruta)
    else:
        conn.rollback()
        print("DRY-RUN: no se escribió nada. Use --apply para guardar.")
    conn.close()
if __name__ == "__main__":
    main()