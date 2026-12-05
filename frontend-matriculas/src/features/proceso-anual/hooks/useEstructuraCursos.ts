import { useCallback, useMemo } from 'react';
import { claveCurso } from '../../../utils/alcanceCursos';
import { useEstadoProceso } from './useProcesoAnual';

/**
 * Estructura de cursos confirmada por el Director/a (steering 28, decision 2).
 * - Con la bandera del servidor activa y el proceso activo, el selector solo ofrece los cursos confirmados.
 * - Con la bandera apagada no se oculta nada: solo se advierte si el curso elegido no esta confirmado.
 * - Sin proceso activo no se filtra: el servidor responde 409 con lo que falta y esa respuesta se muestra tal cual.
 * El servidor sigue siendo la autoridad; esto solo evita ofrecer opciones que se rechazarian.
 */
export const useEstructuraCursos = (colegio: string | number | undefined | null, anio: number | string) => {
  const anioNum = Number(anio) || 0;
  const { estado } = useEstadoProceso(colegio, true, anioNum || undefined);

  const claves = useMemo(
    () => new Set((estado?.estructura_cursos ?? []).map((c) => claveCurso(c.curso_etiqueta))),
    [estado],
  );
  const aplica = !!estado && !estado.no_disponible && anioNum >= estado.anio_desde;
  const confirmada = aplica && !!estado?.estructura_confirmada_en && claves.size > 0;
  const filtra = aplica && !!estado?.exige_activacion && estado?.estado === 'activo' && claves.size > 0;

  const filtrar = useCallback(
    (cursos: string[]): string[] => (filtra ? cursos.filter((c) => claves.has(claveCurso(c))) : cursos),
    [filtra, claves],
  );
  const noConfirmado = useCallback(
    (curso: string | null | undefined): boolean => confirmada && !!curso && !claves.has(claveCurso(curso)),
    [confirmada, claves],
  );
  return { filtrar, noConfirmado, filtra, estado };
};
