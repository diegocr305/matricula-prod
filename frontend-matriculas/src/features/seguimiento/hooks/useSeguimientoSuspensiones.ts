import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';
import { useDescarga } from '../../academico/hooks/useCursosPermitidos';
import type { EstadoSuspension, Suspension } from '../../academico/hooks/useConfiguracionCalendario';

export interface SuspensionSeguimiento extends Suspension {
  alcance: string;
  recuperaciones_registradas?: number;
  sin_recuperacion_registrada?: boolean;
}

export interface ColegioSeguimiento {
  id_establecimiento: number;
  rbd: string | null;
  nombre: string | null;
  sin_rex: SuspensionSeguimiento[];
  rechazadas: SuspensionSeguimiento[];
  recuperaciones_pendientes: SuspensionSeguimiento[];
  conteos: { en_tramite: number; autorizada: number; rechazada: number; atrasadas: number; sin_recuperacion: number };
}

export interface Seguimiento {
  anio: number;
  colegios: ColegioSeguimiento[];
  totales: { en_tramite: number; autorizada: number; rechazada: number; atrasadas: number; sin_recuperacion: number };
}

/** Seguimiento de suspensiones de clases por colegio (perfiles SLEP, solo lectura). */
export const useSeguimientoSuspensiones = () => {
  const [anio, setAnio] = useState(2027);
  const [colegio, setColegio] = useState('');
  const [estado, setEstado] = useState<EstadoSuspension | ''>('');
  const [datos, setDatos] = useState<Seguimiento | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const { descargar, error: errorDescarga } = useDescarga();

  const qs = useCallback(() => {
    const p = new URLSearchParams({ anio: String(anio) });
    if (colegio) p.append('establecimiento_id', colegio);
    if (estado) p.append('estado', estado);
    return p.toString();
  }, [anio, colegio, estado]);

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    llamarApi<Seguimiento>(`/suspensiones/seguimiento?${qs()}`)
      .then((d) => { if (vigente) setDatos(d); })
      .catch((e: any) => { if (vigente) { setDatos(null); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [qs]);

  const exportar = () => descargar(`/suspensiones/seguimiento/exportar?${qs()}`, `Seguimiento_suspensiones_${anio}.xlsx`);

  return { anio, setAnio, colegio, setColegio, estado, setEstado, datos, cargando, error, errorDescarga, exportar };
};
