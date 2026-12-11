import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';
import { API_BASE_URL } from '../../../config/api';
import { consulta, type ResumenCentralSae, type ResumenColegioSae } from './useSae';

type Respuesta = ResumenCentralSae & ResumenColegioSae;

/** Resumen SAE del año: por colegio (perfiles de colegio) o central (con selector de colegio). */
export const useResumenSae = (esCentral: boolean, inicial: { anio?: number; colegio?: string } = {}) => {
  const hoy = new Date();
  const [anio, setAnio] = useState(inicial.anio || (hoy.getMonth() >= 8 ? hoy.getFullYear() + 1 : hoy.getFullYear()));
  const [colegio, setColegio] = useState(inicial.colegio || '');
  const [datos, setDatos] = useState<Respuesta | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const [errorDescarga, setErrorDescarga] = useState('');
  const [version, setVersion] = useState(0);
  const recargar = useCallback(() => setVersion(v => v + 1), []);

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    llamarApi<Respuesta>(`/sae/resumen?${consulta({ anio, establecimiento_id: esCentral ? colegio : undefined })}`)
      .then(d => { if (vigente) setDatos(d); })
      .catch((e: any) => { if (vigente) { setDatos(null); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [anio, colegio, esCentral, version]);

  const exportar = async () => {
    setErrorDescarga('');
    try {
      const res = await fetch(`${API_BASE_URL}/sae/resumen/exportar?${consulta({ anio, establecimiento_id: esCentral ? colegio : undefined })}`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
      });
      if (!res.ok) {
        let m = `No se pudo exportar (error ${res.status}).`;
        try { const d = await res.json(); if (typeof d?.detail === 'string') m = d.detail; } catch { /* sin cuerpo */ }
        throw new Error(m);
      }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = `resumen_sae_${anio}.xlsx`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      setErrorDescarga(e.message);
    }
  };

  return { anio, setAnio, colegio, setColegio, datos, cargando, error, errorDescarga, exportar, recargar };
};
