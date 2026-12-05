"""Siembra como BORRADOR la estructura 2027 informada por la Direccion del RBD 1520 (steering 28).
Estructura: 7 basico A; 8 basico A,B; 1 y 2 medio A-E; 3 y 4 medio A-D (tipos 110 y 310). Escribe en oferta_educativa y curso
con capacidad y cupos NULL (salvo --capacidad-defecto N explicito) y deja el proceso en 'en_configuracion'.
- No activa el proceso ni confirma la estructura: el Director/a completa cupos y confirma desde la pantalla.
- No pisa nada: una fila de oferta que ya existe (con o sin datos) se deja intacta.
- DRY-RUN por defecto (rollback). Con --apply guarda. No imprime datos personales.
Uso (desde backend/):
    python produccion/22_sembrar_estructura_1520.py                         # DRY-RUN
    python produccion/22_sembrar_estructura_1520.py --apply
    python produccion/22_sembrar_estructura_1520.py --apply --capacidad-defecto 45   # solo si la Direccion lo indica
Prerequisitos: apply_oferta_educativa_migration.py, apply_estructura_academica_migration.py, apply_proceso_anual_migration.py.
"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import reglas_promocion as rp  # noqa: E402
from alcance_cursos import clave_curso  # noqa: E402
from services.modulo_academico import existe_tabla  # noqa: E402
RBD = "1520"
ANIO = 2027
ID_USUARIO_EJECUTOR = 9
# (tipo, grado) -> letras informadas por la directora
ESTRUCTURA = {
    (110, 7): "A", (110, 8): "AB",
    (310, 1): "ABCDE", (310, 2): "ABCDE", (310, 3): "ABCD", (310, 4): "ABCD",
}
def cursos_a_sembrar() -> list:
    """Lista de (tipo, grado, letra, etiqueta canonica)."""
    filas = []
    for (tipo, grado), letras in sorted(ESTRUCTURA.items()):
        label = f"{grado}° básico" if tipo == 110 else f"{grado}° medio"
        for letra in letras:
            filas.append((tipo, grado, letra, rp.construir_curso(label, letra)))
    return filas
def sembrar(cur, id_est: int, anio: int, capacidad_defecto, id_usuario) -> dict:
    """Inserta lo que falta. Devuelve conteos {nuevos, existentes, cursos}."""
    nuevos = existentes = cursos = 0
    for tipo, grado, letra, etiqueta in cursos_a_sembrar():
        cur.execute(
            "INSERT INTO matriculas.oferta_educativa (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta, "
            "capacidad_autorizada, cupos_ofrecidos, actualizado_por, actualizado_en) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now()) "
            "ON CONFLICT (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra) DO NOTHING",
            (id_est, anio, tipo, grado, letra, etiqueta, capacidad_defecto, capacidad_defecto, id_usuario))
        if cur.rowcount:
            nuevos += 1
        else:
            existentes += 1
        cur.execute(
            "INSERT INTO matriculas.curso (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, curso_clave, curso_etiqueta, "
            "curso_textos) VALUES (%s, %s, %s, %s, %s, %s, %s, ARRAY[%s]) "
            "ON CONFLICT (anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra) DO UPDATE SET "
            "curso_textos = (SELECT array_agg(DISTINCT x) FROM unnest(matriculas.curso.curso_textos || EXCLUDED.curso_textos) x)",
            (anio, id_est, tipo, grado, letra, clave_curso(etiqueta), etiqueta, etiqueta))
        cursos += 1
    cur.execute("INSERT INTO matriculas.proceso_anual (id_establecimiento, anio) VALUES (%s, %s) ON CONFLICT DO NOTHING", (id_est, anio))
    cur.execute("UPDATE matriculas.proceso_anual SET estado = 'en_configuracion', actualizado_en = now() "
                "WHERE id_establecimiento = %s AND anio = %s AND estado = 'no_iniciado'", (id_est, anio))
    if nuevos:
        cur.execute("INSERT INTO matriculas.proceso_anual_evento (id_establecimiento, anio, tipo, id_usuario, detalle) "
                    "VALUES (%s, %s, 'estructura_sembrada', %s, %s::jsonb)",
                    (id_est, anio, id_usuario, '{"cursos_nuevos": %d, "origen": "script 22"}' % nuevos))
    return {"nuevos": nuevos, "existentes": existentes, "cursos": cursos}
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="Guardar (por defecto DRY-RUN con rollback).")
    ap.add_argument("--capacidad-defecto", type=int, default=None, help="Capacidad y cupos iniciales (por defecto NULL).")
    ap.add_argument("--usuario-ejecutor", type=int, default=ID_USUARIO_EJECUTOR)
    ap.add_argument("--anio", type=int, default=ANIO)
    a = ap.parse_args()
    from database import get_db_connection
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        for t in ("oferta_educativa", "curso", "proceso_anual", "proceso_anual_evento"):
            if not existe_tabla(cur, t):
                print(f"ABORTADO: falta la tabla {t}. Aplique antes las migraciones del steering 28.")
                conn.rollback()
                sys.exit(1)
        cur.execute("SELECT id_establecimiento FROM matriculas.establecimiento WHERE rbd = %s", (RBD,))
        f = cur.fetchone()
        if not f:
            print(f"ABORTADO: no existe el RBD {RBD}.")
            conn.rollback()
            sys.exit(1)
        r = sembrar(cur, f[0], a.anio, a.capacidad_defecto, a.usuario_ejecutor)
        print(f"RBD {RBD} anio {a.anio}: {r['nuevos']} cursos nuevos en el borrador, {r['existentes']} ya existian (intactos).")
        if a.capacidad_defecto is None:
            print("Faltan capacidad autorizada y cupos de cada curso: el Director/a los completa y confirma en Proceso anual.")
        print("Para activar aun faltan: confirmacion de la estructura, lista SAE (o 'no aplica') y regimen del colegio.")
        if a.apply:
            conn.commit()
            print("APLICADO.")
        else:
            conn.rollback()
            print("DRY-RUN: nada se guardo. Use --apply para sembrar.")
    finally:
        cur.close()
        conn.close()
if __name__ == "__main__":
    main()
