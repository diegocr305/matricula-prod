"""Resolución de columnas por NOMBRE de encabezado (nunca por posición).

Cada campo canónico tiene una lista de alias. Un encabezado coincide con un alias si lo contiene
como palabra(s) completas, una vez normalizado (sin acentos, sin signos, minúsculas) y mirando solo
su primera línea. Gana el alias más específico (más palabras); un mismo encabezado solo se asigna a
un campo. Los colegios pueden borrar, mover, renombrar o agregar columnas sin romper el cruce.
"""
import re
from dataclasses import dataclass
from typing import Dict, List, Tuple

from .textos import normtxt, primera_linea


@dataclass(frozen=True)
class Campo:
    nombre: str
    alias: Tuple[str, ...]
    excluir: Tuple[str, ...] = ()
    critico: bool = False


def _contiene(texto: str, alias: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", texto) is not None


def resolver_columnas(headers, campos: List[Campo]) -> Tuple[Dict[str, dict], List[str]]:
    """-> ({campo: {indice, encabezado, metodo}}, encabezados_no_reconocidos)."""
    hn = [normtxt(primera_linea(h)) for h in headers]
    candidatos = []
    for orden, c in enumerate(campos):
        for i, h in enumerate(hn):
            if not h or any(_contiene(h, e) for e in c.excluir):
                continue
            puntaje = max((len(a.split()) for a in c.alias if _contiene(h, a)), default=0)
            if puntaje:
                candidatos.append((-puntaje, orden, i, c.nombre))
    candidatos.sort()
    asignado: Dict[str, dict] = {}
    usadas = set()
    for _neg, _orden, i, nombre in candidatos:
        if nombre in asignado or i in usadas:
            continue
        asignado[nombre] = {"indice": i, "encabezado": primera_linea(headers[i]), "metodo": "encabezado"}
        usadas.add(i)
    no_reconocidas = [
        primera_linea(headers[i]) for i in range(len(headers))
        if i not in usadas and hn[i]
    ]
    return asignado, no_reconocidas


def puntaje_encabezado(headers, campos: List[Campo]) -> int:
    """Cuántos campos distintos se reconocen en una fila candidata a encabezado."""
    return len(resolver_columnas(headers, campos)[0])
