"""HERRAMIENTA 34: la capacidad autorizada pasa a ser el total del curso (steering 23 y 28).
Decision del dueño: el Director/a ingresa SOLO la capacidad autorizada (maximo de estudiantes de la sala); los cupos y las
vacantes los calcula el sistema. La columna oferta_educativa.cupos_ofrecidos se mantiene (consultas, reportes y exportaciones)
y se escribe igual a la capacidad. Este script lleva los datos YA guardados a esa regla, para las filas del año (2027 por defecto):
  1. capacidad NULL y cupos NO NULL: copia cupos a capacidad.
  2. todas las filas con capacidad: deja cupos_ofrecidos = capacidad_autorizada.
Reporta por colegio (solo RBD, curso y conteos, sin datos personales) cuantas filas cambian y que cursos quedan con capacidad menor
que los alumnos ya matriculados o que continuan por confirmar (probables errores de configuracion: el director pudo haber
anotado vacantes en vez del total). NO corrige esos casos: los informa para que el colegio los revise.
DRY-RUN por defecto (transaccion de solo lectura). --apply escribe con respaldo JSON previo (backend/produccion/respaldo_34_*.json,
ignorado por git).
Uso (desde backend/):
    python produccion/34_capacidad_como_total.py [--anio 2027] [--rbd 1520] [--apply]
"""
import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import reglas_oferta  # noqa: E402
from database import get_db_connection  # noqa: E402
from filtros_curso import sql_clave  # noqa: E402
from services.modulo_academico import existe_tabla  # noqa: E402
def planificar(filas: list) -> list:
    """Funcion pura. filas: dicts con capacidad_autorizada, cupos_ofrecidos, matriculados, en_proceso. Agrega `nueva_capacidad`,
    `cambia` (hay que escribir) y `bajo_alumnos` (capacidad menor que matriculados + por confirmar)."""
    salida = []
    for f in filas:
        cap, cupos = f.get("capacidad_autorizada"), f.get("cupos_ofrecidos")
        nueva = cap if cap is not None else cupos
        cambia = (cap is None and cupos is not None) or (cap is not None and cupos != cap)
        alumnos = int(f.get("matriculados") or 0) + int(f.get("en_proceso") or 0)
        salida.append({**f, "nueva_capacidad": nueva, "cambia": cambia,
                       "bajo_alumnos": nueva is not None and int(nueva) < alumnos, "alumnos": alumnos})
    return salida
SQL_FILAS = f"""
SELECT o.id, e.rbd, o.id_establecimiento, o.curso_etiqueta, o.capacidad_autorizada, o.cupos_ofrecidos,
       (SELECT COUNT(*) FROM matriculas.matricula m WHERE m.id_establecimiento = o.id_establecimiento
          AND m.anio_escolar = o.anio AND {sql_clave('m.curso')} = {sql_clave('o.curso_etiqueta')}
          AND {reglas_oferta.SQL_ES_MATRICULADO}),
       (SELECT COUNT(*) FROM matriculas.matricula m WHERE m.id_establecimiento = o.id_establecimiento
          AND m.anio_escolar = o.anio AND {sql_clave('m.curso')} = {sql_clave('o.curso_etiqueta')}
          AND {reglas_oferta.SQL_ES_EN_PROCESO})
FROM matriculas.oferta_educativa o JOIN matriculas.establecimiento e ON e.id_establecimiento = o.id_establecimiento
WHERE o.anio = %s AND (%s::text IS NULL OR e.rbd = %s::text)
ORDER BY e.rbd, o.cod_tipo_ensenanza, o.cod_grado, o.letra
"""
def leer(cur, anio: int, rbd) -> list:
    cur.execute(SQL_FILAS, (anio, rbd, rbd))
    return [{"id": r[0], "rbd": r[1], "id_establecimiento": r[2], "curso": r[3], "capacidad_autorizada": r[4],
             "cupos_ofrecidos": r[5], "matriculados": int(r[6] or 0), "en_proceso": int(r[7] or 0)} for r in cur.fetchall()]
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--anio", type=int, default=2027)
    ap.add_argument("--rbd", default=None)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not a.apply:
            cur.execute("SET TRANSACTION READ ONLY")
        if not existe_tabla(cur, "oferta_educativa"):
            print("No existe matriculas.oferta_educativa: nada que hacer.")
            return
        plan = planificar(leer(cur, a.anio, a.rbd))
        por_colegio = defaultdict(list)
        for f in plan:
            por_colegio[f["rbd"]].append(f)
        print(f"Filas {a.anio} de oferta_educativa: {len(plan)} en {len(por_colegio)} colegios.")
        print(f"Filas que cambian: {sum(1 for f in plan if f['cambia'])} "
              f"(capacidad NULL con cupos: {sum(1 for f in plan if f['capacidad_autorizada'] is None and f['cupos_ofrecidos'] is not None)}; "
              f"cupos distinto de la capacidad: {sum(1 for f in plan if f['capacidad_autorizada'] is not None and f['cupos_ofrecidos'] != f['capacidad_autorizada'])}).")
        print("\nPor colegio (RBD: filas, cambian):")
        for rbd, filas in sorted(por_colegio.items(), key=lambda x: str(x[0])):
            print(f"  RBD {rbd}: {len(filas)} filas, {sum(1 for f in filas if f['cambia'])} cambian")
        sospechosos = [f for f in plan if f["bajo_alumnos"]]
        print(f"\nCursos con capacidad MENOR que matriculados + por confirmar (revisar con el colegio): {len(sospechosos)}")
        for f in sospechosos:
            print(f"  RBD {f['rbd']} | {f['curso']} | capacidad {f['nueva_capacidad']} | matriculados {f['matriculados']} | por confirmar {f['en_proceso']}")
        cambios = [f for f in plan if f["cambia"]]
        if a.apply:
            ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"respaldo_34_{datetime.now():%Y%m%d_%H%M%S}.json")
            with open(ruta, "w", encoding="utf-8") as fh:
                json.dump([{"id": f["id"], "capacidad_autorizada": f["capacidad_autorizada"],
                            "cupos_ofrecidos": f["cupos_ofrecidos"]} for f in cambios], fh, ensure_ascii=False, indent=1)
            for f in cambios:
                cur.execute("UPDATE matriculas.oferta_educativa SET capacidad_autorizada = %s, cupos_ofrecidos = %s, actualizado_en = now() "
                            "WHERE id = %s", (f["nueva_capacidad"], f["nueva_capacidad"], f["id"]))
            conn.commit()
            print(f"\nAPLICADO: {len(cambios)} filas. Respaldo: {ruta}")
        else:
            conn.rollback()
            print("\nDRY-RUN: no se escribio nada. Use --apply para guardar.")
    finally:
        cur.close()
        conn.close()
if __name__ == "__main__":
    main()
