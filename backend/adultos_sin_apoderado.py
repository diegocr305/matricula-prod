"""Educacion de adultos sin apoderado (steering 20/05/06).

En los establecimientos de esta lista el estudiante es adulto: el apoderado titular es OPCIONAL
y el firmante es el propio alumno. Para que SIMPLE (Edge Function `sync-matricula`, que NO se toca)
acepte su RUN, el sistema registra al propio alumno como su apoderado titular.

FUENTE UNICA de la lista de RBD. Para agregar un colegio sin tocar codigo, definir la variable de
entorno RBD_ADULTOS_SIN_APODERADO (coma-separada) en backend/.env; el frontend la lee del endpoint
GET /config/adultos-sin-apoderado. Ningun otro colegio cambia de comportamiento.
"""
import os

# 12146 = CEIA (Centro Educ. Integrada Adulto); 1507 = Centro Educativo Horizonte (carcel).
RBD_ADULTOS_SIN_APODERADO_DEFECTO = ("12146", "1507")
# Parentesco con que se registra al alumno adulto como su propio apoderado titular.
PARENTESCO_ESTUDIANTE = "Otro"  # valor del catalogo (parentescos.py / parentescos.ts)


def rbd_adultos_sin_apoderado() -> tuple:
    """RBD (texto) de los colegios sin apoderado. Variable de entorno si existe; si no, el defecto."""
    crudo = os.getenv("RBD_ADULTOS_SIN_APODERADO")
    if crudo is None or not crudo.strip():
        return RBD_ADULTOS_SIN_APODERADO_DEFECTO
    return tuple(p.strip() for p in crudo.split(",") if p.strip())


def es_rbd_sin_apoderado(rbd) -> bool:
    """True si el RBD (texto o numero) esta en la lista. Vacio o None: False."""
    if rbd is None:
        return False
    texto = str(rbd).strip()
    return texto != "" and texto in rbd_adultos_sin_apoderado()


def sql_rbd_sin_apoderado() -> str:
    """Lista SQL literal ('12146','1507') para condiciones de calidad del dato. Solo digitos (sin inyeccion);
    sin RBD validos devuelve (NULL), que nunca coincide."""
    validos = [r for r in rbd_adultos_sin_apoderado() if r.isdigit()]
    return "(" + ", ".join(f"'{r}'" for r in validos) + ")" if validos else "(NULL)"


def es_establecimiento_sin_apoderado(cur, id_establecimiento) -> bool:
    """Igual que es_rbd_sin_apoderado pero desde el id_establecimiento (lee el RBD en la BD)."""
    if not id_establecimiento:
        return False
    cur.execute("SELECT rbd FROM establecimiento WHERE id_establecimiento = %s", (id_establecimiento,))
    fila = cur.fetchone()
    return bool(fila) and es_rbd_sin_apoderado(fila[0])


def ids_establecimiento_sin_apoderado() -> list:
    """id_establecimiento de los colegios de la lista (el frontend a veces solo conoce el id). Sin BD: []."""
    from database import get_db_connection  # import diferido
    rbds = list(rbd_adultos_sin_apoderado())
    if not rbds:
        return []
    try:
        conn = get_db_connection()
    except Exception:
        return []
    try:
        cur = conn.cursor()
        cur.execute("SELECT id_establecimiento FROM establecimiento WHERE rbd = ANY(%s)", (rbds,))
        return sorted(int(f[0]) for f in cur.fetchall())
    except Exception:
        return []
    finally:
        conn.close()


def asegurar_apoderado_propio(cur, id_estudiante) -> bool:
    """Si el estudiante no tiene apoderado titular, lo registra como su propio apoderado titular
    (misma persona: RUN, nombres, domicilio y correo del alumno). Devuelve True si lo creo.
    Solo debe llamarse para colegios sin apoderado. No pisa un titular ya existente."""
    from services.utils import normalizar_rut  # import diferido (evita ciclo)
    cur.execute(
        "SELECT run_ipe, nombres, apellido_paterno, apellido_materno, domicilio, calle, numero, sector, comuna, "
        "id_apoderado_principal FROM estudiante WHERE id_estudiante = %s FOR UPDATE", (id_estudiante,))
    est = cur.fetchone()
    if not est or est[9]:
        return False
    run = normalizar_rut(est[0])
    cur.execute("SELECT id_apoderado FROM apoderado WHERE rut_pasaporte = %s", (run,))
    existente = cur.fetchone()
    if existente:
        id_apod = existente[0]
    else:
        cur.execute(
            """INSERT INTO apoderado (rut_pasaporte, nombres, apellido_paterno, apellido_materno, domicilio,
                   telefono, correo_electronico, relacion_estudiante, calle, numero, sector, comuna)
               VALUES (%s, %s, %s, %s, %s, '', '', %s, %s, %s, %s, %s) RETURNING id_apoderado""",
            (run, est[1], est[2], est[3] or "", est[4] or "Sin registrar", PARENTESCO_ESTUDIANTE,
             est[5], est[6], est[7], est[8]))
        id_apod = cur.fetchone()[0]
    cur.execute("UPDATE estudiante SET id_apoderado_principal = %s WHERE id_estudiante = %s", (id_apod, id_estudiante))
    return True
