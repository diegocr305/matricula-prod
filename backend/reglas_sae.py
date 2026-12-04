"""Reglas puras de la lista SAE (Sistema de Admision Escolar). Sin BD ni red (steering 27, plan sae-admision).
Normalizacion de estado y RUN, lectura del grado, nombre sugerido y mensajes."""
import re
import unicodedata

from services.utils import calcular_dv, es_ipe, normalizar_rut, validar_rut

ESTADO_CONTINUA = "continua"
ESTADO_NUEVO = "nuevo"
ESTADO_SE_VA = "se_va"
ESTADO_DESCONOCIDO = "desconocido"
ESTADOS_SAE = (ESTADO_CONTINUA, ESTADO_NUEVO, ESTADO_SE_VA, ESTADO_DESCONOCIDO)

MOTIVO_MIN = 10
MOTIVO_MAX = 500

MSG_LISTA_NO_CARGADA = "La lista de resultados SAE de este colegio aun no se ha cargado."
MSG_SE_VA = ("El sistema de admision indica que este estudiante no continua en este establecimiento "
             "(asignado a otro colegio). No corresponde matricularlo aqui.")
MSG_NO_POSTULO = ("Este estudiante no figura en la lista de resultados del sistema de admision para este "
                  "establecimiento. No corresponde matricularlo aqui.")
MSG_DESCONOCIDO = "Estado SAE no reconocido: {estado}. Debe revisarse antes de matricular."


def _sin_tildes(texto) -> str:
    s = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def normalizar_texto(texto) -> str:
    """Sin tildes, minusculas y espacios colapsados."""
    return re.sub(r"\s+", " ", _sin_tildes(texto).lower()).strip()


def normalizar_estado_sae(texto) -> str:
    """continua | nuevo | se_va | desconocido (decision 1). 'se va' gana sobre las demas por seguridad."""
    t = normalizar_texto(texto)
    if "se va" in t:
        return ESTADO_SE_VA
    if "nuevo" in t:
        return ESTADO_NUEVO
    if "continua" in t:
        return ESTADO_CONTINUA
    return ESTADO_DESCONOCIDO


def normalizar_run(valor):
    """RUN normalizado ('12345678-9') o None si no es un RUN/IPE valido.
    El SAE a veces trae 'RUN\\n(IPE-DV)': se usa el RUN (primer valor). Un IPE con guion y DV ('100587549-4')
    se guarda como el sistema guarda los IPE: solo digitos, sin DV."""
    partes = re.split(r"[\s(]+", str(valor or "").strip())
    primero = partes[0] if partes else ""
    if not primero:
        return None
    if validar_rut(primero):
        limpio = re.sub(r"[.\s]", "", primero)
        return limpio if "-" not in limpio and es_ipe(limpio) else normalizar_rut(primero)
    m = re.match(r"^(100\d{6,})-?([0-9kK])$", primero.replace(".", ""))
    if m and calcular_dv(m.group(1)) == m.group(2).upper():
        return m.group(1)
    return None


def parsear_grado(texto):
    """'7° básico - mañana tarde - no definido' -> (7, 'mañana tarde', texto original).
    El grado es el numero del curso dentro de su nivel (7, 8 basica; 1 a 4 media). None si no se lee."""
    original = str(texto or "").strip()
    partes = [p.strip() for p in original.split(" - ")]
    m = re.match(r"^\s*(\d{1,2})\s*[°ºo]?", partes[0]) if partes and partes[0] else None
    grado = int(m.group(1)) if m else None
    jornada = partes[1] if len(partes) > 1 and partes[1] else None
    return grado, jornada, original


def dividir_nombre_sugerido(nombre_completo) -> dict:
    """El SAE entrega 'NOMBRES APELLIDO_P APELLIDO_M' en una cadena (decision 8). Con 3 o mas palabras los dos
    ultimos son apellidos; con 2, nombre y apellido paterno; con 1, solo nombres. Es una sugerencia editable."""
    tokens = str(nombre_completo or "").split()
    if len(tokens) >= 3:
        return {"nombres": " ".join(tokens[:-2]), "apellido_paterno": tokens[-2], "apellido_materno": tokens[-1]}
    if len(tokens) == 2:
        return {"nombres": tokens[0], "apellido_paterno": tokens[1], "apellido_materno": ""}
    return {"nombres": " ".join(tokens), "apellido_paterno": "", "apellido_materno": ""}
