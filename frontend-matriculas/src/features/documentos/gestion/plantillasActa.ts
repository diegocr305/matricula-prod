/** Plantillas iniciales por tipo de acta: temas con su estructura ya armada (el redactor completa el desarrollo). */
export interface PlantillaTema { titulo: string; desarrollo: string; ayuda?: string }

export const PLANTILLAS_ACTA: Record<string, PlantillaTema[]> = {
  acta_entrevista_apoderado: [
    { titulo: 'Motivo de la entrevista', desarrollo: '', ayuda: 'Describa el motivo y quién la solicitó.' },
    { titulo: 'Antecedentes del estudiante', desarrollo: '', ayuda: 'Situación académica, de asistencia y de convivencia relevante.' },
    { titulo: 'Planteamientos del apoderado', desarrollo: '' },
    { titulo: 'Compromisos y medidas de apoyo', desarrollo: '<ul><li><p></p></li></ul>' },
  ],
  acta_consejo_profesores: [
    { titulo: 'Tabla y objetivos del consejo', desarrollo: '<ol><li><p></p></li></ol>' },
    { titulo: 'Análisis de resultados', desarrollo: '<table><tbody><tr><th><p>Curso</p></th><th><p>Indicador</p></th><th><p>Observación</p></th></tr><tr><td><p></p></td><td><p></p></td><td><p></p></td></tr></tbody></table>' },
    { titulo: 'Situaciones de estudiantes', desarrollo: '' },
    { titulo: 'Varios', desarrollo: '' },
  ],
  acta_reunion_apoderados: [
    { titulo: 'Bienvenida y objetivos de la reunión', desarrollo: '' },
    { titulo: 'Información entregada', desarrollo: '<ul><li><p></p></li></ul>' },
    { titulo: 'Consultas y planteamientos de los apoderados', desarrollo: '' },
    { titulo: 'Acuerdos con el curso', desarrollo: '' },
  ],
  acta_consejo_escolar: [
    { titulo: 'Cuenta pública y estado de avance', desarrollo: '' },
    { titulo: 'Temas de consulta del Consejo', desarrollo: '<ol><li><p></p></li></ol>' },
    { titulo: 'Opiniones y propuestas de los estamentos', desarrollo: '' },
  ],
  acta_compromiso: [
    { titulo: 'Antecedentes que originan el compromiso', desarrollo: '' },
    { titulo: 'Compromisos de la familia', desarrollo: '<ul><li><p></p></li></ul>' },
    { titulo: 'Compromisos del establecimiento', desarrollo: '<ul><li><p></p></li></ul>' },
    { titulo: 'Seguimiento y plazos', desarrollo: '' },
  ],
};

export const TEMAS_VACIOS: PlantillaTema[] = [{ titulo: '', desarrollo: '' }];
export const plantillaDe = (tipo: string): PlantillaTema[] => PLANTILLAS_ACTA[tipo] ?? TEMAS_VACIOS;

export const PLANTILLA_MEMORANDUM = '<p>Junto con saludar, informo a ustedes lo siguiente:</p><p></p><p>Sin otro particular, saluda atentamente.</p>';