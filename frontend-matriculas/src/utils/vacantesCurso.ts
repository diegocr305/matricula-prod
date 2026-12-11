/** Vacantes calculadas por el sistema (espejo de reglas_oferta.anexar_vacantes; el servidor es la autoridad).
 *  El Director/a solo ingresa la capacidad autorizada de cada sala.
 *  vacantes hoy = capacidad - matriculados.
 *  vacantes = capacidad - matriculados - continúan por confirmar - nuevos SAE pendientes.
 *  El SAE asigna por grado (sin letra): con un solo curso en el grado se descuenta de ese curso; con varios,
 *  `vacantes` es la del grado completo y `delGrado` es true. */
export interface FilaCapacidad {
  cod_tipo_ensenanza: number;
  cod_grado: number;
  letra: string;
  capacidad_autorizada: number | null;
  matriculados?: number;
  en_proceso?: number;
  nuevos_sae_grado?: number;
}
export interface VacantesFila { hoy: number | null; vacantes: number | null; delGrado: boolean }
export const claveCursoFila = (f: Pick<FilaCapacidad, 'cod_tipo_ensenanza' | 'cod_grado' | 'letra'>) =>
  `${f.cod_tipo_ensenanza}-${f.cod_grado}-${f.letra}`;
export function calcularVacantes(filas: FilaCapacidad[]): Record<string, VacantesFila> {
  const porGrado = new Map<string, FilaCapacidad[]>();
  for (const f of filas) {
    const k = `${f.cod_tipo_ensenanza}-${f.cod_grado}`;
    porGrado.set(k, [...(porGrado.get(k) ?? []), f]);
  }
  const salida: Record<string, VacantesFila> = {};
  for (const cursos of porGrado.values()) {
    const nuevos = Math.max(...cursos.map((c) => c.nuevos_sae_grado ?? 0));
    const completo = cursos.every((c) => c.capacidad_autorizada !== null);
    const totalGrado = completo
      ? cursos.reduce((s, c) => s + (c.capacidad_autorizada ?? 0) - (c.matriculados ?? 0) - (c.en_proceso ?? 0), 0) - nuevos
      : null;
    for (const c of cursos) {
      const cap = c.capacidad_autorizada;
      const m = c.matriculados ?? 0;
      const p = c.en_proceso ?? 0;
      salida[claveCursoFila(c)] = {
        hoy: cap === null ? null : cap - m,
        vacantes: cursos.length === 1 ? (cap === null ? null : cap - m - p - nuevos) : totalGrado,
        delGrado: cursos.length > 1,
      };
    }
  }
  return salida;
}
export const TEXTO_SOLO_CAPACIDAD =
  'Indique solo la capacidad autorizada de cada sala (máximo de estudiantes). El sistema descuenta automáticamente a los estudiantes que continúan y a los nuevos asignados por el SAE para calcular las vacantes. No reste usted esos alumnos.';
