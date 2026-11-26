// Apoderados cargados desde SIGE/planilla sin RUT quedan con el identificador provisorio PEND-<RUT alumno>-T|S
// hasta que el colegio lo confirme. Nunca se muestra ni se prellena en un formulario: se ve como "RUT pendiente".
export const esRutPendiente = (rut?: string | null): boolean => (rut || '').trim().toUpperCase().startsWith('PEND-');

/** Texto para mostrar en pantallas y documentos. */
export const mostrarRutApoderado = (rut?: string | null): string => (esRutPendiente(rut) ? 'RUT pendiente' : (rut || ''));

/** Valor para prellenar un campo de edición: vacío si es provisorio (el usuario debe ingresar el RUT real). */
export const rutParaEditar = (rut?: string | null): string => (esRutPendiente(rut) ? '' : (rut || ''));
