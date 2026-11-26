"""Configuración del ETL: alias de columnas de la PLANILLA del colegio y de SIGE, y reglas.

Para soportar un encabezado nuevo que un colegio renombró, basta agregar un alias aquí.
Los alias se escriben ya normalizados (minúsculas, sin acentos ni signos).
"""
from pathlib import Path

from .columnas import Campo

RAIZ_BACKEND = Path(__file__).resolve().parent.parent
RAIZ_PROYECTO = RAIZ_BACKEND.parent
SALIDA_DEFECTO = Path(__file__).resolve().parent / "salida"


def carpeta_entrada(anio: int) -> Path:
    return RAIZ_PROYECTO / "csv pruebas" / f"matricula_{anio}"


# Estados de matrícula que cuentan como vigentes en el RGM
ESTADOS_ACTIVOS = {"Activa", "Promovido", "Repitente"}

# Cuerpos de RUT de practicantes / pruebas que se excluyen siempre
EXCLUIR_CUERPOS = {"20845517", "21749866"}

_NO_APOD = ("apoderado", "titular", "suplente", "tutor")

# ---------------------------------------------------------------- PLANILLA del colegio
CAMPOS_PLANILLA = [
    Campo("run", ("rut estudiante", "run estudiante", "rut del estudiante", "run del estudiante",
                  "rut alumno", "run alumno", "rut del alumno", "run del alumno", "rut", "run"),
          excluir=_NO_APOD + ("digito", "dv", "verificador", "medico", "empresa"), critico=True),
    Campo("dv", ("digito verificador estudiante", "digito verificador del estudiante",
                 "digito verificador alumno", "dv estudiante", "digito verificador", "dv"),
          excluir=_NO_APOD),
    Campo("nombres", ("nombres", "nombres estudiante", "nombre estudiante", "nombre del estudiante", "nombre alumno"),
          excluir=_NO_APOD + ("social", "completo", "medico", "tratante", "retiro", "diagnostico", "quien")),
    Campo("apellido_paterno", ("apellido paterno",), excluir=_NO_APOD),
    Campo("apellido_materno", ("apellido materno",), excluir=_NO_APOD),
    Campo("fecha_nacimiento", ("fecha nacimiento", "fecha de nacimiento", "nacimiento"), excluir=_NO_APOD),
    Campo("sexo", ("sexo",)),
    Campo("nombre_social", ("nombre social",)),
    Campo("identidad_genero", ("identidad de genero",)),
    Campo("nacionalidad", ("nacionalidad",)),
    Campo("pueblo_originario", ("pueblo originario",)),
    Campo("correo_estudiante", ("correo electronico estudiante", "correo estudiante", "email estudiante"), excluir=_NO_APOD),
    Campo("telefono_estudiante", ("telefono estudiante", "celular estudiante"), excluir=_NO_APOD),
    Campo("calle", ("calle",)),
    Campo("numero", ("numeracion", "numero domicilio")),
    Campo("sector", ("cerro barrio sector localidad", "cerro", "barrio", "sector", "localidad")),
    Campo("comuna", ("comuna",), excluir=("codigo",)),
    Campo("tipo_ensenanza", ("tipo de ensenanza", "tipo ensenanza")),
    Campo("curso", ("curso",), excluir=("retira", "repite", "cursar", "ultimo", "plan", "acompanamiento", "cursado")),
    Campo("sede", ("sede",)),
    Campo("n_matricula", ("no matricula", "n matricula", "numero de matricula", "nro matricula", "n de matricula")),
    Campo("fecha_matricula", ("fecha de matricula", "fecha matricula")),
    Campo("se_retira", ("se retira",)),
    Campo("fecha_retiro", ("fecha de retiro", "fecha retiro"), excluir=("observaciones",)),
    Campo("motivo_retiro", ("motivo de retiro", "motivo retiro"), excluir=("observaciones",)),
    Campo("quien_retira", ("quien efectua el retiro", "quien retira")),
    Campo("repite_nivel", ("repite el ultimo nivel", "repite ultimo nivel")),
]


