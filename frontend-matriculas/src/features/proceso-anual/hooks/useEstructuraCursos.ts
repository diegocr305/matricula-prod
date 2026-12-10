import { useCallback, useMemo } from 'react';
import { claveCurso } from '../../../utils/alcanceCursos';
import { useEstadoProceso } from './useProcesoAnual';

/** Identidad de un curso por codigos (tipo de ensenanza, grado y letra): no depende del texto libre del nombre. */
export interface CodigoCurso { tipo: number | string | null | undefined; grado: number | string | null | undefined; letra: string | null | undefined }

const llaveCodigo = (c: CodigoCurso | null | undefined): string | null => {
  if (!c) return null;
  const tipo = Number(c.tipo);
  const grado = Number(c.grado);
  if (!Number.isFinite(tipo) || !Number.isFinite(grado) || tipo <= 0 || grado <= 0) return null;
  return `${tipo}|${grado}|${String(c.letra ?? '').trim().toUpperCase()}`;
};

/**
 * Estructura de cursos confirmada por el Director/a (steering 28, decision 2).
 * - Con la bandera del servidor activa y el proceso activo, el selector solo ofrece los cursos confirmados.
 * - Con la bandera apagada no se oculta nada: solo se advierte si el curso elegido no esta confirmado.
 * - Sin proceso activo no se filtra: el servidor responde 409 con lo que falta y esa respuesta se muestra tal cual.
 * Un curso cuenta como confirmado si coincide por (tipo, grado, letra) con la estructura (igual que el servidor) O por la
 * clave de su texto: «Kinder A» y «2° nivel de Transicion (Kinder) A» son el mismo curso (10, 5, A).
 * El servidor sigue siendo la autoridad; esto solo evita ofrecer opciones que se rechazarian.
 */
export const useEstructuraCursos = (colegio: string | number | undefined | null, anio: number | string) => {
  const anioNum = Number(anio) || 0;
  const { estado } = useEstadoProceso(colegio, true, anioNum || undefined);
  const claves = useMemo(
    () => new Set((estado?.estructura_cursos ?? []).map((c) => claveCurso(c.curso_etiqueta))),
    [estado],
  );
  // llave por codigos -> etiqueta de la estructura
  const porCodigo = useMemo(() => {
    const m = new Map<string, string>();
    for (const c of estado?.estructura_cursos ?? []) {
      const k = llaveCodigo({ tipo: c.cod_tipo_ensenanza, grado: c.cod_grado, letra: c.letra });
      if (k) m.set(k, c.curso_etiqueta);
    }
    return m;
  }, [estado]);
  const aplica = !!estado && !estado.no_disponible && anioNum >= estado.anio_desde;
  const hayEstructura = claves.size > 0;
  const confirmada = aplica && !!estado?.estructura_confirmada_en && hayEstructura;
  const filtra = aplica && !!estado?.exige_activacion && estado?.estado === 'activo' && hayEstructura;
  const estaEnEstructura = useCallback(
    (curso: string | null | undefined, codigo?: CodigoCurso | null): boolean => {
      const k = llaveCodigo(codigo);
      if (k && porCodigo.has(k)) return true;
      return !!curso && claves.has(claveCurso(curso));
    },
    [claves, porCodigo],
  );
  /** Con `codigoDe` cada curso se compara tambien por (tipo, grado, letra). */
  const filtrar = useCallback(
    (cursos: string[], codigoDe?: (curso: string) => CodigoCurso | null): string[] =>
      (filtra ? cursos.filter((c) => estaEnEstructura(c, codigoDe?.(c))) : cursos),
    [filtra, estaEnEstructura],
  );
  const noConfirmado = useCallback(
    (curso: string | null | undefined, codigo?: CodigoCurso | null): boolean =>
      confirmada && !!curso && !estaEnEstructura(curso, codigo),
    [confirmada, estaEnEstructura],
  );
  /** Nombre que el colegio dio al curso en su estructura confirmada (o el mismo texto si no coincide por codigos). */
  const etiquetar = useCallback(
    (curso: string, codigo?: CodigoCurso | null): string => {
      const k = llaveCodigo(codigo);
      return (confirmada && k && porCodigo.get(k)) || curso;
    },
    [confirmada, porCodigo],
  );
  return { filtrar, noConfirmado, etiquetar, filtra, estado };
};
