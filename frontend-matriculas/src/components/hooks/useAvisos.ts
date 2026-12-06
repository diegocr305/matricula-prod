import { useCallback, useEffect, useState } from 'react';
import { API_BASE_URL } from '../../config/api';

export interface AvisoUsuario {
  id: number;
  tipo: string;
  titulo: string;
  mensaje: string;
  id_matricula: number | null;
  enlace: string | null;
  creado_en: string | null;
  leido: boolean;
  /** El sistema lo cerro porque el paso o la alerta ya se completo. */
  resuelto?: boolean;
}

const INTERVALO_MS = 60_000;

/** Avisos internos del usuario (campana). Sondeo cada 60 s; un fallo de red no molesta al usuario. */
export function useAvisos() {
  const [avisos, setAvisos] = useState<AvisoUsuario[]>([]);
  const [noLeidos, setNoLeidos] = useState(0);

  const cabeceras = () => ({ Authorization: `Bearer ${localStorage.getItem('token')}` });

  const refrescar = useCallback(async () => {
    if (!localStorage.getItem('token')) return;
    try {
      const [rc, rl] = await Promise.all([
        fetch(`${API_BASE_URL}/avisos/conteo`, { headers: cabeceras() }),
        fetch(`${API_BASE_URL}/avisos`, { headers: cabeceras() }),
      ]);
      if (rc.ok) setNoLeidos((await rc.json()).no_leidos ?? 0);
      if (rl.ok) setAvisos(await rl.json());
    } catch {
      /* sin conexión: se reintenta en el siguiente ciclo */
    }
  }, []);

  useEffect(() => {
    refrescar();
    const t = window.setInterval(refrescar, INTERVALO_MS);
    // Al volver a la pestana (por ejemplo tras completar un paso en otra pantalla) se consulta de inmediato.
    const alVolver = () => { if (document.visibilityState === 'visible') refrescar(); };
    document.addEventListener('visibilitychange', alVolver);
    return () => { window.clearInterval(t); document.removeEventListener('visibilitychange', alVolver); };
  }, [refrescar]);

  const marcarTodos = useCallback(async () => {
    try {
      await fetch(`${API_BASE_URL}/avisos/leidos`, { method: 'POST', headers: cabeceras() });
    } catch { /* ignorado */ }
    refrescar();
  }, [refrescar]);

  const marcarUno = useCallback(async (id: number) => {
    try {
      await fetch(`${API_BASE_URL}/avisos/${id}/leido`, { method: 'POST', headers: cabeceras() });
    } catch { /* ignorado */ }
    refrescar();
  }, [refrescar]);

  return { avisos, noLeidos, refrescar, marcarTodos, marcarUno };
}