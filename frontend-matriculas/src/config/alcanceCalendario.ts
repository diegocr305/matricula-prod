/** Validación en cliente del alcance y las fechas de modificaciones y suspensiones.
 *  Espejo de backend/reglas_alcance_calendario.py: el servidor vuelve a validar siempre. */

export type ModoAlcance = 'colegio' | 'curso';

export interface AlcanceCodigos {
  cod_tipo_ensenanza: number | null;
  cod_grado: number | null;
  letra: string;
}

const RE_LETRA = /^[A-ZÑ]{1,3}$/;

/** Clave del <option> de un curso: tipo|grado|letra. */
export const claveAlcance = (a: AlcanceCodigos): string =>
  a.cod_tipo_ensenanza == null || a.cod_grado == null ? '' : `${a.cod_tipo_ensenanza}|${a.cod_grado}|${a.letra || ''}`;

export const alcanceDesdeClave = (clave: string): AlcanceCodigos => {
  if (!clave) return { cod_tipo_ensenanza: null, cod_grado: null, letra: '' };
  const [tipo, grado, letra] = clave.split('|');
  return { cod_tipo_ensenanza: Number(tipo), cod_grado: Number(grado), letra: letra ?? '' };
};

/** Errores del alcance elegido (lista vacía = válido). */
export const validarAlcance = (modo: ModoAlcance, a: AlcanceCodigos): string[] => {
  if (modo === 'colegio') return [];
  const errores: string[] = [];
  if (a.cod_tipo_ensenanza == null || a.cod_grado == null) {
    errores.push('Elija el curso de la lista (o cambie el alcance a «Todo el colegio»).');
    return errores;
  }
  if (!Number.isInteger(a.cod_tipo_ensenanza) || a.cod_tipo_ensenanza < 1) errores.push('El tipo de enseñanza debe ser un número positivo.');
  if (!Number.isInteger(a.cod_grado) || a.cod_grado < 1) errores.push('El grado debe ser un número positivo.');
  const letra = (a.letra || '').trim().toUpperCase();
  if (letra && !RE_LETRA.test(letra)) errores.push('La letra del curso debe tener de 1 a 3 letras (por ejemplo A o B).');
  return errores;
};

/** Error si la fecha (AAAA-MM-DD) no cae dentro del año indicado. */
export const errorFechaEnAnio = (fecha: string, anio: number, nombre: string): string | null => {
  if (!fecha) return `${nombre}: indique la fecha.`;
  if (!fecha.startsWith(`${anio}-`)) return `${nombre} debe estar dentro del año ${anio}.`;
  return null;
};

export const errorFechaDocumento = (fecha: string, nombre: string): string | null => {
  if (!fecha) return null;
  const anio = Number(fecha.slice(0, 4));
  return anio >= 2000 && anio <= 2100 ? null : `${nombre} no es válida.`;
};

export const textoAlcance = (a: { cod_tipo_ensenanza: number | null; cod_grado: number | null; letra: string | null }, etiquetas?: Map<string, string>): string => {
  if (a.cod_tipo_ensenanza == null && a.cod_grado == null && !a.letra) return 'Todo el colegio';
  const clave = claveAlcance({ cod_tipo_ensenanza: a.cod_tipo_ensenanza, cod_grado: a.cod_grado, letra: a.letra ?? '' });
  const etiqueta = etiquetas?.get(clave);
  if (etiqueta) return etiqueta;
  return [a.cod_tipo_ensenanza != null && `tipo de enseñanza ${a.cod_tipo_ensenanza}`, a.cod_grado != null && `grado ${a.cod_grado}`, a.letra && `letra ${a.letra}`]
    .filter(Boolean).join(', ');
};
