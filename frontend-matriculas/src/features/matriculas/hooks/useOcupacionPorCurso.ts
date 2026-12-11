import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';
import { claveCurso } from '../../../utils/alcanceCursos';

export interface FilaOcupacion {
  cod_tipo_ensenanza: number;
  cod_grado: number;
  letra: string;
  curso_etiqueta: string;
  cupos: number | null;
  matriculados: number;
  por_confirmar: number;
  vacantes_hoy: number | null;
  vacantes_si_confirman: number | null;
  ocupacion: 'sin_vacantes' | 'no_alcanza' | 'ok' | 'sin_datos';
}

/** Fila del curso filtrado: se compara por clave normalizada (sin tildes, °, mayúsculas ni espacios repetidos). */
export const buscarFilaCurso = (filas: FilaOcupacion[], curso: string): FilaOcupacion | null => {
  if (!curso) return null;
  const clave = claveCurso(curso);
  return filas.find((f) => claveCurso(f.curso_etiqueta) === clave) ?? null;
};

/**
 * Ocupación por curso del colegio y año (`/oferta/ocupacion`). Una sola consulta compartida por la tabla plegable y la barra del
 * curso filtrado. Solo consulta cuando `activo` es verdadero (tabla abierta o curso elegido).
 */
export const useOcupacionPorCurso = (anio: number, idEstablecimiento: number | string | null | undefined, activo: boolean) => {
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [filas, setFilas] = useState<FilaOcupacion[]>([]);
  const [noDisponible, setNoDisponible] = useState(false);

  const cargar = useCallback(async () => {
    if (!idEstablecimiento) return;
    setCargando(true);
    setError('');
    try {
      const d = await llamarApi<{ cursos: FilaOcupacion[]; no_disponible: boolean }>(`/oferta/ocupacion?anio=${anio}&establecimiento_id=${idEstablecimiento}`);
      setFilas(d.cursos || []);
      setNoDisponible(Boolean(d.no_disponible));
    } catch (e: any) {
      setError(e.message || 'No se pudo cargar la ocupación por curso.');
    } finally {
      setCargando(false);
    }
  }, [anio, idEstablecimiento]);

  useEffect(() => { if (activo) cargar(); }, [activo, cargar]);

  return { filas, cargando, error, noDisponible, cargar };
};

export type OcupacionPorCursoDatos = ReturnType<typeof useOcupacionPorCurso>;
