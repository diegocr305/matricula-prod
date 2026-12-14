/**
 * Catálogo central de roles del frontend — espejo de backend/roles.py.
 * FUENTE ÚNICA DE VERDAD para la visibilidad de pestañas/tarjetas por rol.
 *
 * Antes la visibilidad estaba repartida en listas sueltas (puedeVerAuditoria,
 * esPerfilGlobal, puedeEditar) con comparación exacta de mayúsculas, frágil ante
 * la mezcla histórica de capitalización en la BD (Colegio / COLEGIO / Director).
 * Aquí todo se compara NORMALIZADO.
 */

export type Pestana =
  | 'inicio'
  | 'matriculas'
  | 'estudiantes'
  | 'panel'       // /inicio -> Panel de Control
  | 'panel_reducido' // /inicio reducido: solo Renovación + Semáforo por curso (Matriculador / Docente_Jefe)
  | 'asistencia'
  | 'auditoria'
  | 'academico'   // Libro de clases: calendario, cursos, asistencia diaria (steering 21)
  | 'oferta'      // Oferta educativa: reconocimiento oficial, capacidad, cupos y vacantes
  | 'documentos'  // Gestion documental: actas y memorandum con firma (steering 25)
  | 'seguimiento' // Seguimiento de suspensiones de clases (REX pendientes)
  | 'usuarios';   // Usuarios y perfiles (administración de accesos)

/** UATP ve Auditoría en solo lectura. Espejo de UATP_VE_AUDITORIA en backend/roles.py. */
export const UATP_VE_AUDITORIA = true;

interface DefinicionRol {
  canonico: string;
  esSlep: boolean;     // nivel central: ve todos los establecimientos
  escribe: boolean;    // false = solo lectura (visualizador)
  pestanas: Pestana[];
  alias: string[];     // variantes normalizadas que aparecen en la BD/legado
}

const TODAS: Pestana[] = ['inicio', 'matriculas', 'estudiantes', 'panel', 'asistencia', 'auditoria', 'academico', 'oferta', 'seguimiento', 'documentos'];

const norm = (rol?: string | null) => String(rol ?? '').trim().toLowerCase();

const ROLES: DefinicionRol[] = [
  {
    canonico: 'admin_slep',
    esSlep: true,
    escribe: true,
    pestanas: [...TODAS, 'usuarios'],
    alias: ['admin_slep', 'slep', 'admin'],
  },
  {
    canonico: 'UATP',
    esSlep: true,
    escribe: false,
    pestanas: [
      'inicio', 'matriculas', 'estudiantes', 'panel', 'asistencia', 'usuarios', 'academico', 'oferta', 'seguimiento', 'documentos',
      ...(UATP_VE_AUDITORIA ? (['auditoria'] as Pestana[]) : []),
    ],
    alias: ['uatp'],
  },
  {
    canonico: 'Visualizador_SLEP',
    esSlep: true,
    escribe: false,
    pestanas: TODAS,
    alias: ['visualizador_slep', 'visualizador'],
  },
  {
    canonico: 'Planificacion_SLEP',
    esSlep: true,
    escribe: false,
    pestanas: TODAS, // sin 'usuarios'
    alias: ['planificacion_slep', 'planificacion slep', 'planificación slep'],
  },
  {
    canonico: 'Admision_SLEP',
    esSlep: true,
    escribe: true, // matricula en cualquier colegio; lo demas se restringe con helpers explicitos
    pestanas: TODAS, // sin 'usuarios'
    alias: ['admision_slep', 'admision slep', 'admisión slep'],
  },
  {
    canonico: 'Colegio',
    esSlep: false,
    escribe: true,
    // Director / directivo: todo lo de su colegio (incluye Panel y Asistencia)
    pestanas: ['inicio', 'matriculas', 'estudiantes', 'panel', 'asistencia', 'academico', 'oferta', 'documentos'],
    alias: ['colegio', 'director', 'establecimiento'],
  },
  {
    canonico: 'Matriculador',
    esSlep: false,
    escribe: true,
    // Trabajo de matrícula + Panel REDUCIDO (renovación y semáforo por curso). NO ve Panel completo ni Asistencia
    pestanas: ['inicio', 'matriculas', 'estudiantes', 'panel_reducido', 'academico', 'documentos'],
    alias: ['matriculador'],
  },
  {
    canonico: 'Visualizador_Colegio',
    esSlep: false,
    escribe: false,
    pestanas: ['inicio', 'matriculas', 'estudiantes', 'panel', 'asistencia', 'academico', 'oferta', 'documentos'],
    alias: ['visualizador_colegio'],
  },
  {
    canonico: 'Docente_Jefe',
    esSlep: false,
    escribe: true,
    pestanas: ['inicio', 'matriculas', 'estudiantes', 'panel_reducido', 'academico', 'documentos'],
    alias: ['docente_jefe', 'profesor_jefe'],
  },
];

