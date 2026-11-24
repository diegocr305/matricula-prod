"""Utilidades de texto y fecha para el ETL."""
import datetime as dt
import re
import unicodedata

PLACEHOLDERS_TEXTO = {"sin registro", "sin nombre", "sin apellido", "no informado", "sin asignar", "none", "nan", "nat", "-", "n/a", "s/i"}
from reglas_estudiante import FECHA_NACIMIENTO_PENDIENTE   # 1900-01-01: fecha provisoria acordada con el dueño
FECHA_RELLENO = dt.date(2000, 1, 1)   # la usaba el importador antiguo cuando SIGE no traía fecha de nacimiento


def normtxt(valor) -> str:
    """Minúsculas, sin acentos ni signos, espacios colapsados. Para comparar y buscar encabezados."""
    s = "" if valor is None else str(valor)
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def primera_linea(valor) -> str:
    """Los encabezados de la planilla traen notas en una segunda línea; interesa la primera."""
    if valor is None:
        return ""
    for linea in str(valor).replace("\r", "\n").split("\n"):
        if linea.strip():
            return linea.strip()
    return ""


def es_vacio(valor) -> bool:
    """True si no hay dato útil (vacío o texto/fecha de relleno del importador)."""
    if valor is None:
        return True
    if isinstance(valor, dt.datetime):
        valor = valor.date()
    if isinstance(valor, dt.date):
        return valor == FECHA_RELLENO or valor <= FECHA_NACIMIENTO_PENDIENTE
    if isinstance(valor, float) and valor != valor:
        return True
    s = str(valor).strip().lower()
    return s == "" or s in PLACEHOLDERS_TEXTO


def parsear_fecha(valor):
    """-> datetime.date o None. Tolera datetime, serial de Excel, texto dd-mm-aaaa / aaaa-mm-dd y
    descarta centinelas (1900-01-01) y fechas imposibles."""
    if valor is None:
        return None
    f = None
    if isinstance(valor, dt.datetime):
        f = valor.date()
    elif isinstance(valor, dt.date):
        f = valor
    elif isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if valor == valor and 7000 < float(valor) < 80000:
            f = dt.date(1899, 12, 30) + dt.timedelta(days=int(valor))
    else:
        s = str(valor).strip()
        if not s or s.lower() in PLACEHOLDERS_TEXTO:
            return None
        s = s.split(" ")[0].split("T")[0]
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%y", "%d/%m/%y"):
            try:
                f = dt.datetime.strptime(s, fmt).date()
                break
            except ValueError:
                continue
    if f is None or f.year < 1920 or f.year > 2100:
        return None
    return f


def curso_clave(valor) -> str:
    """Clave para comparar cursos entre fuentes ('7° básico A' == '7º Básico a' == '7° BASICO A')."""
    s = "" if valor is None else str(valor).replace("º", "°")
    return normtxt(s)


_ROMANOS = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}
_ORDINALES = {
    "primero": 1, "primer": 1, "1ero": 1, "1ro": 1, "1er": 1, "segundo": 2, "2do": 2, "tercero": 3, "tercer": 3,
    "3ro": 3, "3ero": 3, "3er": 3, "cuarto": 4, "4to": 4, "quinto": 5, "5to": 5, "sexto": 6, "6to": 6,
    "septimo": 7, "7mo": 7, "octavo": 8, "8vo": 8,
}


def _nivel_por_codigo(cod):
    try:
        cod = int(cod)
    except (TypeError, ValueError):
        return None
    if cod == 10:
        return "parvularia"
    if cod // 100 == 1:
        return "basica"
    if cod >= 300:
        return "media"
    return None


