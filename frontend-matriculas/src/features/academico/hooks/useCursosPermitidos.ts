import { useCallback, useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { API_BASE_URL } from '../../../config/api';
import { llamarApi } from '../../usuarios/api';
import type { CursoAcademico } from './useConfiguracionCalendario';

/** Cursos del colegio y año que el perfil puede ver (el servidor ya los filtra por alcance). */
export const useCursosPermitidos = (anio: number) => {
  const { colegioSeleccionado } = useOutletContext<{ colegioSeleccionado: string }>();
  const [cursos, setCursos] = useState<CursoAcademico[]>([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    const p = new URLSearchParams({ anio: String(anio) });
    if (colegioSeleccionado) p.append('establecimiento_id', colegioSeleccionado);
    llamarApi<CursoAcademico[]>(`/academico/cursos?${p.toString()}`)
      .then((d) => { if (vigente) setCursos(d); })
      .catch((e: any) => { if (vigente) { setCursos([]); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [anio, colegioSeleccionado]);

  return { cursos, cargando, error, colegioSeleccionado };
};

export const hoyISO = (): string => {
  const d = new Date();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const dia = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${m}-${dia}`;
};

export const useDescarga = () => {
  const [error, setError] = useState('');
  const descargar = useCallback(async (ruta: string, nombreDefecto: string) => {
    setError('');
    try {
      const res = await fetch(`${API_BASE_URL}${ruta}`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } });
      if (!res.ok) {
        let detalle = '';
        try { detalle = (await res.json())?.detail; } catch { /* sin cuerpo */ }
        throw new Error(typeof detalle === 'string' && detalle ? detalle : `No se pudo exportar (error ${res.status}).`);
      }
      const nombre = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? nombreDefecto;
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = nombre;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      setError(e.message);
    }
  }, []);
  return { descargar, error };
};