const INDICE: Record<string, DefinicionRol> = {};
for (const def of ROLES) {
  for (const a of def.alias) INDICE[norm(a)] = def;
}

const resolver = (rol?: string | null): DefinicionRol | undefined => INDICE[norm(rol)];

export const esRolValido = (rol?: string | null): boolean => !!resolver(rol);
export const esSlep = (rol?: string | null): boolean => !!resolver(rol)?.esSlep;
export const puedeEscribir = (rol?: string | null): boolean => !!resolver(rol)?.escribe;
export const puedeVerPestana = (rol: string | null | undefined, pestana: Pestana): boolean =>
  !!resolver(rol)?.pestanas.includes(pestana);

/** ¿Ve el Panel de Control, completo o reducido? (menú, Home y guardia de ruta). */
export const puedeVerPanelDeControl = (rol?: string | null): boolean =>
  puedeVerPestana(rol, 'panel') || puedeVerPestana(rol, 'panel_reducido');
/** Solo la vista reducida (renovación + semáforo por curso): Matriculador / Docente_Jefe. */
export const esPanelReducido = (rol?: string | null): boolean =>
  !puedeVerPestana(rol, 'panel') && puedeVerPestana(rol, 'panel_reducido');

const canonicoDe = (rol?: string | null): string | undefined => resolver(rol)?.canonico;
/** Nombre canónico del rol (espejo de roles.canonico), o undefined si no es un rol conocido. */
export const rolCanonico = canonicoDe;

/** TI (admin_slep) y UATP crean/editan/desactivan accesos de colegio. */
export const puedeGestionarAccesosColegio = (rol?: string | null): boolean =>
  canonicoDe(rol) === 'admin_slep' || canonicoDe(rol) === 'UATP';

/** Solo TI (admin_slep) gestiona usuarios de nivel central. */
export const puedeGestionarUsuariosSlep = (rol?: string | null): boolean =>
  canonicoDe(rol) === 'admin_slep';

/** Solo TI (admin_slep): acciones exclusivas de Informática (espejo de roles.es_ti). */
export const esTi = (rol?: string | null): boolean => canonicoDe(rol) === 'admin_slep';

/** Roles de colegio asignables desde el módulo de usuarios (espejo de ROLES_COLEGIO_ASIGNABLES). */
/** Nombre visible de cada perfil. El valor guardado no cambia (ej. 'Colegio' se muestra como 'Director/a'). */
const ETIQUETAS_ROL: Record<string, string> = {
  admin_slep: 'TI (admin SLEP)', UATP: 'UATP', Visualizador_SLEP: 'Visualizador SLEP',
  Colegio: 'Director/a', Matriculador: 'Matriculador', Visualizador_Colegio: 'Visualizador colegio',
  Docente_Jefe: 'Profesor jefe', Planificacion_SLEP: 'Planificación SLEP',
  Admision_SLEP: 'Admisión SLEP',
};
export const etiquetaRol = (rol?: string | null): string => {
  if (!rol) return '';
  const c = canonicoDe(rol) ?? rol;
  return ETIQUETAS_ROL[c] ?? c.replace(/_/g, ' ');
};

export const ROLES_COLEGIO_ASIGNABLES = ['Colegio', 'Matriculador', 'Visualizador_Colegio', 'Docente_Jefe'] as const;
/** Roles de nivel central que solo TI asigna (espejo de ROLES_SLEP_ASIGNABLES). */
export const ROLES_SLEP_ASIGNABLES = ['admin_slep', 'UATP', 'Visualizador_SLEP', 'Planificacion_SLEP', 'Admision_SLEP'] as const;
/** Roles que aceptan alcance por curso (espejo de ROLES_CON_ALCANCE_CURSO). */
export const ROLES_CON_ALCANCE_CURSO = ['Matriculador', 'Docente_Jefe'] as const;

export const aceptaAlcanceCurso = (rol?: string | null): boolean =>
  (ROLES_CON_ALCANCE_CURSO as readonly string[]).includes(canonicoDe(rol) ?? '');

