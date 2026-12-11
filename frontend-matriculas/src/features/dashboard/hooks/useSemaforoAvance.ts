import { useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';

export type SemaforoColor = 'rojo' | 'amarillo' | 'verde';

export interface ColegioAvance {
  id_establecimiento: number;
  rbd: string | null;
  nombre: string | null;
  requiere_proceso: boolean;
  estado: string;
  etiqueta_codigo: string;
  etiqueta: string;
  proyectados: number;
  matriculados: number;
  pct_avance: number | null;
  firmadas_cu: number;
  firmadas_papel: number;
  nuevos_sae_sin_matricular: number | null;
  pendientes_firma?: number | null;
  cursos_sin_capacidad: number;
  semaforo: SemaforoColor;
  accion_sugerida: string;
}

/** Semaforo de avance del proceso por establecimiento (GET /vista-ejecutiva/semaforo-avance). Un error no cierra sesion. */
export const useSemaforoAvance = (anio: number) => {
  const [colegios, setColegios] = useState<ColegioAvance[]>([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    llamarApi<{ anio: number; colegios: ColegioAvance[] }>(`/vista-ejecutiva/semaforo-avance?anio=${anio}`)
      .then((d) => { if (vigente) setColegios(d.colegios ?? []); })
      .catch((e: any) => { if (vigente) { setColegios([]); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [anio]);
  return { colegios, cargando, error };
};
