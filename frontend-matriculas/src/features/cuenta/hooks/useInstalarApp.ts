import { useEffect, useState } from 'react';

interface EventoInstalacion extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

export type EstadoInstalacion = 'instalada' | 'disponible' | 'ios' | 'no_soportado';

/** Modo standalone: la app ya corre instalada (incluye iOS, que usa navigator.standalone). */
function corriendoInstalada(): boolean {
  try {
    return window.matchMedia?.('(display-mode: standalone)').matches === true
      || (navigator as any).standalone === true;
  } catch { return false; }
}

function esIos(): boolean {
  try {
    const ua = navigator.userAgent || '';
    return /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  } catch { return false; }
}

/**
 * Instalación de la app (PWA sin service worker). Usa beforeinstallprompt cuando existe
 * (Chrome/Edge/Android); en iOS solo hay instrucciones; en otros navegadores, un aviso.
 */
export function useInstalarApp() {
  const [evento, setEvento] = useState<EventoInstalacion | null>(null);
  const [instalada, setInstalada] = useState<boolean>(corriendoInstalada);

  useEffect(() => {
    const alPrompt = (e: Event) => { e.preventDefault(); setEvento(e as EventoInstalacion); };
    const alInstalar = () => { setEvento(null); setInstalada(true); };
    window.addEventListener('beforeinstallprompt', alPrompt);
    window.addEventListener('appinstalled', alInstalar);
    return () => {
      window.removeEventListener('beforeinstallprompt', alPrompt);
      window.removeEventListener('appinstalled', alInstalar);
    };
  }, []);

  const estado: EstadoInstalacion = instalada ? 'instalada'
    : evento ? 'disponible'
    : esIos() ? 'ios'
    : 'no_soportado';

  const instalar = async () => {
    if (!evento) return;
    try {
      await evento.prompt();
      const r = await evento.userChoice;
      if (r.outcome === 'accepted') setInstalada(true);
    } catch { /* el navegador rechazó el aviso: se puede reintentar con el menú del navegador */ }
    setEvento(null);
  };

  return { estado, instalar };
}