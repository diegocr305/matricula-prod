"""Reglas PURAS (sin BD) del reingreso al SLEP tras anios sin matricula y del salto de curso.

Espejo en el frontend: frontend-matriculas/src/features/matriculas/utils/reingreso.ts (mismos umbrales y textos).

Grado absoluto: basica 1..8 -> 1..8; media 1..4 -> 9..12 (8 grados de basica antes de 1° medio).
Grado esperado = ultimo grado registrado + (anio destino - anio de esa ultima matricula).
- Destino menor al ya cursado: retroceso (bloquea, como antes).
- 1 anio de diferencia: promocion / repitencia como siempre; mas de un grado de salto es SALTO.
- 2 o mas anios: destino <= esperado es REINGRESO (aviso, pide certificado de promocion); mayor es SALTO.
- Si el grado elegido coincide con el que asigna la lista SAE, nunca es salto.
- SALTO no bloquea: exige un motivo (10 a 500 caracteres) que queda en observaciones como '[Salto de curso] <motivo>'.
"""
import re
from typing import Optional

OFFSET_MEDIA = 8
MARCA_SALTO = "[Salto de curso]"
MARCA_REINGRESO = "[Reingreso SLEP]"
MOTIVO_SALTO_MIN = 10
MOTIVO_SALTO_MAX = 500

PROMOCION = "promocion"
REPITENCIA = "repitencia"
RETROCESO = "retroceso"
REINGRESO = "reingreso"
SALTO = "salto"
SIN_REGLA = "sin_regla"


TIPOS_ADULTOS = (165, 167, 363, 463, 563, 663)


def es_curso_adultos(curso: Optional[str], cod_tipo=None) -> bool:
    """EPJA / educacion de adultos ('1er nivel (1° y 2° medio)', '2do nivel (3° medio)', 'Nivel basico 1'...). Sus niveles no
    son grados anuales: la regla de salto no aplica (1er -> 2do nivel es promocion normal)."""
    try:
        if cod_tipo is not None and int(cod_tipo) in TIPOS_ADULTOS:
            return True
    except (TypeError, ValueError):
        pass
    c = (curso or "").lower()
    return "nivel" in c and "transici" not in c


def grado_absoluto_desde_rango(rango: Optional[int]) -> Optional[int]:
    """Rango de matricula_service.obtener_rango_curso (100+g basica, 200+g media) a grado absoluto. None si no aplica
    (parvularia, adultos, especial u otro)."""
    if rango is None:
        return None
    if 101 <= rango <= 108:
        return rango - 100
    if 201 <= rango <= 204:
        return OFFSET_MEDIA + (rango - 200)
    return None


def evaluar_transicion(grado_previo: Optional[int], anio_previo: Optional[int],
                       grado_destino: Optional[int], anio_destino: Optional[int],
                       coincide_sae: bool = False) -> dict:
    """Clasifica la transicion. Devuelve {tipo, anios, esperado}. tipo: promocion | repitencia | retroceso | reingreso |
    salto | sin_regla. `anios` = anio destino - anio previo (minimo 1)."""
    if grado_previo is None or grado_destino is None:
        return {"tipo": SIN_REGLA, "anios": None, "esperado": None}
    try:
        anios = int(anio_destino) - int(anio_previo)
    except (TypeError, ValueError):
        anios = 1
    anios = max(anios, 1)
    esperado = grado_previo + anios
    if grado_destino < grado_previo:
        return {"tipo": RETROCESO, "anios": anios, "esperado": esperado}
    if anios >= 2:
        if grado_destino <= esperado or coincide_sae:
            return {"tipo": REINGRESO, "anios": anios, "esperado": esperado}
        return {"tipo": SALTO, "anios": anios, "esperado": esperado}
    if grado_destino == grado_previo + 1:
        return {"tipo": PROMOCION, "anios": anios, "esperado": esperado}
    if grado_destino == grado_previo:
        return {"tipo": REPITENCIA, "anios": anios, "esperado": esperado}
    if coincide_sae:
        return {"tipo": PROMOCION, "anios": anios, "esperado": esperado}
    return {"tipo": SALTO, "anios": anios, "esperado": esperado}


def texto_reingreso(anios: int, curso_previo: str, anio_previo) -> str:
    return (f"Reingreso al SLEP después de {anios} años sin matrícula en el sistema (último registro: "
            f"{curso_previo} {anio_previo}). Solicite el certificado de promoción del último curso aprobado.")


def extraer_motivo_salto(observaciones: Optional[str]) -> Optional[str]:
    """Motivo escrito tras la marca '[Salto de curso]' (hasta el siguiente ' | ' o el final). None si no hay marca."""
    if not observaciones:
        return None
    m = re.search(re.escape(MARCA_SALTO) + r"\s*([^|]*)", observaciones)
    return m.group(1).strip() if m else None


def motivo_salto_valido(motivo: Optional[str]) -> bool:
    return motivo is not None and MOTIVO_SALTO_MIN <= len((motivo or "").strip()) <= MOTIVO_SALTO_MAX
