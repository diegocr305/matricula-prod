"""
Catálogo central de roles del sistema RGM — FUENTE ÚNICA DE VERDAD.

Antes la validación de rol estaba repartida en listas hardcodeadas e inconsistentes
(unas en mayúsculas, otras con .lower()) por security.py, auth_service.py y los routers.
Este módulo centraliza:
  - qué roles existen,
  - su alcance (nivel central SLEP vs establecimiento),
  - si pueden escribir o son solo lectura,
  - a qué pestañas/paneles acceden.

Toda comparación de rol se hace NORMALIZADA (minúsculas, sin espacios) para tolerar
la mezcla histórica de capitalización que hay en la base (Colegio / COLEGIO / Director).
"""

# --- Identificadores canónicos de rol (el valor que conviene guardar en la BD) ---
ADMIN_SLEP = "admin_slep"
VISUALIZADOR_SLEP = "Visualizador_SLEP"
COLEGIO = "Colegio"
MATRICULADOR = "Matriculador"
VISUALIZADOR_COLEGIO = "Visualizador_Colegio"
DOCENTE_JEFE = "Docente_Jefe"  # acceso acotado a sus cursos (tabla acceso_curso)
PLANIFICACION_SLEP = "Planificacion_SLEP"  # nivel central, solo lectura: oferta educativa y seguimiento de suspensiones
ADMISION_SLEP = "Admision_SLEP"  # nivel central: encargada del SAE del SLEP; ve todo y matricula, carga SAE y anula en cualquier colegio
UATP = "UATP"  # Unidad de Apoyo Técnico Pedagógico: ve todo el SLEP, no escribe, administra accesos de colegio

# --- Pestañas/paneles del sistema (deben calzar con las rutas del frontend) ---
TAB_INICIO = "inicio"
TAB_MATRICULAS = "matriculas"
TAB_ESTUDIANTES = "estudiantes"
TAB_PANEL = "panel"          # /inicio -> Panel de Control (dashboard)
TAB_PANEL_REDUCIDO = "panel_reducido"  # /inicio reducido: solo Renovación + Semáforo por curso (Matriculador / Docente_Jefe)
TAB_ASISTENCIA = "asistencia"
TAB_AUDITORIA = "auditoria"  # Trazabilidad & Auditoría
TAB_USUARIOS = "usuarios"    # Usuarios y perfiles (administración de accesos)
TAB_ACADEMICO = "academico"  # Libro de clases: calendario, cursos, asistencia diaria (steering 21)
TAB_OFERTA = "oferta"            # Oferta educativa: reconocimiento oficial, capacidad, cupos y vacantes
TAB_SEGUIMIENTO = "seguimiento"  # Seguimiento de suspensiones de clases (REX pendientes)
TAB_DOCUMENTOS = "documentos"    # Gestion documental: actas y memorandum con firma OTP (steering 25)

# UATP ve Auditoría en solo lectura (punto abierto 3 del plan). Poner False para apagarlo.
# Espejo: UATP_VE_AUDITORIA en frontend-matriculas/src/config/roles.ts
UATP_VE_AUDITORIA = True

TODAS_LAS_PESTANAS = [
    TAB_INICIO, TAB_MATRICULAS, TAB_ESTUDIANTES,
    TAB_PANEL, TAB_ASISTENCIA, TAB_AUDITORIA, TAB_ACADEMICO, TAB_OFERTA, TAB_SEGUIMIENTO, TAB_DOCUMENTOS,
]


def _norm(rol) -> str:
    """Normaliza un rol a minúsculas sin espacios para comparar sin importar capitalización."""
    return str(rol or "").strip().lower()


