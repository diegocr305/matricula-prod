// utils/telefono.ts
// Teléfonos chilenos. Espejo de backend/telefonos.py. Se guardan 9 dígitos nacionales sin prefijo
// (912345678 celular, 322345678 fijo); la interfaz muestra "+56" solo visualmente.

/** 'cualquiera' acepta celular (9…) o fijo con código de área válido. */
export type TipoTelefono = 'movil' | 'fijo' | 'cualquiera';

// Códigos de área de telefonía fija (2 = Región Metropolitana, el resto de 2 dígitos).
const CODIGOS_AREA = new Set([
  '2', '32', '33', '34', '35', '41', '42', '43', '44', '45', '51', '52', '53', '55', '57', '58',
  '61', '63', '64', '65', '67', '71', '72', '73', '75',
]);
const RELLENO = new Set(['11111111', '00000000', '12345678']);

export const MENSAJE_INICIO_TELEFONO = 'Los teléfonos en Chile comienzan con 9 (celular) o código de área, ej. 2, 32, 41.';
export const AYUDA_TELEFONO = 'Ingrese 9 dígitos. Ej: 9 8765 4321 (celular) o 32 234 5678 (fijo)';

/** Deja solo dígitos y quita el prefijo país (+56 / 56) o el 0 de marcación nacional. Sin tope de largo. */
function digitosNacionales(valor: string): string {
  const d = String(valor || '').replace(/\D/g, '');
  if (d.length === 11 && d.startsWith('56')) return d.slice(2);
  if (d.length === 10 && d.startsWith('0')) return d.slice(1);
  return d;
}

/** Normaliza lo escrito o pegado ('+56 9 8765 4321' -> '987654321'). Máximo 9 dígitos. */
export function normalizarTelefono(valor: string): string {
  const d = String(valor || '').replace(/\D/g, '');
  // Pegado con prefijo país (11 dígitos con 56) o con 0 inicial (10 dígitos).
  if (d.length >= 11 && d.startsWith('56')) return d.slice(2, 11);
  if (d.length >= 10 && d.startsWith('0')) return d.slice(1, 10);
  return d.slice(0, 9);
}

/** Máscara visual: 'X XXXX XXXX' si empieza con 9 o 2; 'XX XXX XXXX' en el resto. */
export function formatearTelefono(digitos: string): string {
  const d = String(digitos || '').replace(/\D/g, '').slice(0, 9);
  const corte = d.startsWith('9') || d.startsWith('2') ? [1, 5] : [2, 5];
  const partes = [d.slice(0, corte[0]), d.slice(corte[0], corte[1]), d.slice(corte[1])].filter(Boolean);
  return partes.join(' ');
}

const esRelleno = (d: string) => {
  const abonado = d.slice(-8);
  return RELLENO.has(abonado) || new Set(abonado).size === 1;
};
const codigoAreaValido = (d: string) => d.startsWith('2') || CODIGOS_AREA.has(d.slice(0, 2));

/** Devuelve el mensaje de error ('' si el teléfono es válido). Mismas reglas que el backend. */
export function validarTelefono(valor: string, tipo: TipoTelefono = 'movil'): string {
  const d = digitosNacionales(valor);
  if (!d) return 'Ingrese el teléfono.';
  if (d[0] === '0' || d[0] === '1') return MENSAJE_INICIO_TELEFONO;
  if (d.length !== 9) return 'El teléfono debe tener 9 dígitos.';
  const comoFijo = tipo === 'fijo' || (tipo === 'cualquiera' && d[0] !== '9');
  if (comoFijo) {
    if (!codigoAreaValido(d)) return 'El teléfono fijo no tiene un código de área válido.';
  } else if (d[0] !== '9') {
    return 'El teléfono debe ser un celular: los celulares chilenos comienzan con 9.';
  }
  if (esRelleno(d)) return 'El teléfono no parece un número real.';
  return '';
}

/** Aviso suave (no bloquea) para celulares que comienzan con 99. */
export function advertenciaTelefono(valor: string): string {
  const d = digitosNacionales(valor);
  return d.length === 9 && d.startsWith('99') ? 'Revise el número: es poco común que un celular comience con 99.' : '';
}
