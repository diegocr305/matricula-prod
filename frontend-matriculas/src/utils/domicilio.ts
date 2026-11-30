// utils/domicilio.ts
// Domicilio estructurado (calle, número, sector, comuna). Espejo de componer_domicilio del backend.

export interface Domicilio {
  calle: string;
  numero: string;
  sector: string;
  comuna: string;
}

export const DOMICILIO_VACIO: Domicilio = { calle: '', numero: '', sector: '', comuna: '' };

/** Compone el texto del domicilio: 'Av. Argentina 123, Cerro Alegre, Valparaíso'. */
export function componerDomicilio(d: Partial<Domicilio>): string {
  const calle = (d.calle || '').trim();
  const numero = (d.numero || '').trim();
  const sector = (d.sector || '').trim();
  const comuna = (d.comuna || '').trim();
  const partes: string[] = [];
  if (calle) partes.push(numero ? `${calle} ${numero}` : calle);
  if (sector) partes.push(sector);
  if (comuna) partes.push(comuna);
  return partes.join(', ');
}

/** Calle, número y comuna son obligatorios. */
export const domicilioValido = (d: Partial<Domicilio>): boolean =>
  !!((d.calle || '').trim() && (d.numero || '').trim() && (d.comuna || '').trim());