def _apoderado(prefijo: str, palabra: str):
    p = prefijo
    return [
        Campo(f"{p}_nombre", (f"nombre completo del apoderado {palabra}", f"nombre completo apoderado {palabra}",
                              f"nombre apoderado {palabra}")),
        Campo(f"{p}_rut", (f"rut apoderado {palabra}", f"run apoderado {palabra}"), excluir=("digito", "verificador")),
        Campo(f"{p}_dv", (f"digito verificador apoderado {palabra}", f"dv apoderado {palabra}")),
        Campo(f"{p}_telefono", (f"telefono apoderado {palabra}", f"celular apoderado {palabra}")),
        Campo(f"{p}_correo", (f"correo electronico apoderado {palabra}", f"correo apoderado {palabra}",
                              f"email apoderado {palabra}")),
        Campo(f"{p}_nivel_educ", (f"nivel educacional apoderado {palabra}",)),
    ]


CAMPOS_PLANILLA += _apoderado("apt", "titular") + _apoderado("aps", "suplente")

# Ficha de salud (opcional). Hoy el análisis solo reporta si vienen; la carga a ficha_salud es etapa posterior.
CAMPOS_PLANILLA += [
    Campo("salud_prevision", ("tipo de prevision de salud", "prevision de salud")),
    Campo("salud_letra_fonasa", ("fonasa indique la letra", "letra fonasa")),
    Campo("salud_cesfam", ("cesfam",)),
    Campo("salud_centro_emergencia", ("centro de salud para atencion de emergencias", "centro de salud")),
    Campo("salud_alergias", ("alergias alimentarias", "alergias")),
    Campo("salud_diagnostico", ("diagnostico medico certificado",)),
    Campo("salud_medico", ("medico tratante",)),
    Campo("salud_medicamento", ("medicamento", "medicamentos")),
    Campo("salud_nee", ("tiene necesidades educativas especiales",),
          excluir=("documentacion", "transitoria", "permanente", "caracter")),
    Campo("salud_nee_tipo", ("transitoria o permanente", "transitoria permanente")),
]

# Campos que, si faltan, hacen que la planilla no sea utilizable
MINIMO_PLANILLA_ALGUNO_DE = ("nombres", "curso")   # además de 'run'

# ---------------------------------------------------------------- SIGE (.xls-HTML)
CAMPOS_SIGE = [
    Campo("anio", ("ano", "anio"), critico=True),
    Campo("rbd", ("rbd",)),
    Campo("cod_ensenanza", ("cod tipo ensenanza", "codigo tipo ensenanza")),
    Campo("cod_grado", ("cod grado", "codigo grado")),
    Campo("desc_grado", ("desc grado", "descripcion grado")),
    Campo("letra_curso", ("letra curso", "letra")),
    Campo("run", ("run", "rut"), excluir=("codigo", "comuna")),
    Campo("dv", ("digito ver", "digito verificador", "dv"), excluir=("codigo",)),
    Campo("sexo", ("genero", "sexo")),
    Campo("nombres", ("nombres",)),
    Campo("apellido_paterno", ("apellido paterno",)),
    Campo("apellido_materno", ("apellido materno",)),
    Campo("direccion", ("direccion",)),
    Campo("comuna", ("comuna residencia",), excluir=("codigo",)),
    Campo("email", ("email", "correo")),
    Campo("telefono", ("telefono",)),
    Campo("celular", ("celular",)),
    Campo("fecha_nacimiento", ("fecha nacimiento",)),
    Campo("cod_etnia", ("codigo etnia",)),
    Campo("fecha_ingreso_curso", ("fecha incorporacion curso", "fecha ingreso curso")),
    Campo("fecha_retiro", ("fecha retiro",)),
]