def curso_canonico(texto, cod=None):
    """Descompone un curso escrito de cualquier forma. Reconoce:
      regular:      '7° Básico A', 'SEPTIMO', '1ro medio C', '8A', '4M' (4° medio), 'KINDER', 'PKA'
      transición:   'Nivel de Transición 1 A', '1er nivel de Transición (Pre-kinder) A', 'NT1 A', 'NMM A'
      adultos:      '2do nivel (3° y 4° medio) B' == '2NMB' ; 'Nivel Básico 3(7° y 8° básico) A' == '3NBA'
      especial:     'Laboral 2 C' == 'LABORAL 2C PELUQUERIA' ; 'Laboral 1 A' == 'LABORAL INICIAL'
    -> {'grado', 'nivel', 'letra', 'raw'} o None. El 'nivel' se deduce del código de enseñanza si el texto no lo dice."""
    s = normtxt("" if texto is None else str(texto).replace("º", "°"))
    if not s:
        return None
    toks = s.split()
    sc = re.sub(r"\s+", "", s)                      # sin espacios: 'N T 1' -> 'nt1', 'N.M.MAYOR' -> 'nmmayor'
    base = {"grado": None, "nivel": None, "letra": None, "raw": s}
    solo_letra = lambda t: t if (t and len(t) == 1 and t.isalpha()) else None

    # --- adultos (siglas de la planilla y texto de SIGE)
    m = re.fullmatch(r"([12])\s*nm\s*([a-z])?", s)
    if m:
        return dict(base, nivel="adultos", grado=f"media-{m.group(1)}", letra=m.group(2))
    m = re.fullmatch(r"([1-4])\s*nb\s*([a-z])?", s)
    if m:
        return dict(base, nivel="adultos", grado=f"basica-{m.group(1)}", letra=m.group(2))
    if "nivel" in toks and "mayor" not in toks and "menor" not in toks and "transicion" not in toks:
        if "medio" in toks:
            n = next((_ORDINALES[t] if t in _ORDINALES else int(t) for t in toks if t in _ORDINALES or t.isdigit()), None)
            return dict(base, nivel="adultos", grado=f"media-{n}" if n else s, letra=solo_letra(toks[-1]) if len(toks) > 1 else None)
        if "basico" in toks:
            i = toks.index("basico")
            n = next((int(t) for t in toks[i + 1:] if t.isdigit()), None)
            return dict(base, nivel="adultos", grado=f"basica-{n}" if n else s, letra=solo_letra(toks[-1]))

    # --- educación especial: talleres laborales
    m = re.search(r"laboral\s*(\d|inicial)?\s*([a-z])?(?![a-z])", s)
    if m and "laboral" in toks[0:1] + [t for t in toks if t.startswith("laboral")]:
        g = 1 if m.group(1) in (None, "inicial") else int(m.group(1))
        return dict(base, nivel="especial", grado=f"laboral-{g}", letra=m.group(2))

    # --- parvularia: transición y sala cuna
    m = re.fullmatch(r"nt([12])([a-z])?", sc)
    if m:
        return dict(base, nivel="parvularia", grado=f"nt{m.group(1)}", letra=m.group(2))
    m = re.fullmatch(r"nm(?:m|mayor)([a-z])?", sc)
    if m:
        return dict(base, nivel="parvularia", grado="medio mayor", letra=m.group(1))
    m = re.fullmatch(r"pk([a-z])?", sc)
    if m:
        return dict(base, nivel="parvularia", grado="nt1", letra=m.group(1))
    m = re.fullmatch(r"k([a-z])?", sc)
    if m:
        return dict(base, nivel="parvularia", grado="nt2", letra=m.group(1))
    if "transicion" in toks:
        d = next((t for t in toks if t in ("1", "2")), None)
        if "pre" in toks and "kinder" in toks:
            d = "1"
        elif "kinder" in toks and d is None:
            d = "2"
        if d is None:
            d = "1" if "1er" in toks else "2" if "2do" in toks else None
        if d:
            return dict(base, nivel="parvularia", grado=f"nt{d}", letra=solo_letra(toks[-1]))
    for clave, grado in (("pre kinder", "nt1"), ("prekinder", "nt1"), ("nt1", "nt1"), ("kinder", "nt2"), ("nt2", "nt2"),
                         ("medio mayor", "medio mayor"), ("medio menor", "medio menor"), ("sala cuna", "sala cuna")):
        if clave in s:
            letra = toks[-1] if len(toks[-1]) == 1 and toks[-1].isalpha() and len(toks) > 1 else None
            return dict(base, grado=grado, nivel="parvularia", letra=letra)

    # --- regular: '8A', '4M', '3° básico B', 'SEPTIMO'
    m = re.fullmatch(r"([1-8])\s*([a-z])", s)
    if m:
        nivel = _nivel_por_codigo(cod)
        if m.group(2) == "m" and nivel == "media":                 # '4M' = 4° medio (la M no es una letra de sección)
            return dict(base, grado=int(m.group(1)), nivel="media", letra=None)
        return dict(base, grado=int(m.group(1)), nivel=nivel, letra=m.group(2))
    grado = None
    hay_nivel = "medio" in toks or "basico" in toks
    for t in toks:
        if t.isdigit() and 1 <= int(t) <= 8:
            grado = int(t)
            break
        if t in _ORDINALES:
            grado = _ORDINALES[t]
            break
        if hay_nivel and t in _ROMANOS:                  # 'I° medio', 'IV° medio'
            grado = _ROMANOS[t]
            break
    nivel = "media" if "medio" in toks else "basica" if "basico" in toks else _nivel_por_codigo(cod)
    letra = toks[-1] if len(toks) > 1 and len(toks[-1]) == 1 and toks[-1].isalpha() else None
    return dict(base, grado=grado, nivel=nivel, letra=letra)


def cursos_equivalentes(a, cod_a, b, cod_b):
    """True si dos textos de curso designan el mismo curso. La letra solo se compara si ambos la traen."""
    ca, cb = curso_canonico(a, cod_a), curso_canonico(b, cod_b)
    if ca is None or cb is None:
        return ca is None and cb is None
    if ca["grado"] is None or cb["grado"] is None:
        return ca["raw"] == cb["raw"]
    if ca["grado"] != cb["grado"]:
        return False
    if ca["nivel"] and cb["nivel"] and ca["nivel"] != cb["nivel"]:
        return False
    if ca["letra"] and cb["letra"] and ca["letra"] != cb["letra"]:
        return False
    return True


def normalizar_sexo(valor):
    s = normtxt(valor)
    if s in ("f", "femenino", "mujer", "fem"):
        return "Femenino"
    if s in ("m", "masculino", "hombre", "masc"):
        return "Masculino"
    return None


def normalizar_nombre(valor) -> str:
    """Para detectar diferencias reales de nombre ignorando mayúsculas, acentos y espacios."""
    return normtxt(valor)


def solo_digitos(valor) -> str:
    return re.sub(r"\D", "", "" if valor is None else str(valor))
