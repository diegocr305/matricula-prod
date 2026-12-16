import { claveCurso } from './alcanceCursos';

/** Plan (código) cuyo listado de cursos contiene el curso dado, o null si ninguno. Con `preferido` y empate, gana ese plan. */
export function planDeCurso(
  curso: string,
  cursosPorPlan: Record<string, string[]>,
  preferido?: string,
): string | null {
  const clave = claveCurso(curso);
  if (!clave) return null;
  const planes = Object.keys(cursosPorPlan || {}).filter(p => (cursosPorPlan[p] || []).some(c => claveCurso(c) === clave));
  if (planes.length === 0) return null;
  if (preferido && planes.includes(preferido)) return preferido;
  return planes[0];
}

/**
 * Plan a usar cuando el actual no lo ofrece el colegio. Orden: plan del SAE, plan del curso ya elegido, primer plan ofrecido.
 * Plan y curso nunca deben quedar descoordinados (un plan distinto al del curso produce avisos y bloqueos falsos).
 */
export function elegirPlanOfrecido(opciones: {
  ofrecidos: Array<string | number>;
  planSae: number | null;
  cursoSeleccionado: string;
  cursosPorPlan: Record<string, string[]>;
}): string | null {
  const ofrecidos = opciones.ofrecidos.map(String);
  if (ofrecidos.length === 0) return null;
  if (opciones.planSae && ofrecidos.includes(String(opciones.planSae))) return String(opciones.planSae);
  const delCurso = opciones.cursoSeleccionado ? planDeCurso(opciones.cursoSeleccionado, opciones.cursosPorPlan) : null;
  if (delCurso && ofrecidos.includes(delCurso)) return delCurso;
  return ofrecidos[0];
}
