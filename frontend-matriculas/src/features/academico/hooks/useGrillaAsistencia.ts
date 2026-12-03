import { useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';

export interface AlumnoGrilla {
  id_estudiante: number;
  run: string | null;
  nombre: string;
  celdas: string[];
  presentes: number;
  ausentes: number;
  sin_asistencia: number;
  dias_trabajados: number;
  porcentaje: number | null;
}

export interface GrillaMensual {
  id_curso: number;
  curso: string;
  anio: number;
  mes: number;
  mes_nombre: string;
  dias: { dia: number; fecha: string; lectivo: boolean; tomado: boolean; dia_semana: string }[];
  dias_trabajados_mes: number;
  alumnos: AlumnoGrilla[];
  firmas?: Record<string, { firmante: string | null; via: 'mineduc' | 'totp_rgm'; firmado_en: string; huella_corta: string; provisoria?: boolean; estado?: string }>;
}

export const useGrillaAsistencia = (idCurso: number | null, anio: number, mes: number) => {
  const [grilla, setGrilla] = useState<GrillaMensual | null>(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!idCurso) { setGrilla(null); return; }
    let vigente = true;
    setCargando(true);
    setError('');
    llamarApi<GrillaMensual>(`/academico/asistencia/grilla?curso_id=${idCurso}&anio=${anio}&mes=${mes}`)
      .then((g) => { if (vigente) setGrilla(g); })
      .catch((e: any) => { if (vigente) { setGrilla(null); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [idCurso, anio, mes]);

  return { grilla, cargando, error };
};