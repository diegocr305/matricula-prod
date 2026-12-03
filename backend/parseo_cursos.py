"""Interpretación del texto de curso de matricula.curso (texto libre) como (grado, letra).

matricula.curso es texto libre ('4° básico B', '2° Medio E', '2do nivel (3° medio) A',
'Nivel Medio Mayor A'). El grado es el cod_grado de la propia matrícula (código SIGE: en parvularia y en EPJA el texto
trae otro número, p. ej. '2° nivel de Transición (Kinder)' es grado 5 y 'Nivel Básico 3(7° y 8° básico)' es grado 3);
si la matrícula no lo trae, se toma del primer número seguido de °/º del texto ('4°'). La letra es la última palabra de una sola letra;
si no hay, se usa letra_curso de la matrícula, o '' (curso único). Función pura: se prueba sin base.
"""
import re
from typing import Optional

import alcance_cursos

_RE_GRADO = re.compile(r"(\d{1,2})\s*[°º˚]")
_RE_LETRA = re.compile(r"(?:^|\s)([A-Za-zÑñ])\s*$")


def parsear_curso(texto, cod_grado_matricula=None, letra_matricula=None) -> Optional[dict]:
    """{'grado', 'letra', 'clave', 'etiqueta', 'grado_desde_texto', 'grado_texto'} o None si no hay grado.
    `grado_texto` es el número que trae el texto (o None); `grado_desde_texto` indica que se usó ese por falta de cod_grado."""
    t = str(texto or "").strip()
    if not t:
        return None
    m = _RE_GRADO.search(t)
    grado_texto = int(m.group(1)) if m else None
    grado = int(cod_grado_matricula) if cod_grado_matricula is not None else grado_texto
    if grado is None:
        return None
    ml = _RE_LETRA.search(t)
    letra = ml.group(1).upper() if ml else str(letra_matricula or "").strip().upper()[:5]
    return {
        "grado": grado,
        "letra": letra,
        "clave": alcance_cursos.clave_curso(t),
        "etiqueta": alcance_cursos.etiqueta_curso(t),
        "grado_desde_texto": cod_grado_matricula is None and grado_texto is not None,
        "grado_texto": grado_texto,
    }
