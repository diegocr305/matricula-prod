import { llamarApi } from '../features/usuarios/api';

export interface InfoAnios {
  anio_actual: number;
  anios_permitidos: number[];
  siguiente_abierto: boolean;
}

/** Anio del proceso de admision: el mayor permitido si el periodo siguiente esta abierto; si no, el actual.
 *  Espejo de reglas_vista_ejecutiva.anio_admision_vigente. */
export function anioAdmisionVigente(info: Partial<InfoAnios> | null | undefined): number {
  if (info?.siguiente_abierto && info.anios_permitidos && info.anios_permitidos.length > 0) {
    return Math.max(...info.anios_permitidos.map(Number));
  }
  return Number(info?.anio_actual) || new Date().getFullYear();
}

let enCurso: Promise<number> | null = null;

/** Consulta GET /matriculas/anios-permitidos; si falla usa el anio calendario. Nunca lanza. */
export function obtenerAnioAdmision(): Promise<number> {
  if (!enCurso) {
    enCurso = llamarApi<InfoAnios>('/matriculas/anios-permitidos')
      .then(anioAdmisionVigente)
      .catch(() => new Date().getFullYear())
      .finally(() => { setTimeout(() => { enCurso = null; }, 30000); });
  }
  return enCurso;
}
