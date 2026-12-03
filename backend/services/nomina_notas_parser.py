# services/nomina_notas_parser.py
"""Parser de la nómina de calificaciones SIGE (archivo '.xls' que en realidad es HTML, codificado latin-1).
Función pura: no toca la base. Devuelve filas válidas y errores (nunca lanza por una fila mala).
Reglas (steering 21):
  - Calificación 0 con Nota Conceptual (MB/B/S/I) -> concepto, nota None (nunca 0).
  - Decimales con coma o punto. Alumno Eximido SI/NO.
  - Duplicados alumno-subsector (mismo año): se informan como error y no se incluyen.
"""
import io
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

from services.utils import normalizar_rut

COLUMNAS = {
    "anio": "ano",
    "rbd": "rbd",
    "run": "run",
    "dv": "digito ver",
    "nombres": "nombres",
    "apellido_paterno": "apellido paterno",
    "apellido_materno": "apellido materno",
    "cod_tipo_ensenanza": "cod tipo ensenanza",
    "desc_grado": "desc grado",
    "cod_grado": "cod grado",
    "letra": "letra curso",
    "cod_subsector": "cod subsector",
    "desc_subsector": "desc subsector",
    "eximido": "alumno eximido",
    "concepto": "nota conceptual",
    "nota": "calificacion",
}
OBLIGATORIAS = ("anio", "rbd", "run", "dv", "cod_tipo_ensenanza", "cod_grado", "cod_subsector", "nota")
CONCEPTOS = {"MB", "B", "S", "I"}


def _clave_columna(nombre) -> str:
    """'Dígito Ver.' -> 'digito ver'; tolera tildes, mayúsculas, puntos y caracteres dañados por la codificación."""
    t = unicodedata.normalize("NFKD", str(nombre))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _texto(v) -> str:
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s.lower() in ("nan", "none", "nat") else s


def _entero(v) -> Optional[int]:
    s = _texto(v)
    if not s:
        return None
    try:
        return int(Decimal(s.replace(",", ".")))
    except (InvalidOperation, ValueError):
        return None


def _decimal(v) -> Optional[Decimal]:
    s = _texto(v).replace(",", ".")
    if not s:
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _decodificar(contenido: bytes) -> str:
    try:
        return contenido.decode("utf-8")
    except UnicodeDecodeError:
        return contenido.decode("latin-1")


def leer_tabla(origen):
    """DataFrame con la primera tabla del HTML. `origen`: ruta (str/Path) o bytes/str con el HTML."""
    import pandas as pd
    if isinstance(origen, (str, Path)) and not str(origen).lstrip().startswith("<"):
        html = _decodificar(Path(origen).read_bytes())
    elif isinstance(origen, bytes):
        html = _decodificar(origen)
    else:
        html = str(origen)
    tablas = pd.read_html(io.StringIO(html), thousands=None, keep_default_na=False)
    if not tablas:
        raise ValueError("El archivo no contiene ninguna tabla.")
    return tablas[0]


def parsear_nomina(origen) -> dict:
    """{'filas': [...], 'errores': [{'fila', 'motivo'}], 'total_leidas', 'alumnos', 'cursos', 'asignaturas', 'conceptuales', 'eximidos'}.
    Cada fila: anio, rbd, run (normalizado con DV), nombres, apellidos, cod_tipo_ensenanza, cod_grado, letra, desc_grado,
    cod_subsector, desc_subsector, nota (Decimal|None), concepto (str|None), eximido (bool)."""
    df = leer_tabla(origen)
    mapa = {_clave_columna(c): c for c in df.columns}
    faltan = [k for k in OBLIGATORIAS if COLUMNAS[k] not in mapa]
    if faltan:
        raise ValueError("Faltan columnas en la nómina: " + ", ".join(COLUMNAS[k] for k in faltan))

    def col(registro, clave):
        nombre = mapa.get(COLUMNAS[clave])
        return registro.get(nombre) if nombre is not None else None

    filas, errores, vistos = [], [], {}
    for i, reg in enumerate(df.to_dict("records"), start=2):  # fila 1 = encabezado
        def error(motivo):
            errores.append({"fila": i, "motivo": motivo})

        anio, rbd = _entero(col(reg, "anio")), _entero(col(reg, "rbd"))
        run_cuerpo, dv = _texto(col(reg, "run")), _texto(col(reg, "dv"))
        run_cuerpo = run_cuerpo[:-2] if run_cuerpo.endswith(".0") else run_cuerpo
        tipo, grado, subsector = (_entero(col(reg, "cod_tipo_ensenanza")), _entero(col(reg, "cod_grado")),
                                  _entero(col(reg, "cod_subsector")))
        if None in (anio, rbd, tipo, grado, subsector) or not run_cuerpo or not dv:
            error("faltan datos obligatorios (año, RBD, RUN/DV, tipo de enseñanza, grado o subsector)")
            continue
        run = normalizar_rut(run_cuerpo + dv)
        eximido_txt = _texto(col(reg, "eximido")).upper()
        if eximido_txt not in ("", "SI", "SÍ", "NO", "S", "N", "1", "0"):
            error(f"valor de 'Alumno Eximido' no reconocido: {eximido_txt!r}")
            continue
        eximido = eximido_txt in ("SI", "SÍ", "S", "1")
        concepto = _texto(col(reg, "concepto")).upper() or None
        if concepto is not None and concepto not in CONCEPTOS:
            error(f"nota conceptual no reconocida: {concepto!r}")
            continue
        nota_txt = _texto(col(reg, "nota"))
        nota = _decimal(col(reg, "nota"))
        if nota_txt and nota is None:
            error(f"calificación no numérica: {nota_txt!r}")
            continue
        if nota is not None and nota == 0:
            nota = None  # 0 = "sin nota numérica" (conceptual o eximido), nunca se guarda como nota
        if nota is not None and not (Decimal("1.0") <= nota <= Decimal("7.0")):
            error(f"calificación fuera de rango (1.0 a 7.0): {nota}")
            continue
        if nota is None and concepto is None and not eximido:
            error("sin nota, sin concepto y no eximido")
            continue
        clave = (run, anio, subsector)
        if clave in vistos:
            error(f"duplicado alumno-subsector (ya aparece en la fila {vistos[clave]})")
            continue
        vistos[clave] = i
        filas.append({
            "anio": anio, "rbd": rbd, "run": run,
            "nombres": _texto(col(reg, "nombres")),
            "apellidos": " ".join(p for p in (_texto(col(reg, "apellido_paterno")), _texto(col(reg, "apellido_materno"))) if p),
            "cod_tipo_ensenanza": tipo, "cod_grado": grado, "desc_grado": _texto(col(reg, "desc_grado")),
            "letra": _texto(col(reg, "letra")).upper()[:5],
            "cod_subsector": subsector, "desc_subsector": _texto(col(reg, "desc_subsector")),
            "nota": nota.quantize(Decimal("0.1")) if nota is not None else None,
            "concepto": concepto, "eximido": eximido,
        })
    return {
        "filas": filas, "errores": errores, "total_leidas": len(df),
        "alumnos": len({f["run"] for f in filas}),
        "cursos": len({(f["anio"], f["rbd"], f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]) for f in filas}),
        "asignaturas": len({f["cod_subsector"] for f in filas}),
        "conceptuales": sum(1 for f in filas if f["nota"] is None and f["concepto"]),
        "eximidos": sum(1 for f in filas if f["eximido"]),
    }