/** Toma la asistencia diaria: Profesor jefe (sus cursos), Director/a y Matriculador. Espejo de roles.puede_tomar_asistencia. */
export const puedeTomarAsistencia = (rol?: string | null): boolean =>
  ['Colegio', 'Matriculador', 'Docente_Jefe'].includes(canonicoDe(rol) ?? '');

/** Configura régimen, JEC y modificaciones del calendario de un colegio: Director/a y TI. Espejo de roles.puede_configurar_calendario. */
export const puedeConfigurarCalendario = (rol?: string | null): boolean =>
  ['Colegio', 'admin_slep'].includes(canonicoDe(rol) ?? '');

/** Registra reconocimiento oficial, capacidad y cupos de su colegio: Director/a y TI. Espejo de roles.puede_registrar_oferta. */
export const puedeRegistrarOferta = (rol?: string | null): boolean =>
  ['Colegio', 'admin_slep'].includes(canonicoDe(rol) ?? '');

/** Ve la oferta de todos los colegios: nivel central con la pestaña oferta. Espejo de roles.puede_ver_oferta_global. */
export const puedeVerOfertaGlobal = (rol?: string | null): boolean =>
  esSlep(rol) && puedeVerPestana(rol, 'oferta');

/** Vista ejecutiva del proceso de matricula (solo conteos): nivel central. Espejo de roles.puede_ver_vista_ejecutiva. */
export const puedeVerVistaEjecutiva = (rol?: string | null): boolean =>
  esSlep(rol) && puedeVerOfertaGlobal(rol);

/** Aterriza en la Vista ejecutiva al entrar (tras el login y en la raiz '/'): Visualizador_SLEP con permiso sobre ella. El resto conserva el Home. */
export const entraAVistaEjecutiva = (rol?: string | null): boolean =>
  canonicoDe(rol) === 'Visualizador_SLEP' && puedeVerVistaEjecutiva(rol);

/** Ruta de aterrizaje por defecto del rol (la raiz '/'). */
export const rutaInicioPorRol = (rol?: string | null): string =>
  entraAVistaEjecutiva(rol) ? '/vista-ejecutiva' : '/';

/** Confirma la estructura de cursos y cupos y activa el proceso anual de su colegio: Director/a y TI. Espejo de roles.puede_confirmar_proceso_anual. */
export const puedeConfirmarProcesoAnual = (rol?: string | null): boolean =>
  ['Colegio', 'admin_slep'].includes(canonicoDe(rol) ?? '');

/** Ve el editor, la proyeccion y los avisos del proceso anual de un colegio: Director/a, Visualizador_Colegio y TI. */
export const puedeVerProcesoAnualColegio = (rol?: string | null): boolean =>
  ['Colegio', 'Visualizador_Colegio', 'admin_slep'].includes(canonicoDe(rol) ?? '');

/** Crea y envia a firma actas y memorandums: Director/a, Matriculador y Profesor jefe. Espejo de reglas_documental.puede_crear. */
export const puedeCrearDocumento = (rol?: string | null): boolean =>
  ['Colegio', 'Matriculador', 'Docente_Jefe'].includes(canonicoDe(rol) ?? '');
/** Firma documentos (misma regla que la asistencia). Espejo de reglas_documental.puede_firmar. */
export const puedeFirmarDocumento = (rol?: string | null): boolean => puedeTomarAsistencia(rol);
/** Anula un documento: solo el Director/a del colegio. Espejo de reglas_documental.puede_anular. */
export const puedeAnularDocumento = (rol?: string | null): boolean => canonicoDe(rol) === 'Colegio';

/** Lee el usuario guardado en localStorage y devuelve su rol (o null). */
export const rolActual = (): string | null => {
  try {
    const raw = localStorage.getItem('usuario');
    return raw ? (JSON.parse(raw)?.rol ?? null) : null;
  } catch {
    return null;
  }
};

