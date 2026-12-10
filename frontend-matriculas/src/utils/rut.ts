// utils/rut.ts
// Validación y formato de RUN / IPE. Espejo de backend/services/utils.py::validar_rut (y etl/rut.py).
// - IPE: solo dígitos, sin guion, 9 o más dígitos y parte con 100 (se acepta sin dígito verificador).
// - RUN: cuerpo de 1.000.000 a 99.999.999 más dígito verificador (módulo 11). Un valor con guion se valida siempre como RUN.

const RUN_MIN = 1_000_000;
const RUN_MAX = 99_999_999;

/** Dígito verificador (módulo 11) de un cuerpo numérico. Devuelve '' si el cuerpo no es numérico. */
export function calcularDV(cuerpo: string): string {
  const c = String(cuerpo || '').trim();
  if (!/^\d+$/.test(c)) return '';
  let suma = 0;
  let mult = 2;
  for (let i = c.length - 1; i >= 0; i--) {
    suma += Number(c[i]) * mult;
    mult = mult === 7 ? 2 : mult + 1;
  }
  const resto = 11 - (suma % 11);
  return resto === 11 ? '0' : resto === 10 ? 'K' : String(resto);
}

const limpiar = (valor: string) => String(valor || '').replace(/[.\s]/g, '').toUpperCase();

/** IPE: solo dígitos (sin guion), 9 o más, y empieza con 100. */
export function esIpe(valor: string): boolean {
  const s = limpiar(valor);
  return /^\d{9,}$/.test(s) && s.startsWith('100');
}

/** True si el valor es un RUN con DV correcto o un IPE. */
export function validarRun(valor: string): boolean {
  const s = limpiar(valor);
  if (!s) return false;
  let cuerpo: string;
  let dv: string;
  if (s.includes('-')) {
    const i = s.lastIndexOf('-');
    cuerpo = s.slice(0, i);
    dv = s.slice(i + 1);
    // IPE con guion: cuerpo de 9 o mÃ¡s dÃ­gitos (fuera del rango de un RUN); el dÃ­gito final no se valida.
    if (/^\d{9,}$/.test(cuerpo) && Number(cuerpo) > RUN_MAX && /^[0-9K]$/.test(dv)) return true;
  } else {
    if (esIpe(s) || /^\d{10,}$/.test(s)) return true;
    cuerpo = s.slice(0, -1);
    dv = s.slice(-1);
  }
  if (!/^\d+$/.test(cuerpo) || dv.length !== 1) return false;
  const n = Number(cuerpo);
  if (n < RUN_MIN || n > RUN_MAX) return false;
  return dv === calcularDV(cuerpo);
}
/**
 * Formatea mientras se escribe: '12345678K' -> '12345678-K'.
 * Un IPE (9 o más dígitos que empiezan con 100 y que no forman un RUN válido) se deja sin guion,
 * porque el backend valida con guion siempre como RUN.
 */
export function formatearRun(valor: string): string {
  const actual = String(valor || '').replace(/^0+/, '').replace(/[^0-9kK]/g, '').toUpperCase();
  if (actual.length <= 1) return actual;
  const conGuion = `${actual.slice(0, -1)}-${actual.slice(-1)}`;
  if (/^\d{9,}$/.test(actual) && actual.startsWith('100') && !validarRun(conGuion)) return actual;
  return conGuion;
}

/** Mensaje de error para mostrar al usuario ('' si el valor es válido o está vacío). */
export function mensajeRun(valor: string, etiqueta = 'RUN'): string {
  if (!String(valor || '').trim()) return '';
  if (validarRun(valor)) return '';
  return `El ${etiqueta} no es válido. Revise el dígito verificador (ej. 12.345.678-5) o ingrese un IPE (9 dígitos que comienzan con 100).`;
}
