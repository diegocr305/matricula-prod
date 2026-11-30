"""Datos sintéticos compartidos por los tests del exportador EDE (sin personas reales)."""
import datetime

from ede_export import datos_establecimiento as de
from ede_export.validaciones import _modulo11


def run(n):
    """RUN con dígito verificador correcto para el número dado."""
    dv = next(d for d in [*"0123456789", "K"] if _modulo11(str(n), d))
    return f"{n}-{dv}"


def datos_local():
    return de.resolver({}, relleno=True)[0]


def mat(i, **kw):
    base = {
        "id_matricula": i, "numero_correlativo": i, "id_estudiante": i, "fecha_matricula": datetime.date(2026, 3, 2),
        "estado": "Activa", "fecha_retiro": None, "motivo_retiro": None, "cod_tipo_ensenanza": 310, "cod_grado": 1,
        "letra_curso": "A", "es_excedente": False, "numero_resolucion_excedente": None, "fecha_resolucion_excedente": None,
        "es_alumno_practica": False, "tipo_matricula": None, "estado_renovacion": None,
        "run_ipe": run(20_000_000 + i), "nombres": "Juan Carlos", "apellido_paterno": "Pérez", "apellido_materno": "Soto",
        "sexo": "Masculino", "fecha_nacimiento": datetime.date(2010, 5, 5), "domicilio": "Calle Uno 12", "calle": "Calle Uno",
        "numero": "12", "sector": "Cerro Alegre", "comuna": "VALPARAISO", "pais_origen": None, "documento_extranjero": None,
        "nacionalidad": "Chilena", "pueblo_originario": "Mapuche", "ciudad_nacimiento": "Valparaíso", "vive_con": "Madre",
        "id_apoderado_principal": 100 + i, "id_apoderado_suplente": None, "id_padre": None, "id_madre": None,
        "correo_personal": "alumno@correo.cl", "correo_institucional": None,
    }
    base.update(kw)
    return base


def apo(i, **kw):
    base = {"id_apoderado": i, "rut_pasaporte": run(10_000_000 + i), "nombres": "María José", "apellido_paterno": "Soto",
            "apellido_materno": "Rojas", "domicilio": "Calle Uno 12", "telefono": "982810561",
            "correo_electronico": "mama@correo.cl", "documento_extranjero": None, "relacion_estudiante": "Madre",
            "calle": None, "numero": None, "sector": None, "comuna": "Valparaíso", "nivel_educacional": "Media completa"}
    base.update(kw)
    return base


def lectura(mats, apos, **extra):
    return {"rbd": "1520", "nombre_colegio": "LICEO (1520)", "anio": 2026, "matriculas": mats,
            "apoderados": {a["id_apoderado"]: a for a in apos}, "salud": {}, "con_previa": set(), **extra}
