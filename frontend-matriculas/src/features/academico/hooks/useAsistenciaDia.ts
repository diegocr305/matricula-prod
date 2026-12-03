import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';

export interface AlumnoDia {
  id_estudiante: number;
  run: string | null;
  nombre: string;
  estado: 'P' | 'A' | null;
}

export interface DiaAsistencia {
  id_curso: number;
  curso: string;
  fecha: string;
  lectivo: boolean;
  motivo_no_lectivo: string | null;
  tomada: boolean;
  editable: boolean;
  motivo_no_editable: string | null;
  ventana_dias_lectivos: number;
  alumnos: AlumnoDia[];
}

/** Toma del día de un curso. Precarga a todos Presente (si el día no se tomó); nada se guarda hasta pulsar Guardar. */
export const useAsistenciaDia = (idCurso: number | null, fecha: string) => {
  const [dia, setDia] = useState<DiaAsistencia | null>(null);
  const [estados, setEstados] = useState<Record<number, 'P' | 'A'>>({});
  const [cargando, setCargando] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');

  const cargar = useCallback(async () => {
    if (!idCurso || !fecha) { setDia(null); return; }
    setCargando(true);
    setError('');
    try {
      const d = await llamarApi<DiaAsistencia>(`/academico/asistencia/dia?curso_id=${idCurso}&fecha=${fecha}`);
      setDia(d);
      setEstados(Object.fromEntries(d.alumnos.map((a) => [a.id_estudiante, a.estado ?? 'P'])));
    } catch (e: any) {
      setDia(null);
      setError(e.message);
    } finally {
      setCargando(false);
    }
  }, [idCurso, fecha]);

  useEffect(() => { setAviso(''); cargar(); }, [cargar]);

  const marcar = (id: number, estado: 'P' | 'A') => setEstados((e) => ({ ...e, [id]: estado }));
  const todosPresentes = () =>
    setEstados((e) => Object.fromEntries(Object.keys(e).map((k) => [k, 'P' as const])));

  const guardar = async () => {
    if (!dia) return;
    setGuardando(true);
    setError('');
    setAviso('');
    try {
      await llamarApi('/academico/asistencia/dia', {
        metodo: 'PUT',
        cuerpo: {
          curso_id: dia.id_curso, fecha: dia.fecha,
          alumnos: dia.alumnos.map((a) => ({ id_estudiante: a.id_estudiante, estado: estados[a.id_estudiante] ?? 'P' })),
        },
      });
      setAviso('Asistencia guardada.');
      await cargar();
      setAviso('Asistencia guardada.');
    } catch (e: any) {
      setError(e.message);
    } finally {
      setGuardando(false);
    }
  };

  return { dia, estados, cargando, guardando, error, aviso, marcar, todosPresentes, guardar };
};