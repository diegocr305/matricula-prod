import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';
import { useDescarga } from '../../academico/hooks/useCursosPermitidos';
import type { FilaOferta, SemaforoOferta } from './useOfertaColegio';

export interface FilaMonitoreo extends FilaOferta {
  id_establecimiento: number;
  rbd: string | null;
  nombre: string | null;
}

export interface ResumenColegioOferta {
  id_establecimiento: number;
  rbd: string | null;
  nombre: string | null;
  cursos: number;
  matriculados: number;
  en_proceso: number;
  vacantes: number;
  conteos: Record<SemaforoOferta, number>;
}

export interface Monitoreo {
  anio: number;
  filas: FilaMonitoreo[];
  colegios: ResumenColegioOferta[];
  conteos: Record<SemaforoOferta, number>;
}

/** Monitoreo de oferta educativa para el nivel central (solo lectura). */
export const useMonitoreoOferta = () => {
  const [anio, setAnio] = useState(2027);
  const [colegio, setColegio] = useState('');
  const [semaforo, setSemaforo] = useState<SemaforoOferta | ''>('');
  const [datos, setDatos] = useState<Monitoreo | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const { descargar, error: errorDescarga } = useDescarga();

  const qs = useCallback(() => {
    const p = new URLSearchParams({ anio: String(anio) });
    if (colegio) p.append('establecimiento_id', colegio);
    if (semaforo) p.append('semaforo', semaforo);
    return p.toString();
  }, [anio, colegio, semaforo]);

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    llamarApi<Monitoreo>(`/oferta/monitoreo?${qs()}`)
      .then((d) => { if (vigente) setDatos(d); })
      .catch((e: any) => { if (vigente) { setDatos(null); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [qs]);

  const exportar = () => descargar(`/oferta/monitoreo/exportar?${qs()}`, `Oferta_educativa_${anio}.xlsx`);

  return { anio, setAnio, colegio, setColegio, semaforo, setSemaforo, datos, cargando, error, errorDescarga, exportar };
};
