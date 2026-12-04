"""Regla pura: una matrícula en sobrecupo exige adjuntar la resolución."""


def resolucion_pendiente(es_excedente, ruta_documento_resolucion) -> bool:
    """True si la matrícula es excedente (sobrecupo) y aún no tiene resolución adjunta.
    Una ruta vacía o solo con espacios cuenta como no adjunta."""
    if not es_excedente:
        return False
    return not (str(ruta_documento_resolucion or "").strip())
