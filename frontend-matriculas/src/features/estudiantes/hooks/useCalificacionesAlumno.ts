import { useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';

export interface NotaAsignatura {
  cod_subsector: number;
  asignatura: string;
  nota: number | null;
  concepto: string | null;
  eximido: boolean;
}

export interface CalificacionesAnio {
  anio: number;
  curso: string;
  asignaturas: NotaAsignatura[];
  promedio: number | null;
}

/** Notas finales históricas del alumno. Un 503 (migración pendiente) se informa como "no disponible aún", sin romper la ficha. */
export const useCalificacionesAlumno = (rut?: string) => {
  const [anios, setAnios] = useState<CalificacionesAnio[]>([]);
  const [cargando, setCargando] = useState(false);
  const [noDisponible, setNoDisponible] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let vigente = true;
    setAnios([]);
    setNoDisponible(false);
    setError('');
    if (!rut) return;
    setCargando(true);
    llamarApi<{ anios: CalificacionesAnio[] }>(`/academico/estudiantes/${encodeURIComponent(rut)}/calificaciones`)
      .then((d) => { if (vigente) setAnios(d.anios ?? []); })
      .catch((e: any) => {
        if (!vigente) return;
        if (/m[oó]dulo acad[eé]mico no disponible/i.test(e.message)) setNoDisponible(true);
        else setError(e.message);
      })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [rut]);

  return { anios, cargando, noDisponible, error };
};