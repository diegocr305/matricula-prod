/**
 * Grado y letra de un curso a partir de su texto y su tipo de enseñanza (espejo de backend/reglas_promocion.py).
 * El texto libre del curso no sirve para sacar el grado con "el primer número": «Nivel de Transición 1 A» (especial 214)
 * es el grado 24 y «1er nivel de Transición (Pre-kinder) A» (parvularia) es el 4, no el 1.
 */
export const ETIQUETA_PARVULARIA: Record<number, string> = {
  3: 'Nivel Medio Mayor', 4: '1er nivel de Transición (Pre-kinder)', 5: '2° nivel de Transición (Kinder)',
  6: 'Sala Cuna Menor', 7: 'Sala Cuna Heterogéneo', 8: 'Nivel Medio Heterogéneo', 10: 'Heterogéneo',
};
export const ETIQUETA_ESPECIAL: Record<number, string> = {
  22: 'Nivel Medio Menor', 23: 'Nivel Medio Mayor', 24: 'Nivel de Transición 1', 25: 'Nivel de Transición 2',
  1: '1° Básico', 2: '2° Básico', 3: '3° Básico', 4: '4° Básico', 5: '5° Básico', 6: '6° Básico', 7: '7° Básico', 8: '8° Básico',
  31: 'Laboral 1', 32: 'Laboral 2',
};
export const esEspecial = (tipo: number): boolean => tipo >= 212 && tipo <= 218;

/** Texto del grado sin la letra: «Nivel Medio Mayor», «8° Básico». null si el tipo/grado no tiene etiqueta. */
export function etiquetaGrado(tipo: number, grado: number): string | null {
  if (tipo === 10) return ETIQUETA_PARVULARIA[grado] ?? null;
  if (tipo === 110) return `${grado}° Básico`;
  if (esEspecial(tipo)) return ETIQUETA_ESPECIAL[grado] ?? null;
  if (tipo >= 310 && tipo <= 810) return `${grado}° Medio`;
  return null;
}

const clave = (t: string): string =>
  t.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[°º]/g, '').replace(/\s+/g, ' ').trim();

/** Nombre del curso para la estructura: etiqueta del grado + letra. */
export const nombreCurso = (tipo: number, grado: number, letra: string): string =>
  `${etiquetaGrado(tipo, grado) ?? `Grado ${grado}`} ${letra}`.trim();

/** Separa la letra final (1 a 2 letras) del texto del curso. Sin letra, 'A' como siempre. */
function separarLetra(curso: string): { base: string; letra: string } {
  const partes = curso.trim().split(/\s+/);
  const ultima = partes[partes.length - 1] ?? '';
  if (partes.length > 1 && /^[A-Za-zÑñ]{1,2}$/.test(ultima)) {
    return { base: partes.slice(0, -1).join(' '), letra: ultima.toUpperCase() };
  }
  return { base: curso.trim(), letra: 'A' };
}

/**
 * Grado y letra del curso. Primero se busca el texto exacto en las etiquetas reales del tipo (parvularia y especial);
 * en básica y media se lee «N° Básico/Medio»; solo si nada calza se usa el primer número del texto (comportamiento anterior).
 */
export function resolverGradoLetra(curso: string, tipo: number): { cod_grado: number; letra: string } {
  const { base, letra } = separarLetra(curso);
  const k = clave(base);
  const tabla = tipo === 10 ? ETIQUETA_PARVULARIA : esEspecial(tipo) ? ETIQUETA_ESPECIAL : null;
  if (tabla) {
    const hit = Object.entries(tabla).find(([, et]) => clave(et) === k);
    if (hit) return { cod_grado: Number(hit[0]), letra };
  }
  if (tipo === 10) {
    // Nombres cortos que dejaron la pre-matrícula automática y los textos antiguos: «Kínder A», «Pre-kínder A».
    if (/^(pre ?-? ?kinder|prekinder)$/.test(k)) return { cod_grado: 4, letra };
    if (k === 'kinder') return { cod_grado: 5, letra };
  }
  const m = k.match(/^(\d+)\s*(basico|medio)\b/);
  if (m) return { cod_grado: parseInt(m[1], 10), letra };
  const n = curso.match(/\d+/);
  return { cod_grado: n ? parseInt(n[0], 10) : 1, letra };
}