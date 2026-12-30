"""Alcance por curso de los accesos de colegio (profesor jefe / encargado de matrícula).

El alcance se guarda en matriculas.acceso_curso (una fila por curso y año concedido) y se
representa en memoria como:
  - None            -> sin restricción: todo el establecimiento.
  - frozenset de (anio, clave_curso) -> solo esos cursos. Un frozenset vacío NO ve nada
    (fail-closed: un Docente_Jefe sin cursos vigentes nunca cae en "todo el colegio").

Las funciones de este módulo son puras (sin BD) salvo `cargar_alcance`, que lee la BD con un
caché corto y un cargador inyectable para poder probarlo sin base.
"""
import re
import threading
import time
import unicodedata
from typing import Callable, Iterable, Optional

from fastapi import HTTPException

import roles
from services.utils import normalizar_texto_curso

TTL_CACHE_SEGUNDOS = 30

Alcance = Optional[frozenset]  # None = todo el colegio


# ---------------------------------------------------------------- normalización
# Alias de parvularia: «Kínder A», «2° nivel de Transición (Kinder) A» y «NT2 A» son el mismo curso.
# Pares (patrón sobre la clave ya sin tildes ni signos de grado, reemplazo) aplicados en orden. La misma lista se
# traduce a SQL en filtros_curso.sql_clave (Postgres ARE: \y en vez de \b), así Python y la base comparan igual.
ALIAS_PARVULARIA = (
    (r"\s*\((?:pre[- ]?)?kinder(?:garten)?\)", ""),
    (r"\b(?:1(?:er|ro|o)?|primer) nivel de transicion\b", "nt1"),
    (r"\b(?:2(?:do|o)?|segundo) nivel de transicion\b", "nt2"),
    (r"\bpre[- ]?kinder(?:garten)?\b", "nt1"),
    (r"\bkinder(?:garten)?\b", "nt2"),
    (r"\bnt ?1\b", "nt1"),
    (r"\bnt ?2\b", "nt2"),
)
_ALIAS_RE = tuple((re.compile(p), r) for p, r in ALIAS_PARVULARIA)


def alias_parvularia(clave: str) -> str:
    """Unifica los nombres de parvularia en una clave ya normalizada (idempotente; no toca básica ni media)."""
    for rx, reemplazo in _ALIAS_RE:
        clave = rx.sub(reemplazo, clave)
    return re.sub(r"\s+", " ", clave).strip()


def clave_texto_curso(texto) -> str:
    """Clave estable para comparar cursos: sin tildes, minúsculas, sin °/º y con espacios colapsados.
    '8° básico a', ' 8º BASICO  A ' y '8° Básico A' dan todos '8 basico a'."""
    canon = normalizar_texto_curso(texto) or ""
    # Primero se quitan los signos de grado: NFKD convertiría 'º' en la letra 'o'.
    sin_grado = str(canon).replace("°", " ").replace("º", " ").replace("ᵒ", " ")
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", sin_grado) if not unicodedata.combining(c)
    )
    return re.sub(r"\s+", " ", sin_tildes).strip().lower()


def clave_curso(texto) -> str:
    """Clave para comparar cursos: clave_texto_curso + alias de parvularia ('Kínder A' == '2° nivel de Transición (Kinder) A').
    Es la que usan el alcance por curso, la validación de accesos y filtros_curso.sql_clave."""
    return alias_parvularia(clave_texto_curso(texto))


def etiqueta_curso(texto) -> str:
    """Texto canónico para mostrar ('8° básico a' -> '8° Básico A')."""
    return normalizar_texto_curso(texto) or ""


# ---------------------------------------------------------------- alcance
def alcance_efectivo(rol, filas: Iterable) -> Alcance:
    """Construye el alcance a partir de las filas (anio, curso_clave) del acceso.

    - Rol sin alcance por curso (Colegio, Visualizador_Colegio, SLEP): None.
    - Rol con alcance por curso y con filas: frozenset de (anio, clave).
    - Docente_Jefe sin filas: frozenset vacío (no ve nada, nunca "todo").
    - Matriculador sin filas: None (todo el colegio, comportamiento histórico).
    """
    if not roles.acepta_alcance_curso(rol):
        return None
    # La clave guardada puede ser anterior a los alias ("kinder a"): se canoniza al leer.
    pares = frozenset((int(a), alias_parvularia(str(c))) for a, c in (filas or []))
    if pares:
        return pares
    return frozenset() if roles.canonico(rol) == roles.DOCENTE_JEFE else None


