"""Reglas puras del motor documental (actas y memorandum). Sin BD ni red (steering 25).

Tipos, estados, folio, huella canonica, codigo publico de verificacion y permisos de ver/crear/firmar/
anular/compartir. Los roles salen siempre de roles.py: aqui no hay listas de roles sueltas.
"""
import hashlib
import json
import re
import secrets
from datetime import date, datetime
from typing import Optional

import roles
from services import texto_rico

# --------------------------------------------------------------------------- tipos
# familia: 'acta' | 'memorandum'. La sigla encabeza el folio {SIGLA}-{RBD}-{ANIO}-{NNNN}.
TIPOS = {
    "acta_entrevista_apoderado": {"sigla": "ACT-ENT", "etiqueta": "Acta de entrevista con apoderado", "familia": "acta"},
    "acta_consejo_profesores": {"sigla": "ACT-CPR", "etiqueta": "Acta de consejo de profesores", "familia": "acta"},
    "acta_reunion_apoderados": {"sigla": "ACT-REU", "etiqueta": "Acta de reunión de apoderados", "familia": "acta"},
    "acta_consejo_escolar": {"sigla": "ACT-CES", "etiqueta": "Acta de consejo escolar", "familia": "acta"},
    "acta_compromiso": {"sigla": "ACT-COM", "etiqueta": "Acta de compromiso", "familia": "acta"},
    "memorandum": {"sigla": "MEM", "etiqueta": "Memorándum", "familia": "memorandum"},
}

# Campos obligatorios del 'contenido' por familia (esquema minimo, decision 1 y 16).
CAMPOS_ACTA = ("fecha", "lugar", "asistentes", "temas", "acuerdos")
CAMPOS_MEMORANDUM = ("remitente", "destinatarios", "copias", "materia", "cuerpo")

# --------------------------------------------------------------------------- estados (decision 2)
BORRADOR, EN_FIRMA, FIRMADO, RECHAZADO, ANULADO = "borrador", "en_firma", "firmado", "rechazado", "anulado"
ESTADOS = (BORRADOR, EN_FIRMA, FIRMADO, RECHAZADO, ANULADO)
TRANSICIONES = {
    BORRADOR: {EN_FIRMA, ANULADO},
    EN_FIRMA: {BORRADOR, FIRMADO, RECHAZADO, ANULADO},  # volver a borrador = retirar de firma (solo si nadie firmo)
    FIRMADO: {ANULADO},
    RECHAZADO: set(),
    ANULADO: set(),
}
ESTADOS_CONTENIDO_BLOQUEADO = (EN_FIRMA, FIRMADO, RECHAZADO, ANULADO)
ESTADOS_FIRMADOS = (FIRMADO, ANULADO)  # ya cerrados con huella: el trigger SQL los protege

# Estados del firmante
FIRMANTE_PENDIENTE, FIRMANTE_FIRMADO, FIRMANTE_RECHAZADO = "pendiente", "firmado", "rechazado"

# Norma tecnica de documentos y expedientes electronicos (verificada en bcn.cl, idNorma=1195123).
NORMA_TECNICA = "Decreto 10 de 2023 (SEGPRES), norma tecnica de documentos y expedientes electronicos"

MAX_TEXTO = 5000
MAX_ITEMS = 100


def puede_transicionar(origen: str, destino: str) -> bool:
    return destino in TRANSICIONES.get(origen, set())


def tipo_valido(tipo) -> bool:
    return tipo in TIPOS


def familia(tipo: str) -> Optional[str]:
    return TIPOS[tipo]["familia"] if tipo in TIPOS else None


def etiqueta_tipo(tipo: str) -> str:
    return TIPOS[tipo]["etiqueta"] if tipo in TIPOS else str(tipo)


def sigla(tipo: str) -> str:
    return TIPOS[tipo]["sigla"]


# --------------------------------------------------------------------------- folio (decision 3)
def formato_folio(sigla_tipo: str, rbd, anio, n: int, adenda: Optional[int] = None) -> str:
    """ACT-ENT-1520-2027-0001 / MEM-1520-2027-0003; la adenda agrega -A1, -A2 (a un folio ya formado)."""
    folio = f"{sigla_tipo}-{str(rbd).strip()}-{int(anio)}-{int(n):04d}"
    return f"{folio}-A{int(adenda)}" if adenda else folio


def folio_adenda(folio_origen: str, n: int) -> str:
    return f"{folio_origen}-A{int(n)}"


# --------------------------------------------------------------------------- huella (decision 6)
def _json_seguro(valor):
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()
    raise TypeError(f"No serializable: {type(valor)}")


