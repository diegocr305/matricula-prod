import React, { useEffect, useRef, useState, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { MoreHorizontal } from 'lucide-react';

export interface ItemMenuAcciones {
  clave: string;
  texto: string;
  icono?: React.ReactNode;
  onClick?: () => void;
  /** Navegación interna (react-router). */
  to?: string;
  state?: unknown;
  /** Enlace externo en pestaña nueva. */
  href?: string;
  deshabilitado?: boolean;
  peligro?: boolean;
  oculto?: boolean;
}

interface MenuAccionesProps {
  etiqueta: string;
  items: ItemMenuAcciones[];
  /** Texto del botón (por defecto solo el icono "⋯"). */
  textoBoton?: string;
  /** Alineación del panel respecto del botón. */
  alineacion?: 'derecha' | 'izquierda';
  className?: string;
}

const ANCHO_PANEL = 224;

/** Menú desplegable accesible (role="menu"), posicionado en "fixed" para no quedar recortado por tablas con scroll. */
export default function MenuAcciones({ etiqueta, items, textoBoton, alineacion = 'derecha', className = '' }: MenuAccionesProps) {
  const [abierto, setAbierto] = useState(false);
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: 0, left: 0 });
  const botonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const visibles = items.filter(i => !i.oculto);

  const calcularPosicion = useCallback(() => {
    const r = botonRef.current?.getBoundingClientRect();
    if (!r) return;
    const alto = visibles.length * 36 + 8;
    let left = alineacion === 'derecha' ? r.right - ANCHO_PANEL : r.left;
    left = Math.max(8, Math.min(left, window.innerWidth - ANCHO_PANEL - 8));
    let top = r.bottom + 4;
    if (top + alto > window.innerHeight - 8) top = Math.max(8, r.top - alto - 4);
    setPos({ top, left });
  }, [alineacion, visibles.length]);

  const cerrar = useCallback((devolverFoco: boolean) => {
    setAbierto(false);
    if (devolverFoco) botonRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!abierto) return;
    calcularPosicion();
    const itemsEl = panelRef.current?.querySelectorAll<HTMLElement>('[role="menuitem"]:not([aria-disabled="true"])');
    itemsEl?.[0]?.focus();
    const fueraDelMenu = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!panelRef.current?.contains(t) && !botonRef.current?.contains(t)) setAbierto(false);
    };
    const reajustar = () => setAbierto(false);
    document.addEventListener('mousedown', fueraDelMenu);
    window.addEventListener('resize', reajustar);
    window.addEventListener('scroll', reajustar, true);
    return () => {
      document.removeEventListener('mousedown', fueraDelMenu);
      window.removeEventListener('resize', reajustar);
      window.removeEventListener('scroll', reajustar, true);
    };
  }, [abierto, calcularPosicion]);

  if (visibles.length === 0) return null;

  const alTeclear = (e: React.KeyboardEvent) => {
    const els = Array.from(panelRef.current?.querySelectorAll<HTMLElement>('[role="menuitem"]:not([aria-disabled="true"])') ?? []);
    const idx = els.indexOf(document.activeElement as HTMLElement);
    if (e.key === 'Escape') { e.preventDefault(); cerrar(true); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); els[(idx + 1) % els.length]?.focus(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); els[(idx - 1 + els.length) % els.length]?.focus(); }
    else if (e.key === 'Home') { e.preventDefault(); els[0]?.focus(); }
    else if (e.key === 'End') { e.preventDefault(); els[els.length - 1]?.focus(); }
    else if (e.key === 'Tab') { cerrar(false); }
  };

  const claseItem = (i: ItemMenuAcciones) =>
    `flex w-full items-center gap-2 px-3 h-9 text-sm text-left transition-colors focus:outline-none focus:bg-[#EDF0F5] ${
      i.deshabilitado
        ? 'text-gray-400 cursor-not-allowed'
        : i.peligro
        ? 'text-[#FF1D3D] hover:bg-red-50 focus:bg-red-50'
        : 'text-[#25306B] hover:bg-[#EDF0F5]'
    }`;

  return (
    <>
      <button
        ref={botonRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={abierto}
        aria-label={etiqueta}
        title={etiqueta}
        onClick={() => setAbierto(a => !a)}
        onKeyDown={(e) => { if (e.key === 'ArrowDown' && !abierto) { e.preventDefault(); setAbierto(true); } }}
        className={`inline-flex items-center justify-center gap-1 h-8 min-w-8 px-1.5 rounded-md border border-gray-300 bg-white text-[#25306B] hover:bg-[#EDF0F5] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] text-xs font-semibold ${className}`}
      >
        <MoreHorizontal size={16} aria-hidden="true" />
        {textoBoton && <span>{textoBoton}</span>}
      </button>
      {abierto && createPortal(
        <div
          ref={panelRef}
          role="menu"
          aria-label={etiqueta}
          onKeyDown={alTeclear}
          style={{ position: 'fixed', top: pos.top, left: pos.left, width: ANCHO_PANEL }}
          className="z-[70] bg-white border border-gray-200 rounded-lg shadow-xl py-1"
        >
          {visibles.map(i => {
            const contenido = (<>{i.icono}<span className="truncate">{i.texto}</span></>);
            if (i.to && !i.deshabilitado) {
              return (
                <Link key={i.clave} role="menuitem" tabIndex={-1} to={i.to} state={i.state} onClick={() => cerrar(false)} className={claseItem(i)}>
                  {contenido}
                </Link>
              );
            }
            if (i.href && !i.deshabilitado) {
              return (
                <a key={i.clave} role="menuitem" tabIndex={-1} href={i.href} target="_blank" rel="noopener noreferrer" onClick={() => cerrar(false)} className={claseItem(i)}>
                  {contenido}
                </a>
              );
            }
            return (
              <button
                key={i.clave}
                type="button"
                role="menuitem"
                tabIndex={-1}
                aria-disabled={i.deshabilitado || undefined}
                onClick={() => { if (i.deshabilitado) return; cerrar(false); i.onClick?.(); }}
                className={claseItem(i)}
              >
                {contenido}
              </button>
            );
          })}
        </div>,
        document.body
      )}
    </>
  );
}