# --- Definición de cada rol ---
# alcance:   'slep'  = nivel central, ve todos los establecimientos
#            'colegio' = acotado a su id_establecimiento
# escribe:   True si puede hacer POST/PUT/DELETE; False = solo lectura
# pestanas:  conjunto de pestañas visibles/accesibles
# alias:     otras formas (normalizadas) en que ese rol aparece en la BD/legado
ROLES = {
    _norm(ADMIN_SLEP): {
        "canonico": ADMIN_SLEP,
        "alcance": "slep",
        "escribe": True,
        "pestanas": set(TODAS_LAS_PESTANAS) | {TAB_USUARIOS},
        "alias": {"slep", "admin"},
    },
    _norm(UATP): {
        "canonico": UATP,
        "alcance": "slep",
        "escribe": False,
        "pestanas": {TAB_INICIO, TAB_MATRICULAS, TAB_ESTUDIANTES, TAB_PANEL, TAB_ASISTENCIA, TAB_USUARIOS, TAB_ACADEMICO,
                     TAB_OFERTA, TAB_SEGUIMIENTO, TAB_DOCUMENTOS}
        | ({TAB_AUDITORIA} if UATP_VE_AUDITORIA else set()),
        "alias": {"uatp"},
    },
    _norm(VISUALIZADOR_SLEP): {
        "canonico": VISUALIZADOR_SLEP,
        "alcance": "slep",
        "escribe": False,
        "pestanas": set(TODAS_LAS_PESTANAS),
        "alias": {"visualizador_slep", "visualizador"},
    },
    _norm(PLANIFICACION_SLEP): {
        "canonico": PLANIFICACION_SLEP,
        "alcance": "slep",
        "escribe": False,
        "pestanas": set(TODAS_LAS_PESTANAS),  # sin TAB_USUARIOS
        "alias": {"planificacion_slep", "planificacion slep", "planificación slep"},
    },
    _norm(ADMISION_SLEP): {
        "canonico": ADMISION_SLEP,
        "alcance": "slep",
        # Matricula en cualquier colegio. Lo que NO hace (usuarios, SIGE, proceso anual, oferta) se restringe con helpers explicitos.
        "escribe": True,
        "pestanas": set(TODAS_LAS_PESTANAS),  # sin TAB_USUARIOS
        "alias": {"admision_slep", "admision slep", "admisión slep"},
    },
    _norm(COLEGIO): {
        "canonico": COLEGIO,
        "alcance": "colegio",
        "escribe": True,
        # Director / directivo: todo lo de su colegio (incluye Panel y Asistencia)
        "pestanas": {TAB_INICIO, TAB_MATRICULAS, TAB_ESTUDIANTES, TAB_PANEL, TAB_ASISTENCIA, TAB_ACADEMICO, TAB_OFERTA, TAB_DOCUMENTOS},
        "alias": {"colegio", "director", "establecimiento", "director/a", "directora", "director(a)"},
    },
    _norm(MATRICULADOR): {
        "canonico": MATRICULADOR,
        "alcance": "colegio",
        "escribe": True,
        # Solo el trabajo de matrícula: NO ve Panel ni Asistencia
        "pestanas": {TAB_INICIO, TAB_MATRICULAS, TAB_ESTUDIANTES, TAB_PANEL_REDUCIDO, TAB_ACADEMICO, TAB_DOCUMENTOS},
        "alias": {"matriculador"},
    },
    _norm(VISUALIZADOR_COLEGIO): {
        "canonico": VISUALIZADOR_COLEGIO,
        "alcance": "colegio",
        "escribe": False,
        "pestanas": {TAB_INICIO, TAB_MATRICULAS, TAB_ESTUDIANTES, TAB_PANEL, TAB_ASISTENCIA, TAB_ACADEMICO, TAB_OFERTA, TAB_DOCUMENTOS},
        "alias": {"visualizador_colegio", "visualizador colegio"},
    },
    _norm(DOCENTE_JEFE): {
        "canonico": DOCENTE_JEFE,
        "alcance": "colegio",  # a futuro: acotado a curso vía id_curso
        "escribe": True,
        "pestanas": {TAB_INICIO, TAB_MATRICULAS, TAB_ESTUDIANTES, TAB_PANEL_REDUCIDO, TAB_ACADEMICO, TAB_DOCUMENTOS},
        "alias": {"docente_jefe", "profesor_jefe", "profesor jefe", "profesora jefe", "docente jefe"},
    },
}