def json_canonico(contenido) -> str:
    return json.dumps(contenido, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=_json_seguro)


def huella_contenido(contenido) -> str:
    """SHA-256 (hex) del JSON canonico: mismo contenido -> misma huella sin importar el orden de las claves."""
    return hashlib.sha256(json_canonico(contenido).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- codigo publico (decision 9)
ALFABETO_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_RE_CODIGO = re.compile(r"^RGM-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$")


def generar_codigo_publico() -> str:
    """RGM-XXXX-XXXX-XXXX con 12 simbolos Crockford base32 (60 bits) de secrets."""
    letras = "".join(secrets.choice(ALFABETO_CROCKFORD) for _ in range(12))
    return f"RGM-{letras[0:4]}-{letras[4:8]}-{letras[8:12]}"


def normalizar_codigo(texto) -> Optional[str]:
    """Codigo en formato canonico o None si no calza. Tolera minusculas, espacios y guiones omitidos;
    aplica la tolerancia Crockford (I,L -> 1; O -> 0)."""
    if not isinstance(texto, str) or len(texto) > 64:
        return None
    limpio = re.sub(r"[\s\-]", "", texto).upper()
    if not limpio.startswith("RGM") or len(limpio) != 15:
        return None
    cuerpo = limpio[3:].replace("I", "1").replace("L", "1").replace("O", "0")
    codigo = f"RGM-{cuerpo[0:4]}-{cuerpo[4:8]}-{cuerpo[8:12]}"
    return codigo if _RE_CODIGO.match(codigo) else None


_RE_LEGADO = re.compile(r"^VLP-(\d{1,9})-([0-9A-F]{6})$")


def parsear_codigo_legado(texto) -> Optional[tuple]:
    """(id_matricula, hash6) de un codigo VLP-{id}-{hash}, o None."""
    if not isinstance(texto, str) or len(texto) > 40:
        return None
    m = _RE_LEGADO.match(texto.strip().upper())
    return (int(m.group(1)), m.group(2)) if m else None


# --------------------------------------------------------------------------- contenido
def _texto(valor) -> str:
    return valor.strip() if isinstance(valor, str) else ""


def _lista(valor) -> list:
    return valor if isinstance(valor, list) else []


def validar_contenido(tipo: str, contenido, estricto: bool = True) -> list:
    """Lista de errores en espanol. estricto=True (enviar a firma) exige todos los campos; con False (guardar
    borrador) solo valida formas y tamanos."""
    errores = []
    if not isinstance(contenido, dict):
        return ["El contenido del documento no es válido."]
    fam = familia(tipo)
    if fam is None:
        return ["Tipo de documento no válido."]
    if contenido.get(texto_rico.CLAVE_FORMATO) not in (None, texto_rico.FORMATO_HTML):
        errores.append("Formato de texto no válido.")
    rico = texto_rico.es_html(contenido)
    errores += texto_rico.errores_largo(contenido)
    for clave, valor in contenido.items():
        limite = texto_rico.MAX_HTML if (rico and clave in texto_rico.CAMPOS_RICOS) else MAX_TEXTO
        if isinstance(valor, str) and len(valor) > limite:
            errores.append(f"El campo '{clave}' excede {limite} caracteres.")
        if isinstance(valor, list) and len(valor) > MAX_ITEMS:
            errores.append(f"El campo '{clave}' excede {MAX_ITEMS} elementos.")
    if fam == "acta":
        if estricto:
            if not _texto(contenido.get("fecha")):
                errores.append("Indique la fecha.")
            if not _texto(contenido.get("lugar")):
                errores.append("Indique el lugar.")
            if not _lista(contenido.get("asistentes")):
                errores.append("Indique al menos un asistente.")
            if not _lista(contenido.get("temas")):
                errores.append("Indique al menos un tema tratado.")
        for i, a in enumerate(_lista(contenido.get("acuerdos")), start=1):
            if not isinstance(a, dict) or (estricto and not _texto(a.get("descripcion"))):
                errores.append(f"El acuerdo {i} no tiene descripción.")
    else:
        if estricto:
            if not _texto(contenido.get("remitente")):
                errores.append("Indique el remitente.")
            if not _lista(contenido.get("destinatarios")):
                errores.append("Indique al menos un destinatario.")
            if not _texto(contenido.get("materia")):
                errores.append("Indique la materia.")
            cuerpo = contenido.get("cuerpo")
            if not (texto_rico.texto_plano(cuerpo) if rico else _texto(cuerpo)):
                errores.append("Escriba el cuerpo del memorándum.")
    return errores


def titulo_de(tipo: str, contenido: dict) -> str:
    """Titulo corto para listados: la materia del memorandum o el primer tema del acta."""
    c = contenido if isinstance(contenido, dict) else {}
    if familia(tipo) == "memorandum":
        base = _texto(c.get("materia"))
    else:
        temas = _lista(c.get("temas"))
        primero = temas[0] if temas else ""
        if isinstance(primero, dict):
            primero = primero.get("titulo", "")
        base = _texto(primero)
    return (base or etiqueta_tipo(tipo))[:200]


# --------------------------------------------------------------------------- permisos (roles.py manda)
def roles_centrales() -> tuple:
    """Roles canonicos del nivel central (no ven nada por defecto, solo lo compartido)."""
    return tuple(d["canonico"] for d in roles.ROLES.values() if d["alcance"] == "slep")


ROLES_CENTRALES = roles_centrales()


def _es_director(usuario: dict) -> bool:
    return roles.canonico(usuario.get("rol")) == roles.COLEGIO


def tiene_modulo(usuario: dict) -> bool:
    return roles.puede_ver_pestana(usuario.get("rol"), roles.TAB_DOCUMENTOS)


def puede_crear(usuario: dict) -> bool:
    """Cualquier funcionario de colegio que escribe (Director/a, Matriculador, Profesor jefe)."""
    rol = usuario.get("rol")
    return tiene_modulo(usuario) and roles.puede_escribir(rol) and not roles.es_slep(rol) and bool(usuario.get("id_establecimiento"))


def puede_firmar(usuario: dict) -> bool:
    """Firma quien puede firmar la asistencia (mismo perfil OTP): Colegio, Matriculador, Docente_Jefe."""
    return roles.puede_tomar_asistencia(usuario.get("rol"))


def puede_anular(usuario: dict) -> bool:
    """Solo el Director/a del colegio del documento."""
    return _es_director(usuario)


def _id(usuario: dict):
    v = usuario.get("id_usuario")
    return int(v) if v is not None else None


def _tiene_acceso(usuario: dict, accesos: list) -> bool:
    rol_canonico = roles.canonico(usuario.get("rol"))
    uid = _id(usuario)
    for a in accesos or []:
        if a.get("revocado_en"):
            continue
        if a.get("id_usuario") is not None and uid is not None and int(a["id_usuario"]) == uid:
            return True
        if a.get("rol") and roles.canonico(a["rol"]) == rol_canonico and rol_canonico in ROLES_CENTRALES:
            return True
    return False


def _esta_en(usuario: dict, filas: list) -> bool:
    uid = _id(usuario)
    return uid is not None and any(f.get("id_usuario") is not None and int(f["id_usuario"]) == uid for f in filas or [])


def puede_ver(usuario: dict, doc: dict, firmantes: list, destinatarios: list, accesos: list) -> bool:
    """Decision 10. El borrador es solo del redactor. Colegio ajeno: nunca. Nivel central: solo con acceso explicito.
    No sensible: todo funcionario del colegio con la pestana. Sensible: redactor, firmantes, destinatarios
    internos, accesos explicitos y Director/a del colegio."""
    if not tiene_modulo(usuario):
        return False
    uid = _id(usuario)
    es_redactor = uid is not None and doc.get("id_redactor") is not None and int(doc["id_redactor"]) == uid
    if roles.es_slep(usuario.get("rol")):
        return doc.get("estado") != BORRADOR and _tiene_acceso(usuario, accesos)
    if not usuario.get("id_establecimiento") or int(usuario["id_establecimiento"]) != int(doc["id_establecimiento"]):
        return False
    if doc.get("estado") == BORRADOR:
        return es_redactor
    if es_redactor or _es_director(usuario) or _tiene_acceso(usuario, accesos):
        return True
    if not doc.get("sensible"):
        return True
    return _esta_en(usuario, firmantes) or _esta_en(usuario, destinatarios)


def puede_compartir(usuario: dict, doc: dict, destinatarios: list) -> bool:
    """Director/a del colegio o destinatario interno de la cadena; nunca el nivel central ni un borrador."""
    if roles.es_slep(usuario.get("rol")) or doc.get("estado") == BORRADOR:
        return False
    if not usuario.get("id_establecimiento") or int(usuario["id_establecimiento"]) != int(doc["id_establecimiento"]):
        return False
    return _es_director(usuario) or _esta_en(usuario, destinatarios)


def rol_central_valido(rol) -> bool:
    return roles.canonico(rol) in ROLES_CENTRALES
