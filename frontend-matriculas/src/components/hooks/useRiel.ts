import { useCallback, useEffect, useState } from 'react';

const CLAVE = 'rgm.riel.contraido';
const MQ_ESCRITORIO = '(min-width: 1024px)';
const MQ_MOVIL = '(max-width: 859px)';

/** Lee el estado guardado; si no hay, contraído por defecto bajo 1024 px. */
function estadoInicialContraido(): boolean {
  try {
    const guardado = localStorage.getItem(CLAVE);
    if (guardado === '1') return true;
    if (guardado === '0') return false;
  } catch { /* localStorage no disponible */ }
  return typeof window !== 'undefined' && !window.matchMedia(MQ_ESCRITORIO).matches;
}

/** Estado del riel: contraído (persistente), modo móvil y cajón abierto. */
export function useRiel() {
  const [contraido, setContraido] = useState<boolean>(estadoInicialContraido);
  const [esMovil, setEsMovil] = useState<boolean>(() => window.matchMedia(MQ_MOVIL).matches);
  const [cajonAbierto, setCajonAbierto] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia(MQ_MOVIL);
    const alCambiar = (e: MediaQueryListEvent) => {
      setEsMovil(e.matches);
      if (!e.matches) setCajonAbierto(false);
    };
    mq.addEventListener('change', alCambiar);
    return () => mq.removeEventListener('change', alCambiar);
  }, []);

  const alternarContraido = useCallback(() => {
    setContraido(prev => {
      const nuevo = !prev;
      try { localStorage.setItem(CLAVE, nuevo ? '1' : '0'); } catch { /* sin persistencia */ }
      return nuevo;
    });
    // Los mapas (Leaflet) necesitan recalcular su ancho tras la transición del riel
    setTimeout(() => window.dispatchEvent(new Event('resize')), 250);
  }, []);

  const abrirCajon = useCallback(() => setCajonAbierto(true), []);
  const cerrarCajon = useCallback(() => setCajonAbierto(false), []);

  return { contraido, alternarContraido, esMovil, cajonAbierto, abrirCajon, cerrarCajon };
}
