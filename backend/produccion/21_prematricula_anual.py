"""Pre-matricula anual generalizada (reemplaza el alcance de un solo colegio de apply_prematricula_2027.py).

Para cada colegio elegido crea, a partir de las matriculas 'Activa' del anio de origen, una fila del anio de destino:
  estado 'Activa', estado_firma 'Pendiente', estado_renovacion 'Por renovar', sin correlativo (se asigna al confirmar),
  con el curso promovido segun reglas_promocion (misma letra; el colegio ajusta despues).
- 4 medio (310/410/510/610/810) egresa: la fila origen queda estado_renovacion 'Egresado'.
- Si el colegio no imparte el tipo de destino (p. ej. 8 basico sin media): 'Egresado' + observacion
  '[Egresa del establecimiento]'. Equivalencia de media (steering 28): si el colegio no tiene 310 en el grado destino pero si
  media tecnico-profesional (410-810), el destino 310 pasa al TP con mas matricula (empate: el primero de la estructura), con
  la misma letra si existe o la primera letra de ese curso; solo egresa del establecimiento si no imparte ninguna media.
- Adultos y especial se excluyen y se informan por tipo. Un par (tipo, grado) sin regla no se crea y se informa.
- Con lista SAE vigente del colegio y anio destino, los alumnos 'se va' NO reciben pre-matricula (se informan).
  Sin lista se crea todo y el resumen lo avisa.

Seguridad e idempotencia:
- Nunca modifica ni crea filas para un estudiante que ya tiene matricula del anio destino en ese colegio
  (por eso nunca toca Pendiente firma / Firmada / No renueva). Una segunda corrida crea 0 filas.
- Todo el colegio en una transaccion; el DRY-RUN (por defecto) hace rollback. No imprime RUN ni nombres.
- Siempre imprime el DIAGNOSTICO de pares (tipo, grado) reales con su regla: confirmar los codigos de parvularia
  con ese DRY-RUN antes de --apply.

Uso (desde backend/):
    python produccion/21_prematricula_anual.py --rbd 1520                 # DRY-RUN
    python produccion/21_prematricula_anual.py --rbd 1520 --rbd 1506 --apply
    python produccion/21_prematricula_anual.py --todos --excluir-rbd 1520 # DRY-RUN de todos los colegios
Prerequisito: apply_renovacion_migration.py (columna estado_renovacion).
"""
import argparse
import datetime
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import reglas_promocion as rp  # noqa: E402
from services.modulo_academico import existe_tabla  # noqa: E402

ID_USUARIO_EJECUTOR = 9  # admin SLEP (diego.cabrera) como ejecutor del sistema, igual que el script original
ANIO_ORIGEN_DEFECTO = 2026

ESTADOS_RENOV_SIN_MARCAR = ("Egresado", "No renueva", "Pendiente firma", "Firmada")


def _tipos_impartidos(cur, id_est, anio_origen, anio_destino):
    """Tipos que el colegio imparte: matriculas del anio de origen u oferta_educativa del anio destino."""
    cur.execute("SELECT DISTINCT cod_tipo_ensenanza FROM matricula WHERE anio_escolar = %s AND id_establecimiento = %s",
                (anio_origen, id_est))
    tipos = {r[0] for r in cur.fetchall() if r[0] is not None}
    if existe_tabla(cur, "oferta_educativa"):
        cur.execute("SELECT DISTINCT cod_tipo_ensenanza FROM oferta_educativa WHERE anio = %s AND id_establecimiento = %s",
                    (anio_destino, id_est))
        tipos |= {r[0] for r in cur.fetchall() if r[0] is not None}
    return tipos


