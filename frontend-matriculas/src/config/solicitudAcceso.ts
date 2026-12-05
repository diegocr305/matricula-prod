/** Funciones del equipo que el Director/a puede pedir a UATP y perfil que corresponde a cada una.
 *  Espejo de backend/reglas_solicitud_acceso.py (FUNCIONES, ROLES_SOLICITABLES, MAX_PERSONAS). */
export type ClaveFuncion = 'encargado_sae' | 'encargado_matricula' | 'profesor_jefe' | 'inspectoria' | 'solo_consulta' | 'otra';
export type RolSolicitable = 'Matriculador' | 'Docente_Jefe' | 'Visualizador_Colegio';

export interface FuncionEquipo {
  clave: ClaveFuncion;
  etiqueta: string;
  rol: RolSolicitable;
  exigeCursos: boolean;
  aceptaCursos: boolean;
  /** Explicación breve del perfil que se pedirá por defecto. */
  ayuda: string;
}

export const MAX_PERSONAS = 20;
export const MOTIVO_MIN = 10;
export const MOTIVO_MAX = 500;
export const OBSERVACION_MAX = 500;

export const ROLES_SOLICITABLES: { rol: RolSolicitable; etiqueta: string }[] = [
  { rol: 'Matriculador', etiqueta: 'Matriculador' },
  { rol: 'Docente_Jefe', etiqueta: 'Profesor jefe' },
  { rol: 'Visualizador_Colegio', etiqueta: 'Visualizador del colegio' },
];

export const FUNCIONES: FuncionEquipo[] = [
  {
    clave: 'encargado_sae', etiqueta: 'Encargado/a SAE del establecimiento', rol: 'Matriculador', exigeCursos: false, aceptaCursos: false,
    ayuda: 'Perfil Matriculador: crea y confirma pre-matrículas y ve el resumen de la lista SAE. La lista SAE la carga el Director/a.',
  },
  {
    clave: 'encargado_matricula', etiqueta: 'Encargado/a de matrícula', rol: 'Matriculador', exigeCursos: false, aceptaCursos: true,
    ayuda: 'Perfil Matriculador: registra matrículas de todo el colegio, o solo de los cursos que marque.',
  },
  {
    clave: 'profesor_jefe', etiqueta: 'Profesor/a jefe', rol: 'Docente_Jefe', exigeCursos: true, aceptaCursos: true,
    ayuda: 'Perfil Profesor jefe: ve y apoya solo a los cursos que marque (al menos uno).',
  },
  {
    clave: 'inspectoria', etiqueta: 'Inspectoría', rol: 'Visualizador_Colegio', exigeCursos: false, aceptaCursos: false,
    ayuda: 'Perfil de solo lectura. Si debe tomar asistencia, pida Matriculador y explíquelo en la observación.',
  },
  {
    clave: 'solo_consulta', etiqueta: 'Solo consulta', rol: 'Visualizador_Colegio', exigeCursos: false, aceptaCursos: false,
    ayuda: 'Perfil de solo lectura de todo el colegio.',
  },
  {
    clave: 'otra', etiqueta: 'Otra función', rol: 'Visualizador_Colegio', exigeCursos: false, aceptaCursos: false,
    ayuda: 'Perfil de solo lectura. Indique la función en la observación.',
  },
];

export const funcionPorClave = (clave: string): FuncionEquipo | undefined => FUNCIONES.find(f => f.clave === clave);

export const aceptaCursosRol = (rol: string): boolean => rol === 'Matriculador' || rol === 'Docente_Jefe';

export const ETIQUETA_ESTADO: Record<string, string> = {
  pendiente: 'Pendiente', aprobada: 'Aprobada', rechazada: 'Rechazada', cancelada: 'Cancelada',
};
