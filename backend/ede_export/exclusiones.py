"""Establecimientos que nunca se exportan: jardines VTF (RBD 33425..33442) y el RBD de prueba '1234-5'."""

RBD_PRUEBA = "1234-5"
VTF_DESDE, VTF_HASTA = 33425, 33442  # inclusivo


def rbd_excluido(rbd) -> bool:
    """True si el RBD es el de prueba o un jardín VTF. Acepta '33425', 33425 o '33425-1'."""
    s = str(rbd).strip()
    if s == RBD_PRUEBA:
        return True
    cuerpo = s.split("-")[0].strip()
    if not cuerpo.isdigit():
        return False
    return VTF_DESDE <= int(cuerpo) <= VTF_HASTA
