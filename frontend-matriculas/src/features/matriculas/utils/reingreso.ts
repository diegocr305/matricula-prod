/**
 * Reingreso al SLEP tras años sin matrícula y salto de curso. Espejo de backend/reglas_reingreso.py (mismas reglas).
 *
 * Grado esperado = último grado registrado + (año destino − año de esa última matrícula).
 * - Destino menor al ya cursado: retroceso (bloquea, como antes).
 * - 1 año de diferencia: promoción / repitencia como siempre; adelantar más de un grado es salto.
 * - 2 o más años: destino ≤ esperado es reingreso (aviso amarillo); mayor es salto.
 * - Si el grado elegido es el que asigna la lista SAE, nunca es salto.
 * El salto NO bloquea: pide un motivo (10 a 500 caracteres) que se guarda como «[Salto de curso] <motivo>».
 */
export const MARCA_SALTO = '[Salto de curso]';
export const MOTIVO_SALTO_MIN = 10;
export const MOTIVO_SALTO_MAX = 500;
export const OFFSET_MEDIA = 8;

export type TipoTransicion = 'promocion' | 'repitencia' | 'retroceso' | 'reingreso' | 'salto' | 'sin_regla';

export interface ResultadoTransicion {
  tipo: TipoTransicion;
  anios: number | null;
  esperado: number | null;
}

export function evaluarTransicion(
  gradoPrevio: number | null,
  anioPrevio: number | null,
  gradoDestino: number | null,
  anioDestino: number | null,
  coincideSae = false,
): ResultadoTransicion {
  if (gradoPrevio === null || gradoDestino === null || !Number.isFinite(gradoPrevio) || !Number.isFinite(gradoDestino)) {
    return { tipo: 'sin_regla', anios: null, esperado: null };
  }
  const diff = anioPrevio !== null && anioDestino !== null ? anioDestino - anioPrevio : 1;
  const anios = Math.max(Number.isFinite(diff) ? diff : 1, 1);
  const esperado = gradoPrevio + anios;
  if (gradoDestino < gradoPrevio) return { tipo: 'retroceso', anios, esperado };
  if (anios >= 2) {
    return { tipo: gradoDestino <= esperado || coincideSae ? 'reingreso' : 'salto', anios, esperado };
  }
  if (gradoDestino === gradoPrevio + 1) return { tipo: 'promocion', anios, esperado };
  if (gradoDestino === gradoPrevio) return { tipo: 'repitencia', anios, esperado };
  return { tipo: coincideSae ? 'promocion' : 'salto', anios, esperado };
}

export function textoReingreso(anios: number, cursoPrevio: string, anioPrevio: number | null): string {
  return `Reingreso al SLEP después de ${anios} años sin matrícula en el sistema (último registro: ${cursoPrevio} ${anioPrevio ?? ''}). `
    + 'Solicite el certificado de promoción del último curso aprobado.';
}

export function motivoSaltoValido(motivo: string): boolean {
  const n = motivo.trim().length;
  return n >= MOTIVO_SALTO_MIN && n <= MOTIVO_SALTO_MAX;
}

/** Texto de observaciones de la matrícula; con salto agrega «[Salto de curso] <motivo>» (sin barras verticales). */
export function observacionesMatricula(base: string, salto: boolean, motivo: string): string {
  return salto ? `${base} ${MARCA_SALTO} ${motivo.trim().replace(/\|/g, '/')}` : base;
}

/** Una Firmada con Clave Única que el barrido aún no pasa a «Activa» ya está lista para emitir documentos. */
export function listaParaEmitir(mat: { estado?: string | null; estado_firma?: string | null; estado_renovacion?: string | null } | null | undefined): boolean {
  const estado = (mat?.estado || '').trim().toLowerCase();
  const firma = (mat?.estado_firma || '').trim().toLowerCase();
  // Una pre-matricula que no se concreto ("No renueva") o la fila de egreso no son matricula vigente: no se emite certificado.
  const renov = (mat?.estado_renovacion || '').trim().toLowerCase();
  if (renov === 'no renueva' || renov === 'egresado') return false;
  return estado === 'activa' || (estado === 'pendiente firma' && firma === 'firmada');
}

/** Una matricula anulada (error de registro) no es un curso cursado: no cuenta como antecedente. Espejo del filtro estado != Anulada del backend. */
export const esMatriculaAnulada = (m: object | null | undefined): boolean =>
  String((m as { estado?: string | null } | null | undefined)?.estado ?? '').trim().toLowerCase() === 'anulada';

/** Una pre-matricula 'Por renovar' es una propuesta del sistema (supone promocion), no un curso ya cursado. Espejo de matricula_service.es_propuesta_prematricula. */
export const esPropuestaPrematricula = (m: object | null | undefined): boolean =>
  ['por renovar', 'no renueva'].includes(String((m as { estado_renovacion?: string | null } | null | undefined)?.estado_renovacion ?? '').replace(/\s+/g, ' ').trim().toLowerCase());

/** Educacion especial: Laboral/Taller N. Escala propia: 8° Basico (8) < Laboral 1 (9) < Laboral 2 (10). Espejo de reglas_reingreso.py. */
export const esCursoLaboral = (curso: string | null | undefined): boolean => /laboral|taller/i.test(curso || '');
/**
 * Grado absoluto para evaluarTransicion. Basica 1..8 -> 1..8; media 1..4 -> 9..12; Laboral N -> 8+N (despues de 8° Basico).
 * Laboral contra media no es comparable (escalas distintas): devuelve null para que el par quede sin regla.
 */
/** EPJA / adultos: niveles, no grados anuales. Espejo de reglas_reingreso.es_curso_adultos. */
export const TIPOS_ADULTOS = [165, 167, 363, 463, 563, 663];
export const esCursoAdultos = (curso: string | null | undefined, codTipo?: number | string | null): boolean =>
  TIPOS_ADULTOS.includes(Number(codTipo)) || (/nivel/i.test(curso || '') && !/transici/i.test(curso || ''));

export function gradoAbsolutoTransicion(curso: string, codTipo: number | string | null | undefined, otroCurso: string): number | null {
  if (esCursoAdultos(curso, codTipo) || esCursoAdultos(otroCurso)) return null; // sin regla de salto en EPJA
  const m = (curso || '').match(/\d+/);
  if (!m) return null;
  const n = parseInt(m[0], 10);
  const esMedia = (c: string, cod: number | string | null | undefined) => /medio|media/i.test(c || '') || (Number.isFinite(Number(cod)) && Number(cod) >= 300);
  const otroEsMedia = /medio|media/i.test(otroCurso || '');
  if (esCursoLaboral(curso)) return otroEsMedia ? null : OFFSET_MEDIA + n;
  if (esCursoLaboral(otroCurso) && esMedia(curso, codTipo)) return null;
  return esMedia(curso, codTipo) ? OFFSET_MEDIA + n : n;
}