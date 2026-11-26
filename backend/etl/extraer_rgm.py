"""Lectura (SOLO LECTURA) del RGM para un establecimiento y año."""
from .rut import clave_rgm

ACTIVA_PRIMERO = "CASE WHEN m.estado IN ('Activa','Promovido','Repitente') THEN 0 ELSE 1 END"


def id_establecimiento_de_rbd(cur, rbd):
    cur.execute("SELECT id_establecimiento, nombre FROM matriculas.establecimiento WHERE rbd = %s", (str(rbd),))
    fila = cur.fetchone()
    return (fila[0], fila[1]) if fila else (None, None)


def leer_estudiantes_conocidos(cur):
    """-> {clave: id_estudiante} de TODOS los estudiantes del RGM (cualquier año o colegio). Sirve para saber
    si un alumno 'nuevo' en un colegio ya existe en el sistema (llega de otro colegio o tiene historial)."""
    cur.execute("SELECT run_ipe, id_estudiante FROM matriculas.estudiante")
    conocidos = {}
    for run_ipe, id_est in cur.fetchall():
        conocidos.setdefault(clave_rgm(run_ipe), id_est)
    return conocidos


def leer_rgm(cur, id_establecimiento, anio):
    """-> {clave: registro}. Si un alumno tiene varias matrículas en el año se prefiere la vigente."""
    cur.execute(
        f"""
        SELECT e.id_estudiante, e.run_ipe, e.nombres, e.apellido_paterno, e.apellido_materno, e.sexo,
               e.fecha_nacimiento, e.domicilio, e.calle, e.numero, e.sector, e.comuna,
               m.id_matricula, m.curso, m.estado, m.cod_tipo_ensenanza, m.fecha_matricula,
               m.fecha_ingreso_curso, m.fecha_retiro, m.motivo_retiro, m.numero_correlativo,
               a.rut_pasaporte, a.nombres, a.apellido_paterno, a.telefono, a.correo_electronico,
               m.cod_grado, m.letra_curso, m.nivel_ensenanza
        FROM matriculas.matricula m
        JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante
        LEFT JOIN matriculas.apoderado a ON a.id_apoderado = e.id_apoderado_principal
        WHERE m.id_establecimiento = %s AND m.anio_escolar = %s AND m.estado <> 'Anulada'
        ORDER BY {ACTIVA_PRIMERO}, m.id_matricula DESC
        """,
        (id_establecimiento, anio),
    )
    salida = {}
    for f in cur.fetchall():
        clave = clave_rgm(f[1])
        if not clave or clave in salida:
            continue
        salida[clave] = {
            "origen": "rgm", "id_estudiante": f[0], "run_ipe": f[1],
            "nombres": f[2] or "", "apellido_paterno": f[3] or "", "apellido_materno": f[4] or "",
            "sexo": f[5], "fecha_nacimiento": f[6], "domicilio": f[7] or "", "calle": f[8] or "",
            "numero": f[9] or "", "sector": f[10] or "", "comuna": f[11] or "",
            "id_matricula": f[12], "curso": f[13] or "", "estado": f[14], "cod_ensenanza": f[15],
            "fecha_matricula": f[16], "fecha_ingreso_curso": f[17], "fecha_retiro": f[18],
            "motivo_retiro": f[19] or "", "numero_correlativo": f[20],
            "apt_rut": f[21] or "", "apt_nombre": f"{f[22] or ''} {f[23] or ''}".strip(),
            "apt_telefono": f[24] or "", "apt_correo": (f[25] or "").lower(),
            "cod_grado": f[26], "letra_curso": f[27], "nivel_ensenanza": f[28],
        }
    return salida