/** Opera sobre cualquier colegio (matricula, SAE, anula): TI y Admisión SLEP. Espejo de roles.opera_en_cualquier_colegio. */
export const operaEnCualquierColegio = (rol?: string | null): boolean =>
  ['admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Anula una matrícula con motivo: Director/a (su colegio), TI y Admisión SLEP. Espejo de roles.puede_anular_matricula. */
export const puedeAnularMatricula = (rol?: string | null): boolean =>
  ['Colegio', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');

/** Pide a UATP agregar personas al equipo de su colegio: solo el Director/a. Espejo de roles.puede_solicitar_acceso_equipo.
   *  Resuelven las solicitudes UATP y TI (puedeGestionarAccesosColegio). */
export const puedeSolicitarAccesoEquipo = (rol?: string | null): boolean =>
  canonicoDe(rol) === 'Colegio';
/** Solicita la anulación (el Director/a la resuelve): Matriculador y Profesor jefe. Espejo de roles.puede_solicitar_anulacion. */
export const puedeSolicitarAnulacion = (rol?: string | null): boolean =>
  ['Matriculador', 'Docente_Jefe'].includes(canonicoDe(rol) ?? '');
/** Registra la firma en papel con el apoderado presente: Director/a, Matriculador, Profesor jefe (sus cursos), TI y Admisión SLEP.
 *  Espejo de roles.puede_registrar_firma_manual. */
export const puedeRegistrarFirmaManual = (rol?: string | null): boolean =>
  ['Colegio', 'Matriculador', 'Docente_Jefe', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Carga la lista de resultados SAE de un colegio: Director/a, UATP, Admisión SLEP y TI. Espejo de roles.puede_cargar_lista_sae. */
export const puedeCargarListaSae = (rol?: string | null): boolean =>
  ['Colegio', 'UATP', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Ve el resumen SAE (el servidor niega a quien esta acotado por curso). Espejo de roles.puede_ver_resumen_sae. */
export const puedeVerResumenSae = (rol?: string | null): boolean =>
  ['Colegio', 'Visualizador_Colegio', 'Matriculador', 'UATP', 'Planificacion_SLEP', 'Visualizador_SLEP', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Atajo «Ver nuevos SAE pendientes» del cuadro de proyección: Director/a, Matriculador, TI y Admisión SLEP. Espejo de roles.puede_ver_nuevos_sae_pendientes. */
export const puedeVerNuevosSaePendientes = (rol?: string | null): boolean =>
  ['Colegio', 'Matriculador', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Autoriza directamente una excepcion SAE y marca No renueva: Director/a, TI y Admisión SLEP. Espejo de roles.puede_autorizar_excepcion_sae. */
export const puedeAutorizarExcepcionSae = (rol?: string | null): boolean =>
  ['Colegio', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Marca «No renueva» (con motivo) una pre-matrícula por renovar o pendiente de firma: Director/a, TI y Admisión SLEP. Espejo de roles.puede_marcar_no_renueva. */
export const puedeMarcarNoRenueva = (rol?: string | null): boolean =>
  ['Colegio', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Solicita una excepcion SAE (el Director/a la resuelve): Matriculador y Profesor jefe. Espejo de roles.puede_solicitar_excepcion_sae. */
/** Matricula o cambia de curso hacia un curso sin vacantes: Director/a (Colegio), TI y Admisión SLEP. Espejo de roles.puede_matricular_sobre_capacidad. */
export const puedeMatricularSobreCapacidad = (rol?: string | null): boolean =>
  ['Colegio', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');

export const puedeSolicitarExcepcionSae = (rol?: string | null): boolean =>
  ['Matriculador', 'Docente_Jefe'].includes(canonicoDe(rol) ?? '');

/** Ve las restricciones de personas sobre un estudiante (orden judicial): personal del colegio, TI y Admisión SLEP. El nivel central (UATP, visualizadores SLEP, Planificación) no. Espejo de roles.puede_ver_restricciones. */
export const puedeVerRestricciones = (rol?: string | null): boolean =>
  ['Colegio', 'Matriculador', 'Docente_Jefe', 'Visualizador_Colegio', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Imprime la ficha del estudiante y la ficha en blanco: personal del colegio, TI y Admisión SLEP. El nivel central de solo lectura no. Espejo de roles.puede_imprimir_ficha. */
export const puedeImprimirFicha = (rol?: string | null): boolean =>
  ['Colegio', 'Matriculador', 'Docente_Jefe', 'Visualizador_Colegio', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Descarga el listado nominal de pendientes de matrícula (con teléfonos): personal del colegio, TI y Admisión SLEP. El nivel central de solo lectura no. Espejo de roles.puede_descargar_pendientes. */
export const puedeDescargarPendientes = (rol?: string | null): boolean =>
  ['Colegio', 'Matriculador', 'Docente_Jefe', 'Visualizador_Colegio', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');
/** Registra, edita la vigencia y revoca restricciones: Director/a, TI y Admisión SLEP. Espejo de roles.puede_gestionar_restricciones. */
export const puedeGestionarRestricciones = (rol?: string | null): boolean =>
  ['Colegio', 'admin_slep', 'Admision_SLEP'].includes(canonicoDe(rol) ?? '');