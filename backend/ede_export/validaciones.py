"""Validaciones puras que replican las reglas del validador oficial (check_utils.py del contenedor)."""
import re
from datetime import date, datetime
from itertools import cycle
from zoneinfo import ZoneInfo

_TZ = ZoneInfo("America/Santiago")
_RE_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def _separar_run(valor):
    """Devuelve (cuerpo, dv) como el validador oficial; (None, None) si no hay dígitos."""
    if valor is None:
        return None, None
    s = str(valor).strip().upper()
    dv = "".join(c for c in s if c.isalpha())
    cuerpo = "".join(c for c in s if c.isdigit())
    if not dv:
        dv, cuerpo = cuerpo[-1:], cuerpo[:-1]
    if not cuerpo or not dv:
        return None, None
    return cuerpo, dv


def _modulo11(cuerpo: str, dv: str) -> bool:
    s = sum(int(d) * f for d, f in zip(reversed(cuerpo), cycle(range(2, 8))))
    res = (-s) % 11
    return str(res) == dv or (dv == "K" and res == 10)


def validar_run(valor) -> bool:
    """RUN con dígito verificador correcto (módulo 11) y número <= 47.000.000 (fn3F3)."""
    cuerpo, dv = _separar_run(valor)
    return bool(cuerpo) and _modulo11(cuerpo, dv) and int(cuerpo) <= 47_000_000


def validar_ipe(valor) -> bool:
    """IPE con módulo 11 correcto y número >= 100.000.000 (fn3F4)."""
    cuerpo, dv = _separar_run(valor)
    return bool(cuerpo) and _modulo11(cuerpo, dv) and int(cuerpo) >= 100_000_000


def formatear_run(valor) -> str:
    """Forma canónica '12345678-K' (sin puntos). Solo usar con valores ya validados."""
    cuerpo, dv = _separar_run(valor)
    return f"{int(cuerpo)}-{dv}"


def normalizar_telefono_e164(valor):
    """Política del exportador: solo '+56' + 9 dígitos exactos. Cualquier otra cosa -> None (se omite y se cuenta)."""
    if valor is None:
        return None
    d = re.sub(r"\D", "", str(valor))
    if len(d) == 11 and d.startswith("56"):
        d = d[2:]
    if len(d) != 9:
        return None
    return "+56" + d


def validar_email(valor) -> bool:
    return bool(valor) and len(str(valor)) <= 128 and _RE_EMAIL.match(str(valor).strip()) is not None


def validar_numero_matricula(valor) -> bool:
    """N° de matrícula: hasta 4 dígitos (fn3F8, '^\\d{0,4}$')."""
    return isinstance(valor, str) and re.fullmatch(r"\d{0,4}", valor) is not None


def fecha_corta(valor):
    """date/datetime -> 'YYYY-MM-DD'. None si no hay fecha."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        valor = valor.date()
    return valor.isoformat() if isinstance(valor, date) else str(valor)[:10]


def fecha_larga_zona(valor):
    """date -> 'YYYY-MM-DD HH:MM:SS-04:00' con la zona de America/Santiago (-03:00 verano, -04:00 invierno)."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        valor = valor.date()
    dt = datetime(valor.year, valor.month, valor.day, 0, 0, 0, tzinfo=_TZ)
    off = dt.strftime("%z")  # +HHMM
    return f"{valor.isoformat()} 00:00:00{off[:3]}:{off[3:]}"
