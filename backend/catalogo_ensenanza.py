"""Nombres oficiales de los códigos de tipo de enseñanza (SIGE) usados en el RGM.

Fuente única de verdad de los nombres. La usan:
- el importador SIGE (services/matricula_service.py) al crear códigos nuevos;
- apply_catalogo_ensenanza.py, que corrige los nombres ya guardados en la BD.

nivel_ede: nivel del Estándar de Datos para la Educación (01..08) al que pertenece el
código. Se usará para el correlativo del registro de matrícula (Res. Ex. 0030/2021, 5.1).
"""

PLACEHOLDER_SIGE = "Importado desde SIGE"

# codigo -> (nombre, nivel_ede)
TIPOS_ENSENANZA = {
    10:  ("Educación Parvularia", "01"),
    110: ("Enseñanza Básica", "02"),
    165: ("Educación Básica Adultos Sin Oficios", "03"),
    167: ("Educación Básica Adultos Con Oficios", "03"),
    212: ("Educación Especial Discapacidad Intelectual", "04"),
    214: ("Educación Especial Trastornos Específicos del Lenguaje", "04"),
    215: ("Educación Especial Trastornos Motores", "04"),
    216: ("Educación Especial Autismo", "04"),
    218: ("Educación Especial Discapacidad Múltiple", "04"),
    310: ("Enseñanza Media Humanista-Científica niños y jóvenes", "05"),
    363: ("Educación Media H-C Adultos", "06"),
    410: ("Enseñanza Media Técnico-Profesional Comercial niños", "07"),
    510: ("Enseñanza Media Técnico-Profesional Industrial niños", "07"),
    610: ("Enseñanza Media Técnico-Profesional Técnica niños", "07"),
    810: ("Enseñanza Media Técnico-Profesional Marítima niños", "07"),
    463: ("Educación Media T-P Adultos Comercial", "08"),
    563: ("Educación Media T-P Adultos Industrial", "08"),
    663: ("Educación Media T-P Adultos Técnica", "08"),
}


def nombre_tipo_ensenanza(codigo):
    """Nombre del código; si no está catalogado, un texto explícito (nunca el placeholder)."""
    try:
        return TIPOS_ENSENANZA[int(codigo)][0]
    except (KeyError, TypeError, ValueError):
        return f"Código {codigo} (sin nombre registrado)"
