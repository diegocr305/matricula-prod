import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';

export interface AlumnoDia {
  id_estudiante: number;
  run: string | null;
  nombre: string;
  estado: 'P' | 'A' | null;
}

export type ViaFirma = 'mineduc' | 'totp_rgm';

export interface FirmaDia {
  firmante: string | null;
  via: ViaFirma;
  firmado_en: string;
  huella_corta: string;
  id?: number;
  /** firmada (Mineduc), provisoria (respaldo sin ratificar) o ratificada. */
  estado?: 'firmada' | 'provisoria' | 'ratificada';
  provisoria?: boolean;
  ratificada_en?: string | null;
}

export interface ResultadoFirma {
  ok: boolean;
  /** El intento falló porque Mineduc no responde. */
  mineducCaido?: { respaldoDisponible: boolean };
  /** El usuario quedó bloqueado por intentos (429). */
  bloqueado?: boolean;
  mensaje?: string;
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
  firma?: FirmaDia | null;
  firma_obligatoria?: boolean;
  firma_disponible?: boolean;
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

  /** Guarda la asistencia. Con firma envia el codigo (nunca se conserva) y devuelve el resultado para el modal. */
  const guardar = async (firma?: { via: ViaFirma; codigo: string }): Promise<ResultadoFirma> => {
    if (!dia) return { ok: false };
    setGuardando(true);
    setError('');
    setAviso('');
    try {
      await llamarApi('/academico/asistencia/dia', {
        metodo: 'PUT',
        cuerpo: {
          curso_id: dia.id_curso, fecha: dia.fecha,
          alumnos: dia.alumnos.map((a) => ({ id_estudiante: a.id_estudiante, estado: estados[a.id_estudiante] ?? 'P' })),
          ...(firma ? { firma_via: firma.via, codigo_firma: firma.codigo } : {}),
        },
      });
      const msg = firma ? 'Asistencia firmada y guardada.' : 'Asistencia guardada.';
      setAviso(msg);
      await cargar();
      setAviso(msg);
      return { ok: true };
    } catch (e: any) {
      const d = e?.detalle;
      if (e?.status === 503 && d && typeof d === 'object' && d.codigo === 'MINEDUC_NO_DISPONIBLE') {
        return { ok: false, mensaje: e.message, mineducCaido: { respaldoDisponible: !!d.respaldo_disponible } };
      }
      if (firma) return { ok: false, mensaje: e.message, bloqueado: e?.status === 429 };
      setError(e.message);
      return { ok: false, mensaje: e.message };
    } finally {
      setGuardando(false);
    }
  };

  return { dia, estados, cargando, guardando, error, aviso, marcar, todosPresentes, guardar };
};