# Índice inverso alias-normalizado -> clave canónica, para resolver cualquier variante.
_ALIAS_INDEX = {}
for _clave, _def in ROLES.items():
    _ALIAS_INDEX[_clave] = _clave
    for _a in _def["alias"]:
        _ALIAS_INDEX[_norm(_a)] = _clave


def _resolver(rol) -> dict | None:
    """Devuelve la definición del rol a partir de cualquier variante/capitalización."""
    clave = _ALIAS_INDEX.get(_norm(rol))
    return ROLES.get(clave) if clave else None


# ---------------------------------------------------------------------------
# API pública usada por security.py, los routers y los scripts de alta
# ---------------------------------------------------------------------------
def es_rol_valido(rol) -> bool:
    return _resolver(rol) is not None


def es_slep(rol) -> bool:
    """True si el rol es de nivel central (ve todos los establecimientos)."""
    d = _resolver(rol)
    return bool(d and d["alcance"] == "slep")


def puede_escribir(rol) -> bool:
    """True si el rol puede hacer modificaciones (no es visualizador)."""
    d = _resolver(rol)
    return bool(d and d["escribe"])


def puede_ver_pestana(rol, pestana: str) -> bool:
    d = _resolver(rol)
    return bool(d and pestana in d["pestanas"])


def pestanas_de(rol) -> list:
    d = _resolver(rol)
    return sorted(d["pestanas"]) if d else []


def canonico(rol) -> str | None:
    d = _resolver(rol)
    return d["canonico"] if d else None


# ---------------------------------------------------------------------------
# Administración de accesos (módulo "Usuarios y perfiles")
# Espejo: puedeGestionarAccesosColegio / puedeGestionarUsuariosSlep en roles.ts
# ---------------------------------------------------------------------------
# Nombre visible de cada perfil (espejo de etiquetaRol en roles.ts). El valor guardado no cambia:
# 'Colegio' se muestra como 'Director/a' (decisión del dueño, dic 2026).
ETIQUETAS_ROL = {
    ADMIN_SLEP: "TI (admin SLEP)", UATP: "UATP", VISUALIZADOR_SLEP: "Visualizador SLEP",
    COLEGIO: "Director/a", MATRICULADOR: "Matriculador", VISUALIZADOR_COLEGIO: "Visualizador colegio",
    DOCENTE_JEFE: "Profesor jefe", PLANIFICACION_SLEP: "Planificación SLEP",
    ADMISION_SLEP: "Admisión SLEP",
}


def etiqueta_rol(rol) -> str:
    c = canonico(rol) or str(rol or "")
    return ETIQUETAS_ROL.get(c, c.replace("_", " "))


# Roles de colegio que UATP / TI pueden asignar en acceso_establecimiento.
ROLES_COLEGIO_ASIGNABLES = [COLEGIO, MATRICULADOR, VISUALIZADOR_COLEGIO, DOCENTE_JEFE]
# Roles de nivel central que solo TI (admin_slep) asigna en la tabla usuario.
ROLES_SLEP_ASIGNABLES = [ADMIN_SLEP, UATP, VISUALIZADOR_SLEP, PLANIFICACION_SLEP, ADMISION_SLEP]
# Roles que aceptan alcance por curso (tabla acceso_curso).
ROLES_CON_ALCANCE_CURSO = [MATRICULADOR, DOCENTE_JEFE]


def puede_gestionar_accesos_colegio(rol) -> bool:
    """TI (admin_slep) y UATP crean/editan/desactivan accesos de colegio."""
    return canonico(rol) in (ADMIN_SLEP, UATP)


