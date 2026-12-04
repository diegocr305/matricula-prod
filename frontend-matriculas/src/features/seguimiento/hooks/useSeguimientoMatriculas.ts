import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';

export interface AlertaOtroColegio {
  id: number;
  anio: number;
  estado: 'abierta' | 'informativa' | 'resuelta';
  creada_en: string | null;
  id_establecimiento_origen: number;
  colegio_origen: string | null;
  id_establecimiento_destino: number;
  colegio_destino: string | null;
  alumno: string;
  curso_destino: string | null;
  resuelta_en: string | null;
  nota_resolucion: string | null;
}

export interface MatriculaVigente {
  id_matricula: number;
  id_establecimiento: number;
  colegio: string | null;
  curso: string | null;
  estado: string;
  fecha_matricula: string | null;
}

export interface DobleMatricula {
  id_estudiante: number;
  anio: number;
  run: string | null;
  alumno: string;
  matriculas: MatriculaVigente[];
}

/** Seguimiento central (perfiles SLEP, solo lectura): doble matrícula vigente y alertas de otro colegio. */
export const useSeguimientoMatriculas = () => {
  const [anio, setAnio] = useState(new Date().getFullYear());
  const [estado, setEstado] = useState('');
  const [duplicados, setDuplicados] = useState<DobleMatricula[]>([]);
  const [alertas, setAlertas] = useState<AlertaOtroColegio[]>([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    const pAlertas = new URLSearchParams({ anio: String(anio) });
    if (estado) pAlertas.append('estado', estado);
    Promise.all([
      llamarApi<DobleMatricula[]>(`/alertas-matricula/duplicados-vigentes?anio=${anio}`),
      llamarApi<AlertaOtroColegio[]>(`/alertas-matricula/otro-colegio?${pAlertas.toString()}`),
    ])
      .then(([d, a]) => { if (vigente) { setDuplicados(d); setAlertas(a); } })
      .catch((e: any) => { if (vigente) setError(e.message); })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [anio, estado]);

  return { anio, setAnio, estado, setEstado, duplicados, alertas, cargando, error };
};

/** Alertas con origen en el colegio del usuario; el Director/a las marca como gestionadas. */
export const useAlertasMias = (activo: boolean) => {
  const [alertas, setAlertas] = useState<AlertaOtroColegio[]>([]);
  const [error, setError] = useState('');

  const recargar = useCallback(() => {
    if (!activo) return;
    llamarApi<AlertaOtroColegio[]>('/alertas-matricula/mias')
      .then((a) => setAlertas(a.filter((x) => x.estado !== 'resuelta')))
      .catch(() => setAlertas([]));
  }, [activo]);

  useEffect(() => { recargar(); }, [recargar]);

  const resolver = async (id: number, nota: string) => {
    setError('');
    try {
      await llamarApi(`/alertas-matricula/${id}/resolver`, { metodo: 'POST', cuerpo: { nota } });
      recargar();
      return true;
    } catch (e: any) {
      setError(e.message);
      return false;
    }
  };

  return { alertas, error, resolver };
};
