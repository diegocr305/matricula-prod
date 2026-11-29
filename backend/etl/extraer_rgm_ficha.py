"""Lecturas (SOLO LECTURA) del RGM que necesita la carga: foto de la ficha actual, apoderados y cruce entre colegios."""
from .ficha import clave_apoderado_guardado
from .rut import clave_rgm

ACTIVOS = ("Activa", "Promovido", "Repitente")
SALUD = ("sistema_salud", "letra_fonasa", "cesfam", "centro_emergencia", "alergias", "diagnostico_medico",
         "medico_tratante", "medicamento", "nee", "nee_tipo")


def leer_apoderados(cur):
    """-> {clave_apoderado: {id, telefono, correo_electronico}} de TODOS los apoderados (un apoderado puede tener hermanos)."""
    cur.execute("SELECT id_apoderado, rut_pasaporte, telefono, correo_electronico, nivel_educacional FROM matriculas.apoderado")
    idx = {}
    for i, rut, tel, mail, niv in cur.fetchall():
        idx.setdefault(clave_apoderado_guardado(rut), {"id": i, "telefono": tel, "correo_electronico": mail, "nivel_educacional": niv})
    return idx


def leer_snapshot(cur, conocidos, claves):
    """-> {clave: foto de la ficha actual} para los alumnos que ya existen en el RGM."""
    ids = {conocidos[k]: k for k in claves if k in conocidos}
    if not ids:
        return {}
    cur.execute(
        f"""SELECT e.id_estudiante, e.nombres, e.apellido_paterno, e.apellido_materno, e.sexo, e.fecha_nacimiento, e.domicilio,
                   e.calle, e.numero, e.sector, e.comuna, e.correo_personal, e.correo_institucional, e.id_apoderado_principal, e.id_apoderado_suplente,
                   e.nombre_social, e.identidad_genero, e.nacionalidad, e.pueblo_originario,
                   f.id_ficha, {', '.join('f.' + c for c in SALUD)}
            FROM matriculas.estudiante e LEFT JOIN matriculas.ficha_salud f ON f.id_estudiante = e.id_estudiante
            WHERE e.id_estudiante = ANY(%s)""", (list(ids),))
    cols = ["id", "nombres", "apellido_paterno", "apellido_materno", "sexo", "fecha_nacimiento", "domicilio", "calle", "numero",
            "sector", "comuna", "correo_personal", "correo_institucional", "id_ap", "id_as",
            "nombre_social", "identidad_genero", "nacionalidad", "pueblo_originario", "id_ficha"] + list(SALUD)
    filas = [dict(zip(cols, f)) for f in cur.fetchall()]
    ap_ids = {f[c] for f in filas for c in ("id_ap", "id_as") if f[c]}
    aps = {}
    if ap_ids:
        cur.execute("SELECT id_apoderado, rut_pasaporte, telefono, correo_electronico, nivel_educacional FROM matriculas.apoderado "
                    "WHERE id_apoderado = ANY(%s)", (list(ap_ids),))
        aps = {i: {"id": i, "rut": r, "clave": clave_apoderado_guardado(r), "pendiente": str(r).startswith("PEND-"),
                   "telefono": t, "correo_electronico": m, "nivel_educacional": n} for i, r, t, m, n in cur.fetchall()}
    snap = {}
    for f in filas:
        f["principal"], f["suplente"] = aps.get(f["id_ap"]), aps.get(f["id_as"])
        f["salud"] = {"id_ficha": f["id_ficha"], **{c: f[c] for c in SALUD}} if f["id_ficha"] else None
        snap[ids[f["id"]]] = f
    return snap


def leer_vigentes_otros_colegios(cur, anio):
    """-> {clave: {rbd, ...}} de alumnos con matrícula vigente en el RGM ese año (para distinguir traslado de desvinculación)."""
    cur.execute(
        """SELECT e.run_ipe, est.rbd FROM matriculas.matricula m
           JOIN matriculas.estudiante e ON e.id_estudiante = m.id_estudiante
           JOIN matriculas.establecimiento est ON est.id_establecimiento = m.id_establecimiento
           WHERE m.anio_escolar = %s AND m.estado = ANY(%s) AND m.fecha_retiro IS NULL""", (anio, list(ACTIVOS)))
    cross = {}
    for run, rbd in cur.fetchall():
        cross.setdefault(clave_rgm(run), set()).add(str(rbd))
    return cross
