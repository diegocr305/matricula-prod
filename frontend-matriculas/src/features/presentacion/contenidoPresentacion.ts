/**
 * Contenido de la página «Presentación del sistema».
 * TODO el texto se edita aquí; Presentacion.tsx solo lo muestra.
 */

export interface PerfilPresentacion {
  /** Nombre canónico del rol (config/roles.ts); sirve para resaltar el perfil de quien lee. */
  rol: string;
  titulo: string;
  descripcion: string;
}

export interface PasoPresentacion {
  titulo: string;
  descripcion: string;
}

export interface ContactoPresentacion {
  etiqueta: string;
  correo: string;
}

export const CONTENIDO_PRESENTACION = {
  titulo: 'Presentación del sistema',
  bienvenida: {
    titulo: 'Registro General de Matrículas (RGM) 2027',
    parrafos: [
      'El RGM es la plataforma del SLEP Valparaíso para registrar y mantener al día la matrícula de todos los establecimientos, tal como exige la normativa vigente (Resolución Exenta 0030/2021 de la Superintendencia de Educación).',
      'Cada establecimiento registra la matrícula con el apoderado presente, el apoderado firma de forma digital con su Clave Única y el SLEP puede hacer seguimiento del proceso en tiempo real.',
    ],
  },
  perfilesTitulo: 'Perfiles y qué puede hacer cada uno',
  perfilActual: 'Su perfil',
  perfiles: [
    { rol: 'admin_slep', titulo: 'Administrador SLEP (Tecnología e Informática)', descripcion: 'Acceso completo. Administra usuarios de nivel central y de colegios, y da soporte a toda la plataforma.' },
    { rol: 'UATP', titulo: 'UATP', descripcion: 'Ve los datos de todos los establecimientos en modo lectura. Asigna y quita accesos a los funcionarios de cada colegio, y define qué cursos puede ver o matricular cada persona.' },
    { rol: 'Visualizador_SLEP', titulo: 'Visualizador SLEP', descripcion: 'Consulta la información de todos los establecimientos, sin posibilidad de modificarla.' },
    { rol: 'Colegio', titulo: 'Director o directivo de establecimiento', descripcion: 'Matricula, edita fichas y revisa los paneles de su establecimiento.' },
    { rol: 'Matriculador', titulo: 'Encargado de matrícula', descripcion: 'Registra matrículas y fichas de estudiantes de su establecimiento o de los cursos que se le asignen.' },
    { rol: 'Docente_Jefe', titulo: 'Profesor jefe', descripcion: 'Apoya el proceso de renovación y matrícula únicamente de los cursos que se le asignen.' },
    { rol: 'Visualizador_Colegio', titulo: 'Visualizador de establecimiento', descripcion: 'Consulta la información de su establecimiento, sin posibilidad de modificarla.' },
  ] as PerfilPresentacion[],
  pasosTitulo: 'Cómo es el proceso 2027',
  pasos: [
    { titulo: 'Pre-matrícula', descripcion: 'El sistema deja preparada la renovación de cada estudiante activo con el curso que le corresponde el próximo año.' },
    { titulo: 'Confirmar renovación', descripcion: 'El funcionario revisa con el apoderado los datos del estudiante, el domicilio y los datos de contacto, y los actualiza si es necesario.' },
    { titulo: 'Firma en SIMPLE con Clave Única', descripcion: 'El apoderado firma las autorizaciones desde su celular, en SIMPLE, con su Clave Única. Si no la tiene, se puede firmar en papel y adjuntar el documento.' },
    { titulo: 'Seguimiento', descripcion: 'La matrícula queda como Firmada y es posible revisar el avance por establecimiento y por curso, además de la trazabilidad de cada cambio.' },
  ] as PasoPresentacion[],
  soporteTitulo: 'Soporte y contacto',
  soporteTexto: 'Si tiene dudas o necesita ayuda con el sistema, escriba al Área de Tecnología e Informática.',
  contactos: [
    { etiqueta: 'Soporte del sistema', correo: 'tecnologia@slepvalparaiso.cl' },
    { etiqueta: 'Coordinación del proyecto', correo: 'diego.cabrera@slepvalparaiso.cl' },
  ] as ContactoPresentacion[],
};
