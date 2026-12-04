/**
 * Catálogo de comunas del territorio (Región de Valparaíso) para el selector de domicilio.
 *
 * ESPEJO de backend/comunas.py: mismas comunas y mismo orden.
 * El servidor no rechaza ninguna comuna: «Otra comuna» y los valores históricos se aceptan tal cual.
 * Nunca se preselecciona ni se infiere una comuna.
 */
export const COMUNAS_PRIORITARIAS = [
  'Valparaíso',
  'Viña del Mar',
  'Concón',
  'Quilpué',
  'Villa Alemana',
  'Casablanca',
  'Juan Fernández',
  'Quintero',
] as const;

export const COMUNAS_REGION = [
  'Algarrobo', 'Cabildo', 'Calle Larga', 'Cartagena', 'Catemu', 'El Quisco', 'El Tabo',
  'Hijuelas', 'Isla de Pascua', 'La Calera', 'La Cruz', 'La Ligua', 'Limache', 'Llaillay',
  'Los Andes', 'Nogales', 'Olmué', 'Panquehue', 'Papudo', 'Petorca', 'Puchuncaví', 'Putaendo',
  'Quillota', 'Rinconada', 'San Antonio', 'San Esteban', 'San Felipe', 'Santa María',
  'Santo Domingo', 'Zapallar',
] as const;

export const COMUNAS = [...COMUNAS_PRIORITARIAS, ...COMUNAS_REGION] as const;

const clave = (v: string | null | undefined): string =>
  (v ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim().replace(/\s+/g, ' ');

/** Coincidencia sin distinguir tildes ni mayúsculas. */
export function esComunaDelCatalogo(valor: string | null | undefined): boolean {
  const c = clave(valor);
  return c !== '' && COMUNAS.some((x) => clave(x) === c);
}

/** Devuelve el nombre canónico del catálogo si el valor coincide; si no, null. */
export function comunaCanonica(valor: string | null | undefined): string | null {
  const c = clave(valor);
  return COMUNAS.find((x) => clave(x) === c) ?? null;
}
