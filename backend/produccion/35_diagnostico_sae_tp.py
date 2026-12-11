"""HERRAMIENTA 35: diagnostico de SOLO LECTURA de la equivalencia de media (310 <-> tecnico-profesional, steering 27 y 28).
La lista SAE registra a los alumnos de media con cod_tipo_ensenanza 310 (humanista-cientifico), pero varios liceos imparten su
media como tecnico-profesional (410 a 810) y no tienen cursos 310 en esos grados. Este diagnostico lista, por RBD y sin datos
personales (solo conteos):
  A. Grados de media donde el colegio solo tiene cursos TP en el anio (estructura de oferta_educativa o, si no hay, tabla curso)
     y hay demanda registrada como 310: nuevos SAE 310 y alumnos de continuidad 310 (matriculas vigentes del anio).
  B. Pre-matriculas del anio de origen (8 basico) marcadas 'Egresa del establecimiento' en colegios que imparten media TP
     (candidatas a corregir con produccion/21_prematricula_anual.py tras la equivalencia).
Nunca escribe: transaccion de solo lectura, sin RUN ni nombres.
Uso (desde backend/):
    python produccion/35_diagnostico_sae_tp.py [--anio 2027] [--rbd 1504]
"""
import argparse
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import reglas_proyeccion as rpy  # noqa: E402
from database import get_db_connection  # noqa: E402
from services.modulo_academico import existe_tabla  # noqa: E402
OBS_EGRESA = "[Egresa del establecimiento]"
def grados_afectados(pares_estructura, demanda_310: dict) -> list:
    """Funcion pura. pares_estructura: (tipo, grado) del anio; demanda_310: {grado: (nuevos_sae, continuidad)}.
    Devuelve [{grado, tipos_tp, nuevos_sae_310, continuidad_310}] de los grados donde 310 se cuenta en el grupo TP."""
    mapa = rpy.construir_grupos_media(pares_estructura)
    salida = []
    for grado in sorted(demanda_310):
        nuevos, cont = demanda_310[grado]
        if (nuevos or cont) and (310, grado) in mapa:
            tps = sorted({t for t, g in pares_estructura if g == grado and rpy.es_media_tp(t)})
            salida.append({"grado": grado, "tipos_tp": tps, "nuevos_sae_310": int(nuevos or 0), "continuidad_310": int(cont or 0)})
    return salida
def _estructura(cur, anio):
    """{id_establecimiento: [(tipo, grado)]} de oferta_educativa; los colegios sin oferta usan la tabla curso."""
    res = {}
    for tabla in ("oferta_educativa", "curso"):
        if not existe_tabla(cur, tabla):
            continue
        cur.execute(f"SELECT id_establecimiento, cod_tipo_ensenanza, cod_grado FROM matriculas.{tabla} WHERE anio = %s", (anio,))
        parcial = {}
        for id_est, t, g in cur.fetchall():
            if t is not None and g is not None:
                parcial.setdefault(id_est, set()).add((t, g))
        for id_est, pares in parcial.items():
            res.setdefault(id_est, pares)
    return res
def diagnosticar(cur, anio: int, rbd=None):
    anio_origen = anio - 1
    cur.execute("SELECT id_establecimiento, rbd, nombre FROM matriculas.establecimiento "
                "WHERE (%s::text IS NULL OR rbd = %s::text) ORDER BY rbd", (rbd, rbd))
    colegios = cur.fetchall()
    estructura = _estructura(cur, anio)
    sae = {}
    if existe_tabla(cur, "sae_resultado"):
        cur.execute("SELECT id_establecimiento, cod_grado, COUNT(*) FROM matriculas.sae_resultado WHERE anio = %s AND estado_sae = 'nuevo' "
                    "AND cod_tipo_ensenanza = 310 GROUP BY 1, 2", (anio,))
        for id_est, g, n in cur.fetchall():
            sae.setdefault(id_est, {})[g] = n
    cur.execute("SELECT id_establecimiento, cod_grado, COUNT(*) FROM matriculas.matricula WHERE anio_escolar = %s AND estado <> 'Anulada' "
                "AND cod_tipo_ensenanza = 310 AND lower(COALESCE(estado_renovacion, '')) NOT IN ('egresado', 'no renueva') GROUP BY 1, 2", (anio,))
    cont = {}
    for id_est, g, n in cur.fetchall():
        cont.setdefault(id_est, {})[g] = n
    cur.execute("SELECT id_establecimiento, COUNT(*) FROM matriculas.matricula WHERE anio_escolar = %s AND cod_tipo_ensenanza = 110 "
                "AND cod_grado = 8 AND estado_renovacion = 'Egresado' AND COALESCE(observaciones, '') LIKE %s GROUP BY 1",
                (anio_origen, f"%{OBS_EGRESA}%"))
    egresan = dict(cur.fetchall())
    cur.execute("SELECT DISTINCT id_establecimiento, cod_tipo_ensenanza FROM matriculas.matricula WHERE anio_escolar IN (%s, %s) "
                "AND cod_tipo_ensenanza = ANY(%s)", (anio_origen, anio, list(rpy.TIPOS_MEDIA_TP)))
    imparte_tp = {r[0] for r in cur.fetchall()}
    imparte_tp |= {i for i, pares in estructura.items() if any(rpy.es_media_tp(t) for t, _ in pares)}
    afectados, egresa_mal = [], []
    for id_est, rb, nombre in colegios:
        demanda = {g: (sae.get(id_est, {}).get(g, 0), cont.get(id_est, {}).get(g, 0)) for g in set(sae.get(id_est, {})) | set(cont.get(id_est, {}))}
        for fila in grados_afectados(estructura.get(id_est, set()), demanda):
            afectados.append({"rbd": rb, "nombre": nombre, **fila})
        if egresan.get(id_est) and id_est in imparte_tp:
            egresa_mal.append({"rbd": rb, "nombre": nombre, "egresan_establecimiento": egresan[id_est]})
    return afectados, egresa_mal
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--anio", type=int, default=2027)
    ap.add_argument("--rbd", default=None)
    a = ap.parse_args()
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SET TRANSACTION READ ONLY")
        afectados, egresa_mal = diagnosticar(cur, a.anio, a.rbd)
    finally:
        conn.rollback()
        cur.close()
        conn.close()
    print(f"DIAGNOSTICO DE SOLO LECTURA (anio {a.anio}): equivalencia de media 310 <-> tecnico-profesional")
    print("\nA. Grados donde el colegio solo tiene TP y hay demanda registrada como 310:")
    if not afectados:
        print("   (ninguno)")
    for f in afectados:
        print(f"   RBD {f['rbd']} {f['nombre']}: {f['grado']}° medio, TP {f['tipos_tp']}: nuevos SAE 310 = {f['nuevos_sae_310']}, continuidad 310 = {f['continuidad_310']}")
    print(f"\nB. Pre-matriculas de 8° basico ({a.anio - 1}) marcadas '{OBS_EGRESA}' en colegios que imparten media TP:")
    if not egresa_mal:
        print("   (ninguna)")
    for f in egresa_mal:
        print(f"   RBD {f['rbd']} {f['nombre']}: {f['egresan_establecimiento']} alumno(s)")
    print(f"\nResumen: {len({f['rbd'] for f in afectados})} colegio(s) con demanda 310 reubicada a TP; "
          f"{len(egresa_mal)} colegio(s) con {sum(f['egresan_establecimiento'] for f in egresa_mal)} egresos por corregir.")
    return 0
if __name__ == "__main__":
    sys.exit(main())