def curso_en_alcance(alcance: Alcance, anio, curso) -> bool:
    if alcance is None:
        return True
    if anio is None or not curso:
        return False
    try:
        return (int(anio), clave_curso(curso)) in alcance
    except (TypeError, ValueError):
        return False


def filtrar_cursos_permitidos(alcance: Alcance, anio, cursos_existentes: Iterable) -> list:
    """De los cursos existentes (texto) devuelve los permitidos en ese año."""
    cursos = [c for c in (cursos_existentes or []) if c]
    if alcance is None:
        return cursos
    return [c for c in cursos if curso_en_alcance(alcance, anio, c)]


def exigir_curso_en_alcance(usuario: dict, anio, curso) -> None:
    """Lanza 403 si el usuario tiene alcance por curso y el curso/año queda fuera."""
    alcance = (usuario or {}).get("alcance_cursos")
    if not curso_en_alcance(alcance, anio, curso):
        raise HTTPException(status_code=403, detail="Acceso denegado: el curso está fuera de los cursos asignados a su perfil.")


def condicion_alcance_sql(alcance: Alcance, anio, cursos_existentes: Iterable, alias: str = "m"):
    """Condición SQL parametrizada (sql, params) para acotar una consulta de matrículas.

    - alcance None: sin condición ('', []).
    - Con `anio`: `cursos_existentes` son textos de curso de ese año -> `alias.curso = ANY(%s)`.
    - Con `anio` None: `cursos_existentes` son pares (anio, curso) -> `(alias.anio_escolar, alias.curso) IN %s`.
    - Si nada queda permitido devuelve '1 = 0' (el llamador puede cortar sin consultar).
    """
    if alcance is None:
        return "", []
    if anio is not None:
        permitidos = filtrar_cursos_permitidos(alcance, anio, cursos_existentes)
        if not permitidos:
            return "1 = 0", []
        return f"{alias}.curso = ANY(%s)", [list(dict.fromkeys(permitidos))]
    pares = []
    for a, c in (cursos_existentes or []):
        if curso_en_alcance(alcance, a, c):
            pares.append((int(a), c))
    if not pares:
        return "1 = 0", []
    return f"({alias}.anio_escolar, {alias}.curso) IN %s", [tuple(dict.fromkeys(pares))]


# ---------------------------------------------------------------- aplicación en consultas
def _cursos_existentes(cur, id_establecimiento=None, anio=None) -> list:
    """Pares distintos (anio_escolar, curso) de matricula, para resolver el alcance por curso."""
    sql = "SELECT DISTINCT anio_escolar, curso FROM matricula WHERE curso IS NOT NULL"
    params = []
    if id_establecimiento is not None:
        sql += " AND id_establecimiento = %s"
        params.append(id_establecimiento)
    if anio is not None:
        sql += " AND anio_escolar = %s"
        params.append(anio)
    cur.execute(sql, tuple(params))
    return [(r[0], r[1]) for r in cur.fetchall()]


def condicion_alcance_matriculas(cur, alcance: Alcance, id_establecimiento=None, anio=None, alias: str = "m"):
    """(sql, params) para acotar una consulta sobre matricula al alcance por curso del usuario.
    alcance None -> ('', []). Sin cursos permitidos -> ('1 = 0', []). Lee los cursos existentes
    (DISTINCT) y compara en Python por clave normalizada; la consulta final usa el texto real
    del curso, así que aprovecha los índices existentes."""
    if alcance is None:
        return "", []
    existentes = _cursos_existentes(cur, id_establecimiento, anio)
    if anio is not None:
        return condicion_alcance_sql(alcance, anio, [c for _, c in existentes], alias)
    return condicion_alcance_sql(alcance, None, existentes, alias)