def es_ti(rol) -> bool:
    """Solo TI (admin_slep). Para acciones exclusivas de Informatica (SIGE, cargas historicas, reinicio de PIN, cierre del proceso anual)."""
    return canonico(rol) == ADMIN_SLEP


def puede_gestionar_usuarios_slep(rol) -> bool:
    """Solo TI (admin_slep) gestiona usuarios de nivel central."""
    return canonico(rol) == ADMIN_SLEP


def roles_asignables_por(rol_actor) -> list:
    """Roles canónicos que el actor puede asignar. UATP: solo roles de colegio."""
    if canonico(rol_actor) == ADMIN_SLEP:
        return list(ROLES_COLEGIO_ASIGNABLES) + list(ROLES_SLEP_ASIGNABLES)
    if canonico(rol_actor) == UATP:
        return list(ROLES_COLEGIO_ASIGNABLES)
    return []


def acepta_alcance_curso(rol) -> bool:
    return canonico(rol) in ROLES_CON_ALCANCE_CURSO


_DESCRIPCIONES = {
    ADMIN_SLEP: "Informática (TI). Ve y modifica todo el SLEP, gestiona usuarios del nivel central y accesos de colegio.",
    UATP: "UATP. Ve todos los establecimientos en modo lectura (no matricula) y administra los accesos de los colegios.",
    VISUALIZADOR_SLEP: "Nivel central, solo lectura. Ve todos los establecimientos y no puede modificar.",
    COLEGIO: "Director/a (titular o subrogante). Matricula y edita todo lo de su establecimiento; ve Panel y Asistencia.",
    MATRICULADOR: "Encargado de matrícula. Matricula y edita fichas de su establecimiento, o solo de los cursos asignados.",
    VISUALIZADOR_COLEGIO: "Consulta todo lo de su establecimiento, sin modificar.",
    DOCENTE_JEFE: "Profesor jefe. Ve y matricula únicamente los cursos que se le asignaron.",
    PLANIFICACION_SLEP: "Planificación SLEP. Nivel central, solo lectura: monitorea oferta educativa (reconocimiento oficial, capacidad, cupos) y suspensiones de clases.",
    ADMISION_SLEP: "Admisión SLEP. Encargada del Sistema de Admisión Escolar: ve todo el SLEP y matricula, carga la lista SAE, autoriza excepciones y anula matrículas en cualquier colegio. No administra usuarios, SIGE ni el proceso anual.",
}


def descripcion_rol(rol) -> str:
    """Texto en español para el panel «qué puede hacer cada perfil»."""
    return _DESCRIPCIONES.get(canonico(rol) or "", "")

# ---------------------------------------------------------------------------
# Núcleo académico (steering 21). Espejo: puedeTomarAsistencia / puedeConfigurarCalendario en roles.ts
# ---------------------------------------------------------------------------
def puede_tomar_asistencia(rol) -> bool:
    """Toma la asistencia diaria: Profesor jefe (sus cursos), Director/a y Matriculador del colegio.
    El resto (TI, UATP, visualizadores) solo lee."""
    return canonico(rol) in (COLEGIO, MATRICULADOR, DOCENTE_JEFE)


def puede_configurar_calendario(rol) -> bool:
    """Régimen, JEC y modificaciones del calendario de un colegio: Director/a (su colegio) y TI."""
    return canonico(rol) in (COLEGIO, ADMIN_SLEP)


# ---------------------------------------------------------------------------
# Oferta educativa. Espejo: puedeRegistrarOferta / puedeVerOfertaGlobal en roles.ts
# ---------------------------------------------------------------------------
def puede_registrar_oferta(rol) -> bool:
    """Registra reconocimiento oficial, capacidad y cupos de su colegio: Director/a y TI."""
    return canonico(rol) in (COLEGIO, ADMIN_SLEP)


def puede_confirmar_proceso_anual(rol) -> bool:
    """Confirma la estructura, declara el paso SAE y activa el proceso anual de su colegio (steering 28): Director/a y TI.
    Espejo: puedeConfirmarProcesoAnual en roles.ts."""
    return canonico(rol) in (COLEGIO, ADMIN_SLEP)


