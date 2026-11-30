import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { ChevronsLeft, ChevronsRight, X } from 'lucide-react';
import { rutaActiva } from '../config/navegacion';
import type { GrupoNavegacion } from '../config/navegacion';

interface RielProps {
  grupos: GrupoNavegacion[];
  rutaActual: string;
  contraido: boolean;
  onAlternar: () => void;
  esMovil: boolean;
  cajonAbierto: boolean;
  onCerrarCajon: () => void;
}

/** Riel de navegación lateral del Kit Digital: contraíble en escritorio, cajón en móvil. */
export default function Riel({ grupos, rutaActual, contraido, onAlternar, esMovil, cajonAbierto, onCerrarCajon }: RielProps) {
  const cajonRef = useRef<HTMLDivElement>(null);
  const focoPrevio = useRef<HTMLElement | null>(null);

  // El cajón se cierra al cambiar de ruta
  useEffect(() => { onCerrarCajon(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [rutaActual]);

  // Cajón: mover el foco adentro, cerrar con Esc, atrapar Tab y restaurar el foco al cerrar
  useEffect(() => {
    if (!esMovil || !cajonAbierto) return;
    focoPrevio.current = document.activeElement as HTMLElement | null;
    const enfocables = () => Array.from(
      cajonRef.current?.querySelectorAll<HTMLElement>('a[href], button:not([disabled])') ?? []
    );
    enfocables()[0]?.focus();
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { e.preventDefault(); onCerrarCajon(); return; }
      if (e.key !== 'Tab') return;
      const els = enfocables();
      if (els.length === 0) return;
      const primero = els[0];
      const ultimo = els[els.length - 1];
      if (e.shiftKey && document.activeElement === primero) { e.preventDefault(); ultimo.focus(); }
      else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primero.focus(); }
    };
    document.addEventListener('keydown', alTeclear);
    return () => {
      document.removeEventListener('keydown', alTeclear);
      focoPrevio.current?.focus();
    };
  }, [esMovil, cajonAbierto, onCerrarCajon]);

  const compacto = !esMovil && contraido;

  const lista = (
    <ul className="space-y-4">
      {grupos.map(g => (
        <li key={g.titulo}>
          {!compacto ? (
            <p className="px-3 mb-1 text-[10px] font-bold uppercase tracking-wider text-blue-300 font-['gobCL',_sans-serif]">{g.titulo}</p>
          ) : (
            <div className="mx-3 mb-1 border-t border-white/15" aria-hidden="true"></div>
          )}
          <ul className="space-y-0.5">
            {g.items.map(item => {
              const activo = rutaActiva(rutaActual, item.ruta);
              const Icono = item.icono;
              return (
                <li key={item.ruta}>
                  <Link
                    to={item.ruta}
                    title={compacto ? item.texto : undefined}
                    aria-current={activo ? 'page' : undefined}
                    className={`relative flex items-center gap-3 h-10 rounded-md text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-white ${
                      compacto ? 'justify-center px-0' : 'px-3'
                    } ${activo ? 'bg-[#006BB9] text-white' : 'text-blue-100 hover:bg-white/10 hover:text-white'}`}
                  >
                    {activo && <span className="absolute left-0 top-1 bottom-1 w-[3px] rounded-r bg-[#FF1D3D]" aria-hidden="true"></span>}
                    <Icono size={18} className="shrink-0" aria-hidden="true" />
                    {compacto ? <span className="sr-only">{item.texto}</span> : <span className="truncate">{item.texto}</span>}
                  </Link>
                </li>
              );
            })}
          </ul>
        </li>
      ))}
    </ul>
  );

  if (esMovil) {
    if (!cajonAbierto) return null;
    return (
      <div className="fixed inset-0 z-50 flex" role="dialog" aria-modal="true" aria-label="Menú de navegación">
        <div ref={cajonRef} className="w-72 max-w-[85vw] bg-[#25306B] text-white h-full flex flex-col shadow-2xl">
          <div className="flex items-center justify-between px-4 h-14 border-b border-white/15">
            <span className="text-sm font-bold font-['gobCL',_sans-serif]">Menú</span>
            <button
              type="button"
              onClick={onCerrarCajon}
              aria-label="Cerrar menú"
              className="p-2 rounded-md hover:bg-white/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
            >
              <X size={18} aria-hidden="true" />
            </button>
          </div>
          <nav aria-label="Navegación principal" className="flex-1 overflow-y-auto p-3">{lista}</nav>
        </div>
        <div className="flex-1 bg-black/40" onClick={onCerrarCajon} aria-hidden="true"></div>
      </div>
    );
  }

  return (
    <aside
      className={`bg-[#25306B] text-white shrink-0 flex flex-col transition-[width] duration-200 ${contraido ? 'w-[68px]' : 'w-60'}`}
    >
      <nav aria-label="Navegación principal" className="flex-1 overflow-y-auto p-3">{lista}</nav>
      <div className="p-3 border-t border-white/15">
        <button
          type="button"
          onClick={onAlternar}
          aria-expanded={!contraido}
          aria-label={contraido ? 'Expandir menú lateral' : 'Contraer menú lateral'}
          title={contraido ? 'Expandir menú' : 'Contraer menú'}
          className={`flex items-center gap-2 w-full h-9 rounded-md text-xs font-semibold text-blue-100 hover:bg-white/10 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-white ${
            contraido ? 'justify-center' : 'px-3'
          }`}
        >
          {contraido ? <ChevronsRight size={18} aria-hidden="true" /> : (<><ChevronsLeft size={18} aria-hidden="true" /> Contraer</>)}
        </button>
      </div>
    </aside>
  );
}