def estudiante_en_alcance(matriculas: Iterable, alcance: Alcance, id_establecimiento) -> bool:
    """Regla de acceso a la ficha de un estudiante para un usuario con alcance por curso.

    `matriculas`: filas (id_establecimiento, anio, curso) del estudiante. Se permite si no tiene
    matrícula en este colegio (postulante o traslado) o si alguna de sus matrículas en este
    colegio está en los cursos asignados. alcance None: siempre permitido."""
    if alcance is None:
        return True
    propias = [m for m in (matriculas or []) if m[0] == id_establecimiento]
    if alcance:
        # El alcance se concede por anio: las matriculas de OTROS anios (2025, 2026) no restringen el acceso (alumno que
        # continua, repite o vuelve y cuya matricula del anio vigente se anulo). Solo cuentan las de los anios con cursos asignados.
        anios = {a for a, _ in alcance}
        propias = [m for m in propias if m[1] in anios]
    if not propias:
        return True
    return any(curso_en_alcance(alcance, a, c) for _, a, c in propias)


# ---------------------------------------------------------------- carga con caché
class EstadoAcceso(dict):
    """Resultado de cargar_alcance: {'existe': bool, 'activo': bool, 'rol': str|None, 'alcance': Alcance}."""


def _cargador_bd(correo: str, id_establecimiento) -> dict:
    """Lee acceso_establecimiento + acceso_curso. Tolera que acceso_curso aún no exista
    (migración sin aplicar): en ese caso no hay filas de curso (alcance None)."""
    from database import get_db_connection  # import perezoso: evita abrir el pool al importar

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT id, rol, activo FROM acceso_establecimiento "
            "WHERE lower(correo) = %s AND id_establecimiento = %s",
            (str(correo).lower(), id_establecimiento),
        )
        fila = cur.fetchone()
        if not fila:
            return {"existe": False, "activo": True, "rol": None, "filas": []}
        filas = []
        cur.execute("SELECT to_regclass('acceso_curso') IS NOT NULL")
        if cur.fetchone()[0]:
            cur.execute(
                "SELECT anio_escolar, curso_clave FROM acceso_curso WHERE id_acceso = %s",
                (fila[0],),
            )
            filas = [(r[0], r[1]) for r in cur.fetchall()]
        return {"existe": True, "activo": bool(fila[2]), "rol": fila[1], "filas": filas}
    finally:
        cur.close()
        conn.close()


_cache: dict = {}
_lock = threading.Lock()


def invalidar_cache(correo: Optional[str] = None, id_establecimiento=None) -> None:
    """Vacía el caché (todo, o solo la entrada indicada). Llamar tras cada cambio de accesos."""
    with _lock:
        if correo is None:
            _cache.clear()
        else:
            _cache.pop((str(correo).lower(), id_establecimiento), None)


def cargar_alcance(
    correo: str,
    id_establecimiento,
    rol_token=None,
    cargador: Optional[Callable[[str, object], dict]] = None,
    ahora: Callable[[], float] = time.monotonic,
) -> EstadoAcceso:
    """Estado vigente del acceso de un funcionario de colegio, con caché de 30 s.

    Sin fila en acceso_establecimiento (usuarios legados) -> existe=False, activo=True, alcance None.
    El rol que decide el alcance es el de la fila de acceso (fresco); si no hay fila, el del token.
    """
    clave = (str(correo).lower(), id_establecimiento)
    t = ahora()
    with _lock:
        hit = _cache.get(clave)
        if hit and t - hit[0] < TTL_CACHE_SEGUNDOS:
            datos = hit[1]
        else:
            datos = None
    if datos is None:
        datos = (cargador or _cargador_bd)(correo, id_establecimiento)
        with _lock:
            _cache[clave] = (t, datos)
    rol = datos.get("rol") or rol_token
    return EstadoAcceso(
        existe=datos["existe"],
        activo=datos["activo"],
        rol=rol,
        alcance=alcance_efectivo(rol, datos.get("filas")) if datos["existe"] else None,
    )