def puede_ver_oferta_global(rol) -> bool:
    """Ve la oferta de todos los colegios: nivel central con la pestaña oferta."""
    return es_slep(rol) and puede_ver_pestana(rol, TAB_OFERTA)
def puede_ver_vista_ejecutiva(rol) -> bool:
    """Vista ejecutiva del proceso de matricula (solo conteos): nivel central (TI, UATP, Visualizador_SLEP,
    Planificacion_SLEP, Admision_SLEP). Perfiles de colegio: no. Espejo: puedeVerVistaEjecutiva en roles.ts."""
    return es_slep(rol) and puede_ver_oferta_global(rol)


# ---------------------------------------------------------------------------
# Anulacion de matricula por error de registro (steering 26). Espejo: puedeAnularMatricula / puedeSolicitarAnulacion en roles.ts
# ---------------------------------------------------------------------------
def opera_en_cualquier_colegio(rol) -> bool:
    """Opera (matricula, carga SAE, resuelve excepciones, anula) sobre cualquier establecimiento: TI y Admision SLEP.
    Espejo: operaEnCualquierColegio en roles.ts. No implica administrar usuarios, SIGE ni el proceso anual."""
    return canonico(rol) in (ADMIN_SLEP, ADMISION_SLEP)


def puede_anular_matricula(rol) -> bool:
    """Anula una matricula con motivo: Director/a (su colegio), TI y Admision SLEP (cualquier colegio)."""
    return canonico(rol) in (COLEGIO, ADMIN_SLEP, ADMISION_SLEP)


def puede_cargar_lista_sae(rol) -> bool:
    """Carga la lista de resultados SAE: Director/a (su colegio), UATP, Admision SLEP y TI."""
    return canonico(rol) in (COLEGIO, UATP, ADMIN_SLEP, ADMISION_SLEP)


def puede_ver_resumen_sae(rol) -> bool:
    """Ve el resumen SAE y lo exporta (sin contactos)."""
    return canonico(rol) in (COLEGIO, VISUALIZADOR_COLEGIO, MATRICULADOR, UATP, PLANIFICACION_SLEP,
                             VISUALIZADOR_SLEP, ADMIN_SLEP, ADMISION_SLEP)


def puede_ver_nuevos_sae_pendientes(rol) -> bool:
    """Botón «Ver nuevos SAE pendientes» del cuadro de proyección: Director/a, Matriculador (sin alcance por curso, lo
    comprueba el servidor), TI y Admisión SLEP. Es un subconjunto de puede_ver_resumen_sae: el endpoint del resumen
    (sin contactos) queda como estaba; esto solo decide a quién se le ofrece el atajo."""
    return canonico(rol) in (COLEGIO, MATRICULADOR, ADMIN_SLEP, ADMISION_SLEP)


def puede_autorizar_excepcion_sae(rol) -> bool:
    """Autoriza directamente una excepcion SAE y resuelve solicitudes: Director/a (su colegio), TI y Admision SLEP."""
    return canonico(rol) in (COLEGIO, ADMIN_SLEP, ADMISION_SLEP)


def puede_marcar_no_renueva(rol) -> bool:
    """Marca «No renueva» (con motivo) una pre-matricula por renovar o pendiente de firma: Director/a (su colegio), TI y
    Admision SLEP. Matriculador y Docente_Jefe no. Espejo: puedeMarcarNoRenueva en roles.ts."""
    return canonico(rol) in (COLEGIO, ADMIN_SLEP, ADMISION_SLEP)
def puede_solicitar_excepcion_sae(rol) -> bool:
    """Solicita una excepcion SAE (la resuelve el Director/a)."""
    return canonico(rol) in (MATRICULADOR, DOCENTE_JEFE)