def _media_por_grado(cur, id_est, anio_origen, anio_destino):
    """Equivalencia de media (steering 28): ({grado: {tipo: matricula}}, {(tipo, grado): [letras]}) de los tipos de media (310 y TP)
    que el colegio tiene en el anio destino (tablas curso y oferta_educativa, en ese orden) y en la matricula Activa del anio de
    origen. El valor es la matricula de origen de ese (tipo, grado); el orden de insercion es el de la estructura."""
    por_grado, letras = {}, {}
    for tabla in ("curso", "oferta_educativa"):
        if not existe_tabla(cur, tabla):
            continue
        cur.execute(f"SELECT cod_tipo_ensenanza, cod_grado, letra FROM {tabla} WHERE anio = %s AND id_establecimiento = %s "
                    "ORDER BY cod_tipo_ensenanza, cod_grado, letra", (anio_destino, id_est))
        for tipo, grado, letra in cur.fetchall():
            if tipo in rp.TIPOS_MEDIA and grado is not None:
                por_grado.setdefault(grado, {}).setdefault(tipo, 0)
                if (letra or "").strip():
                    letras.setdefault((tipo, grado), []).append(letra.strip().upper())
    cur.execute("SELECT cod_tipo_ensenanza, cod_grado, COUNT(*) FROM matricula WHERE anio_escolar = %s AND id_establecimiento = %s "
                "AND estado = 'Activa' AND cod_tipo_ensenanza IS NOT NULL GROUP BY 1, 2", (anio_origen, id_est))
    for tipo, grado, n in cur.fetchall():
        if tipo in rp.TIPOS_MEDIA and grado is not None:
            por_grado.setdefault(grado, {})[tipo] = por_grado.get(grado, {}).get(tipo, 0) + n
    return por_grado, letras
def _etiquetas_curso(cur, id_est, anio_destino):
    """{(tipo, grado, LETRA): curso_etiqueta} de la estructura (tabla curso) del anio destino. Si el colegio ya tiene el
    curso, la pre-matricula usa su etiqueta y no la generica («Kinder A» vs «2° nivel de Transicion (Kinder) A»)."""
    if not existe_tabla(cur, "curso"):
        return {}
    cur.execute("SELECT cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta FROM curso "
                "WHERE anio = %s AND id_establecimiento = %s", (anio_destino, id_est))
    return {(t, g, (letra or "").strip().upper()): etiqueta for t, g, letra, etiqueta in cur.fetchall() if etiqueta}


def _runs_se_va(cur, anio_destino, id_est):
    """(hay_lista, conjunto de claves de RUN con estado 'se_va'). Sin tabla o sin lista vigente: (False, set())."""
    from services import sae_service
    if sae_service.obtener_lista_vigente(cur, anio_destino, id_est) is None:
        return False, set()
    resultados = sae_service.cargar_resultados(cur, anio_destino, id_est)
    return True, {run for run, r in resultados.items() if r.get("estado_sae") == "se_va"}


