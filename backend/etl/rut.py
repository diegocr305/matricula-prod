"""Normalización de RUN / IPE para cruzar fuentes.

La clave de cruce es el CUERPO del RUT (sin dígito verificador). Los extranjeros pueden traer
IPE (Identificador Provisorio Escolar: 9 o más dígitos, parte con 100) o un RUN distinto según
la fuente; por eso el DV nunca se usa para cruzar, solo para detectar errores de digitación.
"""
import re
from typing import Optional

RUN_MIN = 1_000_000
RUN_MAX = 99_999_999


def dv_rut(cuerpo: str) -> str:
    """Dígito verificador (módulo 11) de un cuerpo numérico de RUN."""
    suma, mult = 0, 2
    for d in reversed(cuerpo):
        suma += int(d) * mult
        mult = 2 if mult == 7 else mult + 1
    resto = 11 - (suma % 11)
    return "0" if resto == 11 else "K" if resto == 10 else str(resto)


def a_texto(valor) -> str:
    """Convierte lo que entrega Excel/HTML a texto: 24301212.0 -> '24301212'."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return ""
    if isinstance(valor, float):
        if valor != valor:  # NaN
            return ""
        return str(int(valor)) if valor.is_integer() else str(valor)
    if isinstance(valor, int):
        return str(valor)
    s = str(valor).strip()
    if s.lower() in ("none", "nan", "nat"):
        return ""
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    return s


def es_ipe(cuerpo: str) -> bool:
    return cuerpo.isdigit() and len(cuerpo) >= 9 and cuerpo.startswith("100")


def separar_rut(valor, dv_valor=None) -> dict:
    """Separa cuerpo y DV desde cualquier presentación habitual.

    Acepta '24301212' (+ DV en otra celda), '24.301.212-1', '243012121', numérico float, IPE.
    Devuelve: cuerpo, dv, tipo ('RUN'|'IPE'|''), valido (True/False/None si no hay DV), plausible.
    """
    s = a_texto(valor).upper().replace(".", "").replace(" ", "")
    dv_in = a_texto(dv_valor).upper().replace(" ", "")
    vacio = {"cuerpo": "", "dv": "", "tipo": "", "valido": None, "plausible": False}
    if not s:
        return vacio
    if "-" in s:
        cuerpo, dv = s.rsplit("-", 1)
    else:
        cuerpo, dv = s, dv_in
        # RUN pegado al DV sin guion: termina en K, o tiene 9 dígitos que no son IPE
        if not dv_in and cuerpo and cuerpo[-1] == "K":
            cuerpo, dv = cuerpo[:-1], "K"
        elif not dv_in and cuerpo.isdigit() and len(cuerpo) == 9 and not es_ipe(cuerpo):
            cuerpo, dv = cuerpo[:-1], cuerpo[-1]
    cuerpo = re.sub(r"\D", "", cuerpo)
    dv = re.sub(r"[^0-9K]", "", dv)[:1]
    if not cuerpo:
        return vacio
    if es_ipe(cuerpo):
        return {"cuerpo": cuerpo, "dv": "", "tipo": "IPE", "valido": None, "plausible": True}
    valido = (dv == dv_rut(cuerpo)) if dv else None
    plausible = RUN_MIN <= int(cuerpo) <= RUN_MAX
    return {"cuerpo": cuerpo, "dv": dv, "tipo": "RUN", "valido": valido, "plausible": plausible}


def clave_rgm(run_ipe) -> str:
    """Clave de cruce de un run_ipe guardado en la BD ('12345678-5' o IPE sin guion)."""
    s = a_texto(run_ipe).upper().replace(".", "").replace(" ", "")
    if not s:
        return ""
    if "-" in s:
        return re.sub(r"\D", "", s.rsplit("-", 1)[0])
    digitos = re.sub(r"\D", "", s)
    if es_ipe(digitos):
        return digitos
    # sin guion se asume que el último carácter es el DV (convención histórica del RGM)
    return re.sub(r"\D", "", s[:-1]) if len(s) >= 2 else digitos


def formatear_run(cuerpo: str, dv: Optional[str] = None) -> str:
    if not cuerpo:
        return ""
    if es_ipe(cuerpo):
        return cuerpo
    return f"{cuerpo}-{dv or dv_rut(cuerpo)}"
