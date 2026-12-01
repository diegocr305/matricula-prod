"""Lectura SOLO LECTURA del RGM (Supabase, schema matriculas). Nunca ejecuta nada distinto de SELECT/WITH:
la sesión es read-only y además `ejecutar_select` rechaza cualquier otra sentencia. No usa database.py (su pool
escribe SET search_path y se comparte con la API): abre su propia conexión y califica las tablas con `matriculas.`.
La URL de conexión nunca se imprime ni se registra."""
import os
import re

from .documentos import documentos_legacy

_SOLO_LECTURA = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)
_PROHIBIDAS = re.compile(r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|call|do|merge|vacuum)\b",
                         re.IGNORECASE)


class ConexionError(RuntimeError):
    """Error de conexión sin detalles que puedan contener credenciales."""


def ejecutar_select(cur, sql, params=None):
    """Ejecuta `sql` solo si es un único SELECT/WITH; si no, lanza ValueError sin tocar la BD."""
    s = sql.strip().rstrip(";").strip()
    if ";" in s or not _SOLO_LECTURA.match(s) or _PROHIBIDAS.search(s):
        raise ValueError("El exportador solo permite sentencias SELECT/WITH de una sola instrucción")
    cur.execute(s, params)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, fila)) for fila in cur.fetchall()]


def cargar_database_url(env_file=None):
    """DATABASE_URL desde --env-file (o el entorno). Lanza ConexionError sin mostrar el valor."""
    url = None
    if env_file:
        from dotenv import dotenv_values
        url = dotenv_values(env_file).get("DATABASE_URL")
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise ConexionError("No se encontró DATABASE_URL (use --env-file o defina la variable de entorno)")
    return url


def abrir_conexion(env_file=None):
    import psycopg2
    url = cargar_database_url(env_file)
    try:
        conn = psycopg2.connect(url)
        conn.set_session(readonly=True, autocommit=False)
    except Exception as e:  # el mensaje original podría incluir el host o la URL: se informa solo el tipo
        raise ConexionError(f"No se pudo conectar a la base ({type(e).__name__})") from None
    return conn


def _expr(alias, existentes, col):
    """alias.col si la columna existe en la BD (migraciones opcionales); si no, NULL."""
    return f"{alias}.{col}" if col in existentes else f"NULL AS {col}"


def _columnas(cur, tabla):
    filas = ejecutar_select(cur, "SELECT column_name FROM information_schema.columns "
                                 "WHERE table_schema = 'matriculas' AND table_name = %s", (tabla,))
    return {f["column_name"] for f in filas}


def leer(conn, rbd, anio, *, incluir_salud=False, incluir_prematricula=False, incluir_documentos=True):
    """Devuelve la estructura que consume construccion.construir_tablas, o None si el RBD no existe."""
    cur = conn.cursor()
    try:
        est = ejecutar_select(cur, "SELECT id_establecimiento, rbd, nombre FROM matriculas.establecimiento WHERE rbd = %s",
                              (str(rbd),))
        if not est:
            return None
        id_est = est[0]["id_establecimiento"]
        ce, cm = _columnas(cur, "estudiante"), _columnas(cur, "matricula")
        cols_m = ["id_matricula", "numero_correlativo", "id_estudiante", "fecha_matricula", "estado", "fecha_retiro",
                  "motivo_retiro", "cod_tipo_ensenanza", "cod_grado", "letra_curso", "es_excedente",
                  "numero_resolucion_excedente", "fecha_resolucion_excedente", "es_alumno_practica", "tipo_matricula",
                  "estado_renovacion", "ruta_documento_traslado", "ruta_documento_resolucion"]
        cols_e = ["run_ipe", "nombres", "apellido_paterno", "apellido_materno", "sexo", "fecha_nacimiento", "domicilio",
                  "calle", "numero", "sector", "comuna", "pais_origen", "documento_extranjero", "nacionalidad",
                  "pueblo_originario", "ciudad_nacimiento", "vive_con", "id_apoderado_principal", "id_apoderado_suplente",
                  "id_padre", "id_madre", "correo_personal", "correo_institucional"]
        select = ", ".join([_expr("m", cm, c) for c in cols_m] + [_expr("e", ce, c) for c in cols_e])
        filtro_pre = "" if incluir_prematricula or "estado_renovacion" not in cm else \
            "AND COALESCE(m.estado_renovacion, '') NOT IN ('Por renovar', 'Pendiente firma')"
        matriculas = ejecutar_select(
            cur, f"SELECT {select} FROM matriculas.matricula m JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante "
                 f"WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND m.estado <> 'Anulada' {filtro_pre} "
                 f"ORDER BY m.id_matricula", (id_est, int(anio)))

        ids_ap = sorted({m[c] for m in matriculas for c in ("id_apoderado_principal", "id_apoderado_suplente", "id_padre",
                                                              "id_madre") if m.get(c)})
        apoderados = {}
        if ids_ap:
            ca = _columnas(cur, "apoderado")
            cols_a = ["id_apoderado", "rut_pasaporte", "nombres", "apellido_paterno", "apellido_materno", "domicilio",
                      "telefono", "correo_electronico", "documento_extranjero", "relacion_estudiante", "calle", "numero",
                      "sector", "comuna", "nivel_educacional", "telefono_fijo", "ruta_documento_tutor"]
            filas = ejecutar_select(cur, "SELECT " + ", ".join(_expr("a", ca, c) for c in cols_a) +
                                    " FROM matriculas.apoderado a WHERE a.id_apoderado = ANY(%s)", (ids_ap,))
            apoderados = {f["id_apoderado"]: f for f in filas}

        ids_est = sorted({m["id_estudiante"] for m in matriculas})
        salud = {}
        if incluir_salud and ids_est:
            filas = ejecutar_select(
                cur, "SELECT id_estudiante, sistema_salud, letra_fonasa, alergias, diagnostico_medico, medicamento, nee, nee_tipo "
                     "FROM matriculas.ficha_salud WHERE id_estudiante = ANY(%s)", (ids_est,))
            salud = {f["id_estudiante"]: f for f in filas}
        con_previa = set()
        if ids_est:
            filas = ejecutar_select(
                cur, "SELECT DISTINCT id_estudiante FROM matriculas.matricula WHERE id_estudiante = ANY(%s) "
                     "AND anio_escolar = %s AND estado <> 'Anulada'", (ids_est, int(anio) - 1))
            con_previa = {f["id_estudiante"] for f in filas}
        docs = []
        if incluir_documentos and matriculas:
            # solo metadatos y ruta (los bytes se descargan después, solo lectura); se ignoran los anulados
            cd = _columnas(cur, "documento_matricula")
            if cd:
                docs = ejecutar_select(
                    cur, "SELECT d.id_documento, d.id_matricula, m.id_estudiante, d.tipo, d.ruta, d.fecha_documento, "
                         "d.observacion, d.fecha_carga FROM matriculas.documento_matricula d "
                         "JOIN matriculas.matricula m ON m.id_matricula = d.id_matricula "
                         "WHERE d.id_matricula = ANY(%s) AND COALESCE(d.anulado, false) = false ORDER BY d.id_documento",
                    ([m["id_matricula"] for m in matriculas],))
            docs += documentos_legacy(matriculas, {d["ruta"] for d in docs})
        return {"rbd": str(rbd), "nombre_colegio": est[0]["nombre"], "anio": int(anio), "matriculas": matriculas,
                "apoderados": apoderados, "salud": salud, "con_previa": con_previa, "documentos": docs}
    finally:
        cur.close()
        conn.rollback()