def procesar_colegio(cur, id_est, anio_origen, anio_destino, aplicar, id_usuario=ID_USUARIO_EJECUTOR):
    """Procesa un colegio con el cursor dado (el llamador confirma o revierte). Devuelve el resumen."""
    from services import sae_service
    cur.execute(
        "SELECT m.id_matricula, m.id_estudiante, m.cod_grado, m.cod_tipo_ensenanza, m.letra_curso, m.curso, "
        "m.estado_renovacion, e.run_ipe FROM matricula m JOIN estudiante e ON e.id_estudiante = m.id_estudiante "
        "WHERE m.anio_escolar = %s AND m.id_establecimiento = %s AND m.estado = 'Activa' "
        "ORDER BY m.cod_tipo_ensenanza, m.cod_grado, m.letra_curso", (anio_origen, id_est))
    alumnos = cur.fetchall()
    cur.execute("SELECT id_estudiante FROM matricula WHERE anio_escolar = %s AND id_establecimiento = %s",
                (anio_destino, id_est))
    ya_destino = {r[0] for r in cur.fetchall()}
    impartidos = _tipos_impartidos(cur, id_est, anio_origen, anio_destino)
    hay_lista, se_va = _runs_se_va(cur, anio_destino, id_est)
    etiquetas_curso = _etiquetas_curso(cur, id_est, anio_destino)
    media_por_grado, letras_media = _media_por_grado(cur, id_est, anio_origen, anio_destino)

    r = {"activos_origen": len(alumnos), "a_crear": 0, "egresan": 0, "egresan_establecimiento": 0,
         "omitidos_existentes": 0, "omitidos_se_va": 0, "excluidos": Counter(), "sin_regla": Counter(),
         "hay_lista_sae": hay_lista, "diagnostico": {}, "por_curso": Counter(), "redirigidos_tp": 0}
    a_crear, a_egresar, a_egresar_est, creados = [], [], [], set()

    for id_mat, id_est_alumno, grado, tipo, letra, curso_origen, est_renov, run_ipe in alumnos:
        decision = rp.destino_promocion(tipo, grado, impartidos, media_por_grado)
        accion = decision["accion"]
        clave = (tipo, grado)
        diag = r["diagnostico"].setdefault(clave, {"accion": accion, "cantidad": 0})
        diag["cantidad"] += 1
        if accion == rp.ACCION_EXCLUIDO:
            r["excluidos"][tipo] += 1
            continue
        if accion == rp.ACCION_SIN_REGLA:
            r["sin_regla"][clave] += 1
            continue
        if id_est_alumno in ya_destino:
            r["omitidos_existentes"] += 1
            continue
        if accion in (rp.ACCION_EGRESA, rp.ACCION_EGRESA_ESTABLECIMIENTO):
            if est_renov in ESTADOS_RENOV_SIN_MARCAR:
                continue
            (a_egresar if accion == rp.ACCION_EGRESA else a_egresar_est).append(id_mat)
            continue
        if id_est_alumno in creados:
            continue
        if hay_lista and se_va and set(sae_service.claves_run(run_ipe)) & se_va:
            r["omitidos_se_va"] += 1
            continue
        creados.add(id_est_alumno)
        letra_limpia = (letra or "").strip()
        if decision.get("redirigido_tp"):
            # 310 -> TP: misma letra si existe en ese TP; si no, la primera letra de su estructura.
            letra_limpia = rp.letra_destino(letra_limpia, letras_media.get((decision["cod_tipo_ensenanza"], decision["cod_grado"])))
            r["redirigidos_tp"] += 1
        curso = etiquetas_curso.get((decision["cod_tipo_ensenanza"], decision["cod_grado"], letra_limpia.upper())) \
            or rp.construir_curso(decision["label"], letra_limpia)
        r["por_curso"][curso] += 1
        a_crear.append((id_est_alumno, curso, decision["cod_grado"], decision["cod_tipo_ensenanza"],
                        letra_limpia or None, decision["nivel"]))

    r["a_crear"] = len(a_crear)
    r["egresan"] = len(a_egresar)
    r["egresan_establecimiento"] = len(a_egresar_est)

    if aplicar:
        fecha = datetime.date(anio_destino, 3, 1)
        for id_alumno, curso, grado, tipo, letra, nivel in a_crear:
            cur.execute(
                "INSERT INTO matricula (numero_correlativo, anio_escolar, id_estudiante, id_establecimiento, "
                "fecha_matricula, nivel_ensenanza, curso, estado, cod_tipo_ensenanza, cod_grado, letra_curso, "
                "id_usuario_ejecutor, estado_firma, estado_renovacion) "
                "VALUES (NULL, %s, %s, %s, %s, %s, %s, 'Activa', %s, %s, %s, %s, 'Pendiente', 'Por renovar')",
                (anio_destino, id_alumno, id_est, fecha, nivel, curso, tipo, grado, letra, id_usuario))
        if a_egresar:
            cur.execute("UPDATE matricula SET estado_renovacion = 'Egresado' WHERE id_matricula = ANY(%s)",
                        (a_egresar,))
        if a_egresar_est:
            cur.execute(
                "UPDATE matricula SET estado_renovacion = 'Egresado', observaciones = "
                "CASE WHEN COALESCE(observaciones, '') = '' THEN %s ELSE observaciones || ' ' || %s END "
                "WHERE id_matricula = ANY(%s)",
                (rp.OBS_EGRESA_ESTABLECIMIENTO, rp.OBS_EGRESA_ESTABLECIMIENTO, a_egresar_est))
    return r