def puede_matricular_sobre_capacidad(rol) -> bool:
    """Matricula o cambia de curso hacia un curso sin vacantes (sobrecupo con resolucion): solo el Director/a (Colegio) y TI.
    Matriculador y Docente_Jefe reciben 409 del servidor. Espejo: puedeMatricularSobreCapacidad en roles.ts."""
    return canonico(rol) in (COLEGIO, ADMIN_SLEP, ADMISION_SLEP)
def puede_solicitar_acceso_equipo(rol) -> bool:
    """Pide a UATP que agregue personas al equipo de su colegio: solo el Director/a (Colegio).
    Espejo: puedeSolicitarAccesoEquipo en roles.ts. Resuelven puede_gestionar_accesos_colegio (UATP y TI)."""
    return canonico(rol) == COLEGIO
def puede_solicitar_anulacion(rol) -> bool:
    """Solicita la anulacion (el Director/a la resuelve): Matriculador y Profesor jefe."""
    return canonico(rol) in (MATRICULADOR, DOCENTE_JEFE)


def puede_registrar_firma_manual(rol) -> bool:
    """Registra la firma en papel (con el apoderado presente): Director/a, Matriculador, Profesor jefe (solo sus cursos,
    lo acota el alcance por curso), TI y Admision SLEP. UATP y visualizadores no. Espejo: puedeRegistrarFirmaManual en roles.ts."""
    return canonico(rol) in (COLEGIO, MATRICULADOR, DOCENTE_JEFE, ADMIN_SLEP, ADMISION_SLEP)


def puede_ver_restricciones(rol) -> bool:
    """Ve las restricciones de personas sobre un estudiante (orden judicial, medida de protección): personal del colegio
    del alumno (Director/a, Matriculador, Profesor jefe dentro de su alcance, Visualizador_Colegio), TI y Admision SLEP.
    El nivel central (UATP, Visualizador_SLEP, Planificacion_SLEP) no la ve. Espejo: puedeVerRestricciones en roles.ts."""
    return canonico(rol) in (COLEGIO, MATRICULADOR, DOCENTE_JEFE, VISUALIZADOR_COLEGIO, ADMIN_SLEP, ADMISION_SLEP)


def puede_imprimir_ficha(rol) -> bool:
    """Imprime la ficha del estudiante y la ficha en blanco (PDF, sin datos de salud): personal del colegio con acceso a la ficha
    (Director/a, Matriculador, Profesor jefe dentro de su alcance, Visualizador_Colegio), TI y Admision SLEP. El nivel central
    de solo lectura (UATP, Visualizador_SLEP, Planificacion_SLEP) no. Espejo: puedeImprimirFicha en roles.ts."""
    return canonico(rol) in (COLEGIO, MATRICULADOR, DOCENTE_JEFE, VISUALIZADOR_COLEGIO, ADMIN_SLEP, ADMISION_SLEP)
def puede_descargar_pendientes(rol) -> bool:
    """Descarga el listado nominal de pendientes de matricula (con telefonos y correos del apoderado): personal del colegio con
    acceso a Admision Escolar (Director/a, Matriculador, Profesor jefe dentro de su alcance, Visualizador_Colegio), TI y Admision SLEP.
    El nivel central de solo lectura (UATP, Visualizador_SLEP, Planificacion_SLEP) no. Espejo: puedeDescargarPendientes en roles.ts."""
    return canonico(rol) in (COLEGIO, MATRICULADOR, DOCENTE_JEFE, VISUALIZADOR_COLEGIO, ADMIN_SLEP, ADMISION_SLEP)
def puede_gestionar_restricciones(rol) -> bool:
    """Registra, edita la vigencia y revoca restricciones: Director/a (de un colegio donde el alumno tiene matrícula vigente),
    TI y Admision SLEP. Espejo: puedeGestionarRestricciones en roles.ts."""
    return canonico(rol) in (COLEGIO, ADMIN_SLEP, ADMISION_SLEP)