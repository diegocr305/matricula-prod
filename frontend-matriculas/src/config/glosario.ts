/**
 * Catálogo central de términos del sistema (ayuda contextual y página Glosario).
 * Las definiciones describen lo que hace el sistema hoy. Si cambia una regla,
 * actualizar aquí: es la única fuente que usan los tooltips y /ayuda/glosario.
 */
export type CategoriaGlosario = 'Estados' | 'Admisión y SAE' | 'Oferta y cupos' | 'Libro de clases' | 'Firma y documentos' | 'Proceso anual' | 'General';

export interface TerminoGlosario {
  /** Nombre que se muestra. */
  termino: string;
  /** Definición breve, en lenguaje simple. */
  definicion: string;
  categoria: CategoriaGlosario;
  /** Otras palabras con las que alguien podría buscarlo. */
  sinonimos?: string[];
}

export const GLOSARIO = {
  por_renovar: {
    termino: 'Por renovar',
    categoria: 'Estados',
    definicion: 'Pre-matrícula del año siguiente creada por el sistema para un alumno que continúa. Falta que el colegio confirme la renovación con el apoderado.',
    sinonimos: ['renovación', 'prematrícula'],
  },
  pendiente_firma: {
    termino: 'Pendiente firma',
    categoria: 'Estados',
    definicion: 'La renovación ya fue confirmada por el colegio y espera que el apoderado firme en SIMPLE con Clave Única.',
    sinonimos: ['pendiente de firma'],
  },
  firmada: {
    termino: 'Firmada',
    categoria: 'Estados',
    definicion: 'El apoderado firmó en SIMPLE y el sistema recibió el resultado. Desde aquí se puede emitir el certificado de matrícula.',
  },
  no_renueva: {
    termino: 'No renueva',
    categoria: 'Estados',
    definicion: 'La familia no continuará en el colegio el próximo año. La pre-matrícula queda marcada y no se borra nada.',
  },
  no_renueva_sae: {
    termino: 'No renueva (SAE)',
    categoria: 'Estados',
    definicion: 'Marca que el Director/a pone a una pre-matrícula "Por renovar" o "Pendiente firma" de un alumno que figura "se va" en la lista SAE. No cambia el estado de la matrícula ni borra datos.',
  },
  egresado: {
    termino: 'Egresado',
    categoria: 'Estados',
    definicion: 'El alumno terminó el último nivel que imparte el colegio (por ejemplo 4° medio), así que no tiene pre-matrícula en el mismo colegio el año siguiente.',
  },
  anulada: {
    termino: 'Anulada',
    categoria: 'Estados',
    definicion: 'Matrícula dejada sin efecto por un error de registro. No se borra: queda con su motivo, libera el cupo y sus certificados pasan a "anulado" en el verificador.',
    sinonimos: ['anular'],
  },
  pre_matricula: {
    termino: 'Pre-matrícula',
    categoria: 'Estados',
    definicion: 'Matrícula del año siguiente que aún no está cerrada ("Por renovar" o "Pendiente firma"). No descuenta vacantes: se cuenta como "en proceso".',
    sinonimos: ['prematrícula', 'pre matricula'],
  },
  confirmar_renovacion: {
    termino: 'Confirmar renovación',
    categoria: 'Estados',
    definicion: 'Pantalla donde el funcionario revisa con el apoderado presente los datos del alumno y de sus apoderados, y registra la renovación. Luego el apoderado firma en SIMPLE.',
  },
  lista_sae: {
    termino: 'Lista SAE',
    categoria: 'Admisión y SAE',
    definicion: 'Resultados del Sistema de Admisión Escolar que entrega cada colegio. Cada alumno figura como "continúa", "nuevo" o "se va". Con la lista cargada, el sistema no deja matricular a quien el SAE no asignó al colegio.',
    sinonimos: ['SAE', 'admisión escolar', 'continúa', 'nuevo', 'se va'],
  },
  sae_continua: {
    termino: 'SAE: continúa',
    categoria: 'Admisión y SAE',
    definicion: 'Alumno del colegio que sigue el próximo año. Si no tiene pre-matrícula, el sistema muestra un aviso pero no bloquea.',
  },
  sae_nuevo: {
    termino: 'SAE: nuevo',
    categoria: 'Admisión y SAE',
    definicion: 'Alumno que el SAE asignó al colegio y que aún no estudia en él. Se puede matricular; el sistema precarga los datos del apoderado de la lista.',
  },
  sae_se_va: {
    termino: 'SAE: se va',
    categoria: 'Admisión y SAE',
    definicion: 'Alumno del colegio que el SAE asignó a otro establecimiento. El sistema bloquea matricularlo, salvo con una excepción.',
  },
  excepcion_sae: {
    termino: 'Excepción SAE',
    categoria: 'Admisión y SAE',
    definicion: 'Permiso de un solo uso, con motivo, para matricular a alguien que la lista SAE bloquea. La autoriza el Director/a; Matriculador y Profesor jefe la solicitan.',
  },
  capacidad_autorizada: {
    termino: 'Capacidad autorizada',
    categoria: 'Oferta y cupos',
    definicion: 'Es lo único que ingresa el Director/a: el máximo de estudiantes que cabe en la sala del curso. Es el límite de bloqueo de la matrícula (sobrecupo). El sistema descuenta solo a los alumnos que continúan y a los nuevos del SAE para calcular las vacantes; no los reste usted.',
    sinonimos: ['capacidad'],
  },
  cupos_ofrecidos: {
    termino: 'Cupos ofrecidos',
    categoria: 'Oferta y cupos',
    definicion: 'Ya no se ingresa. Los cupos los calcula el sistema y el total del curso es la capacidad autorizada (internamente se guarda igual). Lo que queda disponible son las vacantes.',
    sinonimos: ['cupos'],
  },
  vacantes: {
    termino: 'Vacantes',
    categoria: 'Oferta y cupos',
    definicion: 'Lugares que quedan en el curso, calculados por el sistema: capacidad autorizada menos matriculados, menos alumnos que continúan por confirmar, menos nuevos SAE pendientes. Puede ser negativa si el curso está sobre su capacidad.',
  },
  continuan_por_confirmar: {
    termino: 'Continúan (por confirmar)',
    categoria: 'Oferta y cupos',
    definicion: 'Alumnos del curso con pre-matrícula (Por renovar o Pendiente firma) que aún no confirman. Se descuentan de las vacantes porque se cuenta con que continuarán; si no se matriculan, el cupo se libera.',
  },
  nuevos_sae: {
    termino: 'Nuevos SAE',
    categoria: 'Oferta y cupos',
    definicion: 'Estudiantes que el SAE asignó al grado y que aún no tienen matrícula del año. El SAE asigna por grado (sin letra), por eso con varios cursos en el grado se descuentan del grado completo.',
  },
  vacantes_hoy: {
    termino: 'Vacantes hoy',
    categoria: 'Oferta y cupos',
    definicion: 'Capacidad autorizada menos los alumnos ya matriculados. No descuenta a los que continúan por confirmar ni a los nuevos SAE.',
  },
  en_proceso: {
    termino: 'En proceso',
    categoria: 'Oferta y cupos',
    definicion: 'Pre-matrículas del curso que aún no se cierran. No descuentan vacantes, pero el aviso del wizard las suma a los matriculados para advertir si el curso se llena.',
  },
  matriculados: {
    termino: 'Matriculados',
    categoria: 'Oferta y cupos',
    definicion: 'Alumnos del curso y año con matrícula Activa o Pendiente Retiro, sin fecha de retiro y que no son pre-matrícula.',
  },
  reconocimiento_oficial: {
    termino: 'Reconocimiento oficial',
    categoria: 'Oferta y cupos',
    definicion: 'Autorización del Mineduc para que el curso entregue enseñanza reconocida por el Estado. Si se marca "Sí", se debe indicar el número de resolución.',
  },
  sobrecupo: {
    termino: 'Sobrecupo / excedente',
    categoria: 'Oferta y cupos',
    definicion: 'Matrícula sobre la capacidad del curso. Exige subir la resolución que lo autoriza; sin el archivo el envío se bloquea y la grilla muestra "Resolución pendiente".',
    sinonimos: ['excedente', 'resolución'],
  },
  rbd: {
    termino: 'RBD',
    categoria: 'General',
    definicion: 'Rol Base de Datos: número que identifica a cada establecimiento educacional en el Mineduc (por ejemplo 1520).',
  },
  correlativo_folio: {
    termino: 'Correlativo / folio',
    categoria: 'General',
    definicion: 'El correlativo es el número de orden de la matrícula en el registro y no se reutiliza al anular. El folio es el número de un acta o memorándum, con formato como ACT-ENT-1520-2027-0001.',
    sinonimos: ['correlativo', 'folio', 'número de orden'],
  },
  tipo_ensenanza: {
    termino: 'Tipo de enseñanza',
    categoria: 'General',
    definicion: 'Código del Mineduc para el nivel y modalidad del curso. Por ejemplo: 110 básica, 310 media humanístico-científica, 410 a 810 media técnico-profesional. Los códigos de parvularia aún no están confirmados.',
    sinonimos: ['110', '310', '410', 'plan de estudio', 'enseñanza'],
  },
  regimen: {
    termino: 'Régimen',
    categoria: 'Libro de clases',
    definicion: 'Forma en que el colegio divide el año escolar: semestral o trimestral. También se registra si tiene JEC y si es EPJA. Define qué fechas del calendario regional le corresponden.',
    sinonimos: ['semestral', 'trimestral', 'calendario'],
  },
  jec: {
    termino: 'JEC',
    categoria: 'Libro de clases',
    definicion: 'Jornada Escolar Completa. Se registra en el régimen del colegio.',
  },
  dia_no_lectivo: {
    termino: 'Día no lectivo',
    categoria: 'Libro de clases',
    definicion: 'Día sin clases (feriado, vacaciones, receso, suspensión). No se toma asistencia ni se envía a SIGE, y en la grilla aparece como NL.',
    sinonimos: ['NL', 'feriado'],
  },
  suspension_tramite: {
    termino: 'Suspensión en trámite',
    categoria: 'Libro de clases',
    definicion: 'Suspensión de clases por emergencia registrada con el oficio, mientras se espera la resolución (REX). Desde que se registra, el día cuenta como no lectivo. Si se rechaza, vuelve a ser lectivo.',
    sinonimos: ['suspensión', 'REX', 'oficio'],
  },
  asistencia_estados: {
    termino: 'Celdas de asistencia (P, A, NL, NM, SA)',
    categoria: 'Libro de clases',
    definicion: 'P presente, A ausente, NL día no lectivo, NM no matriculado ese día (antes del ingreso o después del retiro, no cuenta en el %), SA sin asistencia tomada.',
    sinonimos: ['P', 'A', 'NM', 'SA'],
  },
  firma_simple: {
    termino: 'Firma electrónica simple',
    categoria: 'Firma y documentos',
    definicion: 'Firma electrónica de la Ley 19.799 que identifica a quien firma sin certificado avanzado. Los documentos del sistema llevan este sello, un código y un QR para verificarlos.',
    sinonimos: ['sello', 'firma electrónica'],
  },
  otp_mineduc: {
    termino: 'OTP Mineduc',
    categoria: 'Firma y documentos',
    definicion: 'Código de 6 dígitos del verificador del Mineduc, asociado a su RUN, que se pide para firmar asistencia y documentos. Si el Mineduc no responde, el respaldo propio solo sirve para asistencia.',
    sinonimos: ['código de firma', 'OTP', 'TOTP'],
  },
  codigo_verificacion: {
    termino: 'Código de verificación',
    categoria: 'Firma y documentos',
    definicion: 'Código RGM-XXXX-XXXX-XXXX impreso en certificados y documentos. Cualquier persona puede comprobar su autenticidad en la página pública /verificar, sin iniciar sesión.',
    sinonimos: ['RGM', 'QR', 'verificar'],
  },
  documento_sensible: {
    termino: 'Documento sensible',
    categoria: 'Firma y documentos',
    definicion: 'Casilla que restringe quién ve el documento: solo el redactor, los firmantes, los destinatarios internos, quienes reciban acceso explícito y el Director/a. Un memorándum sensible no se envía adjunto por correo.',
    sinonimos: ['confidencial'],
  },
  proceso_anual: {
    termino: 'Proceso anual / activación',
    categoria: 'Proceso anual',
    definicion: 'Pasos que el Director/a completa para abrir la matrícula del año siguiente: confirmar cursos y cupos, cargar la lista SAE (o declarar que no aplica) y registrar el calendario. Al activarlo se puede matricular.',
    sinonimos: ['activación', 'estructura', 'checklist'],
  },
  proyeccion: {
    termino: 'Proyección (continuidad + SAE)',
    categoria: 'Proceso anual',
    definicion: 'Estimación de alumnos por grado del próximo año: los que continúan más los "nuevos" de la lista SAE que aún no tienen matrícula, comparada con los cupos del colegio.',
    sinonimos: ['demanda', 'continuidad'],
  },
} satisfies Record<string, TerminoGlosario>;

export type ClaveGlosario = keyof typeof GLOSARIO;

/** Lista ordenada alfabéticamente para la página Glosario. */
export function listarGlosario(): Array<TerminoGlosario & { clave: ClaveGlosario }> {
  const entradas = (Object.keys(GLOSARIO) as ClaveGlosario[]).map(clave => ({ clave, ...(GLOSARIO[clave] as TerminoGlosario) }));
  return entradas.sort((a, b) => a.termino.localeCompare(b.termino, 'es'));
}

const normalizar = (t: string): string => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

/** Búsqueda sin tildes ni mayúsculas en término, definición y sinónimos. */
export function buscarGlosario(consulta: string): Array<TerminoGlosario & { clave: ClaveGlosario }> {
  const q = normalizar(consulta.trim());
  const todos = listarGlosario();
  if (!q) return todos;
  return todos.filter(e => normalizar([e.termino, e.definicion, ...(e.sinonimos ?? [])].join(' ')).includes(q));
}
