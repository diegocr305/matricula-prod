# -*- coding: utf-8 -*-
"""
HERRAMIENTA 26 - Marcar «SAE no aplica» a los colegios que no participan del Sistema de Admision Escolar (steering 27 y 28).
Un colegio activo sin lista SAE vigente del anio (despues de cargar las listas con 19_cargar_lista_sae.py) no participa
del SAE: su paso «Lista SAE» del proceso anual queda cumplido sin intervencion del Director/a, con el mecanismo
existente sae_estado = 'no_aplica' y un motivo. No es bloqueante: sin lista las reglas de matricula ya permiten.

Reglas:
- Solo colegios con matriculas en el anio anterior o en el anio (los que tienen proceso) y, si la tabla tiene la
  columna `activo`, activos. No toca colegios con lista vigente ni el RBD 1520.
- Fila de proceso_anual existente: solo actualiza sae_estado y motivo si el paso estaba 'pendiente'; NUNCA cambia `estado`.
  Un proceso 'cerrado' se omite. Una fila con sae_estado 'no_aplica' o 'cargada' no se toca (idempotente).
- Sin fila: la crea con estado 'no_iniciado' (el defecto de la tabla, igual que «sin fila»), asi el estado visible no
  cambia y el Director/a inicia el proceso cuando quiera. Es la unica forma de guardar el paso sin iniciar el proceso.
- Cada colegio queda en el historial: proceso_anual_evento tipo 'sae_no_aplica_automatico' (sin usuario).
- Si despues se carga una lista a un colegio marcado, la carga pasa su paso a 'cargada' (sae_service.escribir_carga).
DRY-RUN por defecto (no escribe). --apply guarda (una transaccion por colegio).

Uso (desde backend/):
    python produccion/26_sae_no_aplica.py --anio 2027            # DRY-RUN
    python produccion/26_sae_no_aplica.py --anio 2027 --apply
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

MOTIVO = "El establecimiento no participa del Sistema de Admisión Escolar 2027 (sin lista de resultados)."
RBD_EXCLUIDOS = ("1520",)
TIPO_EVENTO = "sae_no_aplica_automatico"


def motivo(anio: int) -> str:
    return MOTIVO.replace("2027", str(anio))


def seleccionar(cur, anio: int) -> list:
    """Colegios con proceso, sin lista SAE vigente del anio. Devuelve [(id, rbd, nombre, fila|None)]."""
    cur.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = 'matriculas' AND table_name = 'establecimiento' "
                "AND column_name = 'activo'")
    filtro_activo = " AND e.activo IS NOT FALSE" if cur.fetchone() else ""
    cur.execute(
        "SELECT e.id_establecimiento, e.rbd, e.nombre, p.estado, p.sae_estado FROM matriculas.establecimiento e "
        "LEFT JOIN matriculas.proceso_anual p ON p.id_establecimiento = e.id_establecimiento AND p.anio = %s "
        "WHERE EXISTS (SELECT 1 FROM matriculas.matricula m WHERE m.id_establecimiento = e.id_establecimiento "
        "AND m.anio_escolar IN (%s, %s))" + filtro_activo + " "
        "AND NOT EXISTS (SELECT 1 FROM matriculas.sae_carga c WHERE c.id_establecimiento = e.id_establecimiento "
        "AND c.anio = %s AND c.estado = 'vigente') ORDER BY e.nombre", (anio, anio - 1, anio, anio))
    return [(f[0], str(f[1] or "").strip(), f[2], None if f[3] is None else {"estado": f[3], "sae_estado": f[4]})
            for f in cur.fetchall()]


def decidir(rbd: str, fila) -> str:
    """'crear' | 'actualizar' | 'omitir:<motivo>' para un colegio sin lista (pura)."""
    if rbd in RBD_EXCLUIDOS:
        return "omitir:rbd excluido"
    if fila is None:
        return "crear"
    if fila["estado"] == "cerrado":
        return "omitir:proceso cerrado"
    if fila["sae_estado"] == "pendiente":
        return "actualizar"
    return "omitir:ya " + fila["sae_estado"]


def aplicar_colegio(cur, id_est: int, anio: int, accion: str) -> None:
    texto = motivo(anio)
    if accion == "crear":
        cur.execute("INSERT INTO matriculas.proceso_anual (id_establecimiento, anio, sae_estado, sae_motivo_no_aplica) "
                    "VALUES (%s, %s, 'no_aplica', %s) ON CONFLICT DO NOTHING", (id_est, anio, texto))
    else:
        cur.execute("UPDATE matriculas.proceso_anual SET sae_estado = 'no_aplica', sae_motivo_no_aplica = %s, "
                    "actualizado_en = now() WHERE id_establecimiento = %s AND anio = %s AND sae_estado = 'pendiente' "
                    "AND estado <> 'cerrado'", (texto, id_est, anio))
    cur.execute("INSERT INTO matriculas.proceso_anual_evento (id_establecimiento, anio, tipo, id_usuario, detalle) "
                "VALUES (%s, %s, %s, NULL, %s::jsonb)",
                (id_est, anio, TIPO_EVENTO, '{"origen": "script 26: colegio sin lista SAE"}'))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--anio", type=int, default=2027)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    from database import get_db_connection
    conn = get_db_connection()
    cur = conn.cursor()
    cuenta = {"crear": 0, "actualizar": 0}
    omitidos = {}
    try:
        cur.execute("SELECT to_regclass('matriculas.proceso_anual'), to_regclass('matriculas.proceso_anual_evento'), "
                    "to_regclass('matriculas.sae_carga')")
        if not all(cur.fetchone()):
            print("ABORTADO: faltan tablas. Aplique apply_proceso_anual_migration.py y apply_sae_admision_migration.py.")
            conn.rollback()
            return 1
        candidatos = seleccionar(cur, a.anio)
        conn.rollback()
        for id_est, rbd, nombre, fila in candidatos:
            accion = decidir(rbd, fila)
            if accion.startswith("omitir"):
                omitidos[accion[7:]] = omitidos.get(accion[7:], 0) + 1
                continue
            print(f"RBD {rbd:<6} {nombre[:48]:<48} -> {accion}")
            cuenta[accion] += 1
            if a.apply:
                try:
                    aplicar_colegio(cur, id_est, a.anio, accion)
                    conn.commit()
                except Exception as e:
                    conn.rollback()
                    print(f"  ERROR en RBD {rbd}: {type(e).__name__} (se deshizo ese colegio)")
        print(f"\nColegios sin lista SAE {a.anio}: {len(candidatos)}. A crear: {cuenta['crear']}. A actualizar: {cuenta['actualizar']}. "
              f"Omitidos: {omitidos or 0}.")
        print("APLICADO." if a.apply else "DRY-RUN: no se escribio nada. Use --apply para marcarlos.")
        return 0
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
