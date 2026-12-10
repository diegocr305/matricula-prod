import type { TonoBadge } from '../../../components/Badge';

export interface InfoBadge {
  tono: TonoBadge;
  texto: string;
  titulo?: string;
}

/** Badge del estado de la matrícula (mismo criterio y textos que la grilla original). */
export function badgeEstadoMatricula(mat: any): InfoBadge {
  const estado = (mat.estado || '').trim();
  const e = estado.toLowerCase();
  const motivoCambio = (mat.motivo_cambio_curso || '').trim();

  if (e === 'pendiente retiro') {
    return { tono: 'aviso', texto: 'Pendiente Retiro', titulo: 'En proceso de baja - esperando respuesta a encuesta del apoderado' };
  }
  if (motivoCambio.startsWith('PENDIENTE_TRASLADO')) {
    return { tono: 'morado', texto: 'Traslado Pendiente', titulo: 'Solicitud de traslado de sala en proceso' };
  }
  const esTraslado =
    (mat.motivo_retiro && mat.motivo_retiro.toLowerCase().includes('traslado')) ||
    (mat.observaciones && mat.observaciones.toLowerCase().includes('traslado'));
  if (esTraslado && ['retirado', 'retirada', 'inactiva', 'inactivo'].includes(e)) {
    return { tono: 'morado', texto: 'Trasladado', titulo: mat.observaciones || 'Retirado por traslado a otro establecimiento' };
  }
  if (e === 'promovido' || e === 'promovida') return { tono: 'info', texto: 'Promovido', titulo: 'Alumno promovido' };
  if (e === 'repitente') return { tono: 'aviso', texto: 'Repitente', titulo: 'Alumno repitente' };
  if (e === 'retirado' || e === 'retirada') return { tono: 'peligro', texto: 'Retirado', titulo: 'Matrícula finalizada / Alumno retirado' };
  if (e === 'inactiva' || e === 'inactivo') return { tono: 'aviso', texto: 'Inactiva', titulo: 'Matrícula inactiva (baja o retiro registrado en SIGE)' };
  if (e === 'pendiente firma') return { tono: 'info', texto: 'Pendiente Firma', titulo: 'Pendiente de firma del apoderado' };
  if (e === 'anulada' || e === 'anulado') return { tono: 'neutro', texto: 'Anulada', titulo: 'Matrícula anulada' };
  if (e === 'activa' || e === 'activo') return { tono: 'exito', texto: 'Activa', titulo: 'Matrícula regular activa' };
  return { tono: 'neutro', texto: estado || 'Sin Estado', titulo: `Estado: ${estado || 'Sin estado'}` };
}

/** Badge del estado de renovación (null si la matrícula no tiene). */
export function badgeRenovacion(mat: any): InfoBadge | null {
  const r = mat.estado_renovacion;
  if (!r) return null;
  const titulo = `Renovación: ${r}`;
  if (r === 'Firmada') return { tono: 'exito', texto: 'Firmada', titulo };
  if (r === 'Pendiente firma') return { tono: 'aviso', texto: 'Pendiente firma', titulo };
  if (r === 'Por renovar') return { tono: 'info', texto: 'Por renovar', titulo };
  if (r === 'No renueva') return { tono: 'neutro', texto: 'No renueva', titulo };
  if (r === 'Egresado') return { tono: 'neutro', texto: 'Egresado', titulo };
  return { tono: 'neutro', texto: r, titulo };
}

/** Matrícula con firma digital (Clave Única) aún sin firmar por el apoderado. */
export function firmaDigitalPendiente(mat: any): boolean {
  const estado = (mat?.estado || '').trim().toLowerCase();
  if (['anulada', 'anulado', 'retirado', 'retirada', 'inactiva', 'inactivo'].includes(estado)) return false;
  return (mat?.estado_firma || '').toLowerCase() === 'pendiente' && (mat?.metodo_firma || '').toLowerCase() === 'digital';
}
/** Badge "Firma pendiente" (null si no corresponde). */
export function badgeFirmaPendiente(mat: any): InfoBadge | null {
  if (!firmaDigitalPendiente(mat)) return null;
  return { tono: 'aviso', texto: 'Firma pendiente', titulo: 'El apoderado aún no firma con Clave Única' };
}
/** Badge para el estado que entrega el listado de estudiantes. */
export function badgeEstadoSimple(estado?: string | null): InfoBadge | null {
  if (!estado) return null;
  const e = estado.toLowerCase();
  if (e === 'activa') return { tono: 'exito', texto: estado };
  if (e === 'retirada' || e === 'retirado' || e === 'inactiva') return { tono: 'peligro', texto: estado };
  return { tono: 'neutro', texto: estado };
}

/** Matrícula marcada como repitente al confirmar la renovación (el estado sigue siendo Activa; la marca va en observaciones). */
export function esRepitenteRenovacion(mat: any): boolean {
  return (mat.estado || '').trim().toLowerCase() !== 'repitente' && String(mat.observaciones || '').includes('[Repitente]');
}
