// Términos de uso, política de privacidad y marco normativo del RGM.
// La versión DEBE ser igual a AVISO_VERSION en backend/services/seguridad_service.py
// (lo comprueba backend/tests/test_aviso_version.py).
// Si se cambia el texto, subir la versión: todos los usuarios deberán aceptarlo de nuevo.
// BORRADOR: este texto debe ser revisado por el área jurídica del SLEP antes de darse por definitivo.
// Las citas normativas fueron contrastadas con los documentos de referencia del proyecto
// (csv pruebas/libro-digital/referencias) y con bcn.cl. No afirma certificaciones: solo
// declara las normas por las que se rige el sistema. Ver steering 26 y 25.

export const AVISO_VERSION = '2026-12-v2';
export const AVISO_FECHA = 'Diciembre de 2026';
export const AVISO_TITULO = 'Términos de uso y política de privacidad';
export const AVISO_CONTACTO = 'tecnologia@slepvalparaiso.cl';

export interface AvisoSeccion {
  id: string;
  titulo: string;
  parrafos: string[];
  /** Normas citadas como lista (se muestran con viñetas). */
  lista?: string[];
  abierta?: boolean;
}

export const AVISO_SECCIONES: AvisoSeccion[] = [
  {
    id: 'responsabilidad',
    titulo: '1. Responsabilidad y condiciones de uso',
    abierta: true,
    parrafos: [
      'El Registro General de Matrícula (RGM) del Servicio Local de Educación Pública de Valparaíso es una herramienta de uso exclusivo para las funciones propias de su cargo y del proceso educativo. Su acceso es personal e intransferible.',
      'Usted debe mantener la confidencialidad de la información a la que accede, no compartir sus credenciales con otra persona y cerrar su sesión al terminar. Está prohibido copiar, descargar, fotografiar, compartir o divulgar datos fuera de los casos autorizados.',
      'Todas las acciones realizadas en la plataforma quedan registradas con su usuario, fecha, hora y dirección IP, y pueden ser revisadas por el SLEP y por los organismos fiscalizadores competentes.',
      'El uso indebido de la información puede dar lugar a sanciones administrativas y a otras responsabilidades legales que correspondan.',
    ],
  },
  {
    id: 'privacidad',
    titulo: '2. Política de privacidad',
    parrafos: [
      'Responsable del tratamiento: Servicio Local de Educación Pública de Valparaíso (SLEP Valparaíso).',
      'Finalidad: mantener el registro general de matrícula de los establecimientos y apoyar la gestión educativa (matrícula, continuidad de estudios, asistencia, certificados y documentos institucionales).',
      'Datos tratados: datos de identificación y contacto de estudiantes, en su mayoría niños, niñas y adolescentes, y de sus apoderados y de funcionarios. Algunos datos son sensibles, como los de salud, la pertenencia a pueblos originarios y la situación migratoria.',
      'Fundamento: el cumplimiento de obligaciones legales y el ejercicio de las funciones propias de un órgano público en materia educacional. Cuando corresponda, se requerirá el consentimiento de la persona titular o de quien la represente.',
      'Conservación: los datos se conservan por los plazos que fije la normativa de registros y de archivo aplicable a los establecimientos educacionales y a los órganos públicos.',
      'Derechos de las personas titulares: acceso, rectificación, supresión, oposición y portabilidad, en los términos de la Ley N° 19.628 vigente y de la Ley N° 21.719, que entra en vigencia en los plazos que ella misma establece.',
      'Para ejercer estos derechos o informar un incidente de seguridad, escriba a tecnologia@slepvalparaiso.cl.',
    ],
  },
  {
    id: 'marco',
    titulo: '3. Marco normativo',
    parrafos: [
      'Este sistema se rige por y se ajusta a las siguientes normas, en lo que les resulta aplicable:',
    ],
    lista: [
      'Ley N° 19.628, sobre protección de la vida privada, y Ley N° 21.719, que regula la protección y el tratamiento de los datos personales y crea la Agencia de Protección de Datos Personales (publicada el 13 de diciembre de 2024).',
      'Ley N° 21.180, de Transformación Digital del Estado.',
      'Ley N° 19.799, sobre documentos electrónicos, firma electrónica y servicios de certificación de dicha firma.',
      'Ley N° 19.880, que establece las bases de los procedimientos administrativos que rigen los actos de los órganos de la Administración del Estado.',
      'Decreto N° 10, de 2023, del Ministerio Secretaría General de la Presidencia, que establece la norma técnica de documentos y expedientes electrónicos para la gestión de procedimientos administrativos.',
      'Ley N° 21.040, que crea el Sistema de Educación Pública, y Ley N° 20.370, General de Educación (texto refundido en el Decreto con Fuerza de Ley N° 2, de 2009, del Ministerio de Educación).',
      'Decreto Supremo N° 315, de 2010, del Ministerio de Educación, sobre requisitos de adquisición, mantención y pérdida del Reconocimiento Oficial del Estado.',
      'Resolución Exenta N° 0030, de 14 de enero de 2021, de la Superintendencia de Educación, que aprueba la circular sobre registros de información que deben mantener los establecimientos educacionales con reconocimiento oficial, modificada por la Resolución Exenta N° 0432, de 28 de septiembre de 2023.',
      'Ordinario N° 1355, de 5 de octubre de 2023, de la Superintendencia de Educación, sobre el contenido y las especificaciones de los registros formales de información en formato digital o electrónico.',
      'Resolución Exenta N° 0700, de 12 de noviembre de 2025, de la Superintendencia de Educación, sobre registros de información de los establecimientos que imparten educación parvularia.',
      'Resolución Exenta N° 3.335, de 2020, de la Subsecretaría de Educación, que establece el Estándar de Datos para la Educación, modificada por la Resolución Exenta N° 917, de 29 de enero de 2021.',
    ],
  },
  {
    id: 'firma',
    titulo: '4. Firma electrónica y documentos',
    parrafos: [
      'Los certificados y documentos emitidos por el sistema llevan firma electrónica simple, un código de verificación con formato RGM-XXXX-XXXX-XXXX y un código QR.',
      'Cualquier persona puede comprobar su autenticidad, sin iniciar sesión, en la página pública de verificación del sistema (/verificar). La verificación muestra solo datos mínimos.',
      'La firma de los documentos de matrícula por parte de los apoderados se realiza en la plataforma SIMPLE con Clave Única.',
    ],
  },
  {
    id: 'compromisos',
    titulo: '5. Compromisos de la persona usuaria',
    parrafos: [
      'Al ingresar usted se compromete a: (1) usar la información solo para las funciones de su cargo; (2) no divulgarla a terceros fuera de los casos autorizados; (3) no prestar su cuenta ni su PIN a otra persona; (4) cerrar su sesión y no dejar el equipo desatendido; y (5) informar a TI cualquier acceso indebido o incidente de seguridad.',
      'Al continuar declara haber leído y aceptado estos términos y la política de privacidad.',
    ],
  },
];
