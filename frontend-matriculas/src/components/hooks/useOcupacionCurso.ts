import { useEffect, useState } from 'react';
import { API_BASE_URL } from '../../config/api';
import { ocupacionDesdeApi, type OcupacionOferta } from '../../utils/ocupacionCurso';

export interface AvisoOferta { codigo: string; nivel: 'amarillo' | 'rojo'; texto: string }

interface Entrada {
  anio: number | string;
  idEstablecimiento?: number | string | null;
  curso: string;
  tipo?: number | null;
  grado?: number | null;
  letra?: string | null;
}

/** Ocupación del curso (GET /oferta/curso-destino) para el contador y el bloqueo de sobrecupo. Nunca lanza: sin dato devuelve null. */
export function useOcupacionCurso({ anio, idEstablecimiento, curso, tipo, grado, letra }: Entrada) {
  const [ocupacion, setOcupacion] = useState<OcupacionOferta | null>(null);
  const [avisos, setAvisos] = useState<AvisoOferta[]>([]);
  useEffect(() => {
    if (!anio || !curso) { setOcupacion(null); setAvisos([]); return; }
    let vigente = true;
    const params = new URLSearchParams({ anio: String(anio), curso });
    if (idEstablecimiento) params.set('establecimiento_id', String(idEstablecimiento));
    if (tipo != null && grado != null) {
      params.set('cod_tipo_ensenanza', String(tipo));
      params.set('cod_grado', String(grado));
      params.set('letra', letra || '');
    }
    fetch(`${API_BASE_URL}/oferta/curso-destino?${params.toString()}`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!vigente) return;
        setOcupacion(data ? ocupacionDesdeApi(data) : null);
        setAvisos(Array.isArray(data?.avisos) ? data.avisos : []);
      })
      .catch(() => { if (vigente) { setOcupacion(null); setAvisos([]); } });
    return () => { vigente = false; };
  }, [anio, idEstablecimiento, curso, tipo, grado, letra]);
  return { ocupacion, avisos };
}