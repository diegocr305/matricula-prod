"""Catálogos de la ficha del Registro de Matrícula (Circular 0030 / EDE) y normalización del texto libre
que traen las planillas de los colegios. Fuente única: la usan la carga SIGE (etl) y la API.
Espejo para el frontend: frontend-matriculas/src/config/catalogosEde.ts
"""
import re
import unicodedata

# Pueblos indígenas reconocidos (Ley 19.253 y modificaciones: Diaguita 2006, Chango 2020).
PUEBLOS_ORIGINARIOS = ["Mapuche", "Aymara", "Rapa Nui", "Lickanantay (Atacameño)", "Quechua", "Colla",
                       "Diaguita", "Kawésqar", "Yagán", "Chango", "Selk'nam", "Otro"]
SIN_PUEBLO = "No pertenece a ningún pueblo originario"

NIVELES_EDUCACIONALES = ["Sin estudios", "Básica incompleta", "Básica completa", "Media incompleta",
                         "Media completa", "Técnica superior incompleta", "Técnica superior completa",
                         "Superior incompleta", "Superior completa", "Postgrado"]

IDENTIDADES_GENERO = ["Cisgénero", "Transgénero", "No binario"]

TIPOS_MATRICULA = ["Definitiva", "Provisoria"]

VIVE_CON = ["Ambos padres", "Madre", "Padre", "Abuelos", "Otro familiar", "Tutor legal", "Institución", "Otro"]

# gentilicio (normalizado, sin "/a") -> país
_PAISES = {
    "chileno": "Chile", "chilena": "Chile", "chile": "Chile",
    "venezolano": "Venezuela", "venezolana": "Venezuela", "venezuela": "Venezuela", "vezolana": "Venezuela",
    "colombiano": "Colombia", "colombiana": "Colombia", "colombina": "Colombia", "colombia": "Colombia",
    "peruano": "Perú", "peruana": "Perú", "peru": "Perú",
    "haitiano": "Haití", "haitiana": "Haití", "haiti": "Haití",
    "argentino": "Argentina", "argentina": "Argentina", "arrgentino": "Argentina",
    "ecuatoriano": "Ecuador", "ecuatoriana": "Ecuador", "boliviano": "Bolivia", "boliviana": "Bolivia",
    "cubano": "Cuba", "cubana": "Cuba", "cuba": "Cuba",
    "brasilero": "Brasil", "brasilera": "Brasil", "brasileno": "Brasil", "brasilena": "Brasil",
    "paraguayo": "Paraguay", "paraguaya": "Paraguay", "uruguayo": "Uruguay", "uruguaya": "Uruguay",
    "mexicano": "México", "mexicana": "México", "panameno": "Panamá", "panamena": "Panamá",
    "dominicano": "República Dominicana", "dominicana": "República Dominicana",
    "espanol": "España", "espanola": "España", "espana": "España", "italiano": "Italia", "italiana": "Italia",
    "aleman": "Alemania", "alemana": "Alemania", "sueco": "Suecia", "sueca": "Suecia",
    "chino": "China", "china": "China", "ruso": "Rusia", "rusa": "Rusia", "jamaicano": "Jamaica",
    "estadounidense": "Estados Unidos", "frances": "Francia", "francesa": "Francia",
}

_VACIOS = {"", "no", "si", "no aplica", "no plica", "na", "n a", "sin informacion", "sin informacioon",
           "sin informacon", "no hay informacion", "ninguno", "ninguna", "otro", "x", "0", "k"}


def _n(t) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", t).split())


def normalizar_nacionalidad(valor):
    """'Chileno/a', 'CHILENA', 'chileno /a' -> 'Chile'. None si no se reconoce."""
    t = _n(valor)
    t = re.sub(r"\s+a$", "", t)  # quita el "/a" de "chileno/a"
    return _PAISES.get(t)


def normalizar_pueblo(valor):
    t = _n(valor)
    if not t or t in _VACIOS:
        return None
    if t.startswith("no "):
        return SIN_PUEBLO
    for clave, nombre in (("mapu", "Mapuche"), ("aymara", "Aymara"), ("rapa", "Rapa Nui"), ("atacam", "Lickanantay (Atacameño)"),
                          ("lickan", "Lickanantay (Atacameño)"), ("likan", "Lickanantay (Atacameño)"), ("quechua", "Quechua"),
                          ("colla", "Colla"), ("diaguita", "Diaguita"), ("kawes", "Kawésqar"), ("yagan", "Yagán"),
                          ("chango", "Chango"), ("selk", "Selk'nam")):
        if clave in t:
            return nombre
    return None


def normalizar_nivel_educacional(valor):
    t = _n(valor).replace("imcomplet", "incomplet").replace("incomplew", "incomplet").replace("medi ", "media ")
    if not t or t in _VACIOS or t in {"estudiante"} or re.fullmatch(r"\d", t):
        return None
    if "postgrado" in t or "magister" in t or "doctorado" in t:
        return "Postgrado"
    if "sin escolaridad" in t or "sin estudios" in t:
        return "Sin estudios"
    incompleta = "incomplet" in t
    if "tec" in t and ("superior" in t or "nivel superior" in t):
        return "Técnica superior incompleta" if incompleta else "Técnica superior completa"
    if "superior" in t or "univ" in t or "profesional" in t and "tec" not in t:
        return "Superior incompleta" if incompleta else "Superior completa"
    if "tec" in t:  # técnico profesional (nivel medio)
        return "Media incompleta" if incompleta else "Media completa"
    m = re.search(r"(\d)\s*(?:ro|do|er|vo|to)?\s*(medio|basico)", t)
    if m:
        g, nivel = int(m.group(1)), m.group(2)
        if nivel == "medio":
            return "Media completa" if g >= 4 else "Media incompleta"
        return "Básica completa" if g >= 8 else "Básica incompleta"
    if "segundo medio" in t:
        return "Media incompleta"
    if "media" in t or "medio" in t:
        return "Media incompleta" if incompleta else "Media completa"
    if "basica" in t or "basico" in t:
        return "Básica incompleta" if incompleta else "Básica completa"
    return None


def normalizar_identidad_genero(valor):
    t = _n(valor)
    if "no binari" in t:
        return "No binario"
    if t.startswith("trans"):
        return "Transgénero"
    if t.startswith("cis"):
        return "Cisgénero"
    return None


def normalizar_nombre_social(valor, nombres=None):
    """Solo un nombre real distinto del registral; descarta 'NO', 'No aplica', 'Sí', etc."""
    t = _n(valor)
    if not t or t in _VACIOS or len(t) < 3 or re.search(r"\d", t):
        return None
    if nombres and t == _n(nombres) or nombres and t == _n(nombres).split(" ")[0]:
        return None
    return " ".join(p.capitalize() for p in str(valor).strip().split())
