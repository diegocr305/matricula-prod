"""Limpieza de los datos de ficha que vienen de la planilla del colegio (apoderados, contacto, salud)."""
import re

from .rut import a_texto, dv_rut, es_ipe
from .textos import normtxt

_RE_CORREO = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
VACIOS = {"", "sin registro", "sin registrar", "no informado", "sin informacion", "s/i", "n/a", "none", "nan", "-"}
_NO_NOMBRE = {"NO", "SI", "S/I", "N/A", "NN", "NO APLICA", "SIN INFORMACION", "NO TIENE"}
_NEGATIVOS = {"no", "ninguna", "ninguno", "no aplica", "no tiene", "sin alergias", "no presenta", "sin informacion"}


def texto_vacio(v) -> bool:
    return normtxt(a_texto(v)) in {normtxt(x) for x in VACIOS}


def telefono(v) -> str:
    s = a_texto(v).strip()
    d = re.sub(r"\D", "", s)
    return d[:20] if 7 <= len(d) <= 15 else ""


def correo(v) -> str:
    s = a_texto(v).strip().lower()
    return s if _RE_CORREO.match(s) else ""


def es_institucional(mail) -> bool:
    """Correo de la cuenta institucional del SLEP (va en correo_institucional, no en correo_personal)."""
    return mail.endswith("@slepvalparaiso.cl") or mail.endswith("@slepvalparaiso.gob.cl")


def nombre_valido(s) -> bool:
    """Parece un nombre de persona: sin '@', sin dígitos, no es un marcador ('#N/D', 'NO TIENE')."""
    s = a_texto(s).strip()
    return len(s) >= 3 and s.upper() not in _NO_NOMBRE and "@" not in s and not any(c.isdigit() for c in s) and not s.startswith("#")


def separar_nombre(nombre_completo):
    """'Apellido Apellido, Nombres' o 'Nombres Apellido Apellido' -> (nombres, paterno, materno)."""
    s = a_texto(nombre_completo).strip()
    if "," in s:
        izq, der = s.split(",", 1)
        aps = [p for p in izq.split() if p]
        return (der.strip()[:100] or "Apoderado", (aps[0] if aps else "Titular")[:100], (aps[1][:100] if len(aps) > 1 else None))
    partes = [p for p in s.split() if p]
    if not partes:
        return ("Apoderado", "Titular", None)
    if len(partes) == 1:
        return (partes[0][:100], "Titular", None)
    if len(partes) == 2:
        return (partes[0][:100], partes[1][:100], None)
    return (" ".join(partes[:-2])[:100], partes[-2][:100], partes[-1][:100])


def rut_apoderado(cuerpo):
    """cuerpo -> {'rut': como se guarda, 'clave': para comparar} o None si no es un RUN/IPA plausible.
    La clave es el cuerpo SIN dígito verificador: un DV mal digitado no convierte al mismo apoderado en otro.
    Un número que no es RUN ni IPE (p. ej. numeración temporal de 9 dígitos) se guarda tal cual como PROVISORIO."""
    c = re.sub(r"\D", "", a_texto(cuerpo))
    if not c:
        return None
    if es_ipe(c):
        return {"rut": c, "clave": c[:-1], "provisorio": False}
    if 1_000_000 <= int(c) <= 99_999_999:
        return {"rut": f"{c}-{dv_rut(c)}", "clave": c, "provisorio": False}
    if 5 <= len(c) <= 15:
        return {"rut": c, "clave": c[:-1], "provisorio": True}
    return None


PREFIJO_PENDIENTE = "PEND-"


def rut_pendiente(cuerpo_alumno, rol) -> str:
    """Identificador provisorio de un apoderado cuya planilla no trae RUT: PEND-<RUT alumno>-T (titular) o -S (suplente)."""
    return f"{PREFIJO_PENDIENTE}{cuerpo_alumno}-{'T' if rol == 'principal' else 'S'}"


def clave_apoderado_guardado(rut_pasaporte) -> str:
    """Clave de comparación de un rut_pasaporte ya guardado: sin puntos ni DV ('12.345.678-5' -> '12345678')."""
    return re.sub(r"[^0-9K]", "", a_texto(rut_pasaporte).upper())[:-1]


def domicilio(calle, numero, sector, comuna):
    partes = [p for p in [f"{calle or ''} {numero or ''}".strip(), sector or "", comuna or ""] if p]
    return ", ".join(partes)


def si_no(v):
    s = normtxt(a_texto(v))
    if s.startswith("si"):
        return "Sí"
    if s.startswith("no"):
        return "No"
    return None


def _t(v, n=None):
    s = a_texto(v).strip()
    if normtxt(s) in _NEGATIVOS or texto_vacio(s):
        return None
    return s[:n] if n else s


def nee_tipo(v):
    s = normtxt(a_texto(v))
    return "transitoria" if "transit" in s else "permanente" if "perman" in s else None


def salud(p) -> dict:
    """Campos de ficha_salud con valor real (los que la planilla dejó vacíos o con 'no' se omiten)."""
    letra = a_texto(p.get("salud_letra_fonasa")).strip().upper()[:1]
    d = {
        "sistema_salud": _t(p.get("salud_prevision"), 50),
        "letra_fonasa": letra if letra in ("A", "B", "C", "D") else None,
        "cesfam": _t(p.get("salud_cesfam"), 100),
        "centro_emergencia": _t(p.get("salud_centro_emergencia"), 100),
        "alergias": _t(p.get("salud_alergias")),
        "diagnostico_medico": si_no(p.get("salud_diagnostico")),
        "medico_tratante": _t(p.get("salud_medico"), 100),
        "medicamento": _t(p.get("salud_medicamento")),
        "nee": si_no(p.get("salud_nee")),
        "nee_tipo": nee_tipo(p.get("salud_nee_tipo")),
    }
    return {k: v for k, v in d.items() if v}
