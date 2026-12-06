import type { ClaveGlosario } from './glosario';

const POR_ESTADO: Record<string, ClaveGlosario> = {
  'Por renovar': 'por_renovar',
  'Pendiente firma': 'pendiente_firma',
  'Firmada': 'firmada',
  'No renueva': 'no_renueva',
  'Egresado': 'egresado',
};

/** Clave del glosario para el texto del badge de estado de renovación (undefined si no hay ayuda). */
export function claveGlosarioRenovacion(texto: string): ClaveGlosario | undefined {
  return POR_ESTADO[texto];
}
