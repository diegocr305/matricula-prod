// Captura global de beforeinstallprompt: Chrome/Edge lo disparan una sola vez al cargar la
// pagina, antes de que el usuario llegue a Mi cuenta. Se importa desde main.tsx.
export interface EventoInstalacion extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

let evento: EventoInstalacion | null = null;
let instalada = false;
const oyentes = new Set<() => void>();
const avisar = () => oyentes.forEach((f) => f());

export function iniciarCapturaInstalacion(): void {
  try {
    window.addEventListener('beforeinstallprompt', (e: Event) => {
      e.preventDefault();
      evento = e as EventoInstalacion;
      avisar();
    });
    window.addEventListener('appinstalled', () => {
      evento = null;
      instalada = true;
      avisar();
    });
  } catch { /* sin window: no hace nada */ }
}

export const obtenerEventoInstalacion = () => evento;
export const obtenerInstaladaGlobal = () => instalada;
export function limpiarEventoInstalacion(): void { evento = null; avisar(); }
export function suscribirInstalacion(f: () => void): () => void {
  oyentes.add(f);
  return () => { oyentes.delete(f); };
}