def imprimir_resumen(rbd, r, anio_origen, anio_destino):
    print(f"\nColegio RBD {rbd} | Activos {anio_origen}: {r['activos_origen']}")
    print(f"  A crear en {anio_destino} (Por renovar): {r['a_crear']}")
    print(f"  Egresan (4 medio): {r['egresan']}")
    if r["redirigidos_tp"]:
        print(f"  Promovidos a media tecnico-profesional (el colegio no tiene 310 en ese grado): {r['redirigidos_tp']}")
    print(f"  Egresan del establecimiento (no imparte el nivel siguiente): {r['egresan_establecimiento']}")
    print(f"  Omitidos por tener ya matricula {anio_destino}: {r['omitidos_existentes']}")
    if r["hay_lista_sae"]:
        print(f"  Omitidos 'se va' (lista SAE): {r['omitidos_se_va']}")
    else:
        print("  [!] Sin lista SAE vigente: se crea a todos; no se omite a nadie por 'se va'.")
    if r["excluidos"]:
        print(f"  Excluidos adultos/especial por tipo: {dict(sorted(r['excluidos'].items()))}")
    if r["sin_regla"]:
        print(f"  [!] Pares (tipo, grado) SIN regla (no se crean): {dict(sorted(r['sin_regla'].items()))}")
    for curso in sorted(r["por_curso"]):
        print(f"    {curso}: {r['por_curso'][curso]}")
    print("  Diagnostico de pares (tipo, grado) -> regla:")
    for (tipo, grado), d in sorted(r["diagnostico"].items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        print(f"    ({tipo}, {grado}): {d['cantidad']} alumno(s) -> {d['accion']}")


def resolver_colegios(cur, rbds, todos, excluir):
    cur.execute("SELECT id_establecimiento, rbd FROM establecimiento ORDER BY rbd")
    todos_est = [(r[0], str(r[1])) for r in cur.fetchall()]
    excluir = {str(x) for x in (excluir or [])}
    if todos:
        return [(i, b) for i, b in todos_est if b not in excluir], []
    por_rbd = {b: i for i, b in todos_est}
    elegidos = [(por_rbd[str(b)], str(b)) for b in rbds if str(b) in por_rbd and str(b) not in excluir]
    faltan = [str(b) for b in rbds if str(b) not in por_rbd]
    return elegidos, faltan


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rbd", action="append", default=[], help="RBD del colegio (repetible)")
    ap.add_argument("--todos", action="store_true", help="Todos los colegios")
    ap.add_argument("--excluir-rbd", action="append", default=[], help="RBD a excluir (repetible)")
    ap.add_argument("--anio-origen", type=int, default=ANIO_ORIGEN_DEFECTO)
    ap.add_argument("--anio-destino", type=int, default=None, help="Defecto: anio de origen + 1")
    ap.add_argument("--usuario-ejecutor", type=int, default=ID_USUARIO_EJECUTOR)
    ap.add_argument("--apply", action="store_true", help="Escribe (por defecto DRY-RUN con rollback)")
    args = ap.parse_args(argv)
    if not args.rbd and not args.todos:
        ap.error("indica --rbd (repetible) o --todos")
    anio_o = args.anio_origen
    anio_d = args.anio_destino or anio_o + 1
    if anio_d <= anio_o:
        ap.error("--anio-destino debe ser mayor que --anio-origen")

    from database import get_db_connection
    conn = get_db_connection()
    cur = conn.cursor()
    fallos = 0
    try:
        colegios, faltan = resolver_colegios(cur, args.rbd, args.todos, args.excluir_rbd)
        conn.rollback()
        if faltan:
            print(f"[!] RBD no encontrados: {', '.join(faltan)}")
            fallos += 1
        print(f"{'APLICANDO' if args.apply else 'DRY-RUN'} {anio_o} -> {anio_d} | colegios: {len(colegios)}")
        total = Counter()
        for id_est, rbd in colegios:
            try:
                r = procesar_colegio(cur, id_est, anio_o, anio_d, args.apply, args.usuario_ejecutor)
                if args.apply:
                    conn.commit()
                else:
                    conn.rollback()
                imprimir_resumen(rbd, r, anio_o, anio_d)
                for k in ("activos_origen", "a_crear", "egresan", "egresan_establecimiento",
                          "omitidos_existentes", "omitidos_se_va"):
                    total[k] += r[k]
            except Exception as e:  # un colegio con error no detiene a los demas
                conn.rollback()
                fallos += 1
                print(f"\nColegio RBD {rbd}: ERROR, se revirtio ({type(e).__name__}: {e})")
        print(f"\nTOTAL {len(colegios)} colegio(s): crear {total['a_crear']}, egresan {total['egresan']}, "
              f"egresan del establecimiento {total['egresan_establecimiento']}, "
              f"ya existentes {total['omitidos_existentes']}, 'se va' {total['omitidos_se_va']}")
        if not args.apply:
            print("DRY-RUN. Nada escrito. Ejecuta con --apply para aplicar.")
    finally:
        cur.close()
        conn.close()
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
