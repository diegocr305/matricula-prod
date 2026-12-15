import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  FloatingArrow, arrow, autoUpdate, flip, offset, shift, size, useFloating,
} from '@floating-ui/react';
import { Info } from 'lucide-react';

interface Props {
  /** Nombre del número o columna que se explica (se usa en el aria-label y como título del globo). */
  titulo: string;
  /** Cómo se calcula el número (1 o 2 frases en lenguaje simple). */
  texto: string;
  className?: string;
}

/**
 * Ícono «i» con la explicación de cómo se calcula un número. Se abre al pasar el mouse, al enfocar con teclado
 * y al tocar (móvil); Escape lo cierra. El globo se dibuja en un portal (document.body) y se posiciona con
 * Floating UI: abajo por defecto, arriba si no hay espacio, desplazado para no salirse de la pantalla y sin
 * quedar recortado por tablas con scroll.
 */
export default function InfoTip({ titulo, texto, className = '' }: Props) {
  const id = useId();
  const [hover, setHover] = useState(false);
  const [foco, setFoco] = useState(false);
  const [fijo, setFijo] = useState(false);
  const [cerradoPorEsc, setCerradoPorEsc] = useState(false);
  const flecha = useRef<SVGSVGElement>(null);
  const abierto = (hover || foco || fijo) && !cerradoPorEsc;

  const { refs, floatingStyles, context } = useFloating({
    open: abierto,
    placement: 'bottom',
    whileElementsMounted: autoUpdate,
    middleware: [
      offset(8),
      flip({ padding: 8 }),
      shift({ padding: 8 }),
      size({
        padding: 8,
        apply({ availableWidth, elements }) {
          elements.floating.style.maxWidth = `${Math.max(120, Math.min(280, availableWidth))}px`;
        },
      }),
      arrow({ element: flecha }),
    ],
  });

  useEffect(() => {
    if (!abierto) return;
    const alPulsar = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setCerradoPorEsc(true); setFijo(false); }
    };
    const alTocarFuera = (e: Event) => {
      const t = e.target as Node;
      const ref = refs.domReference.current as HTMLElement | null;
      if (ref && ref.contains(t)) return;
      if (refs.floating.current && refs.floating.current.contains(t)) return;
      setFijo(false);
    };
    const alDesplazar = () => { setFijo(false); setHover(false); };
    document.addEventListener('keydown', alPulsar);
    document.addEventListener('pointerdown', alTocarFuera);
    window.addEventListener('scroll', alDesplazar, true);
    return () => {
      document.removeEventListener('keydown', alPulsar);
      document.removeEventListener('pointerdown', alTocarFuera);
      window.removeEventListener('scroll', alDesplazar, true);
    };
  }, [abierto, refs.domReference, refs.floating]);

  const reabrir = () => setCerradoPorEsc(false);

  return (
    <span
      ref={refs.setReference}
      className={`inline-flex items-center normal-case font-normal tracking-normal align-middle ${className}`}
      onPointerEnter={(e) => { if (e.pointerType === 'touch') return; reabrir(); setHover(true); }}
      onPointerLeave={(e) => { if (e.pointerType === 'touch') return; setHover(false); setCerradoPorEsc(false); }}
    >
      <button
        type="button"
        aria-label={`Cómo se calcula: ${titulo}`}
        aria-describedby={abierto ? id : undefined}
        aria-expanded={abierto}
        onFocus={() => { reabrir(); setFoco(true); }}
        onBlur={() => setFoco(false)}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); reabrir(); setFijo((v) => !v); }}
        className="inline-flex shrink-0 rounded-full text-gray-400 hover:text-[#006BB9] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]"
      >
        <Info size={14} aria-hidden="true" />
      </button>
      {abierto && createPortal(
        <div
          ref={refs.setFloating}
          id={id}
          role="tooltip"
          style={{ ...floatingStyles, maxWidth: 'min(280px, calc(100vw - 16px))' }}
          className="z-[1000] w-max whitespace-normal break-words rounded-md border border-gray-200 bg-white p-3 text-left text-[13px] font-normal normal-case tracking-normal leading-snug text-gray-700 shadow-lg"
        >
          <FloatingArrow ref={flecha} context={context} width={12} height={6} fill="white" stroke="#e5e7eb" strokeWidth={1} />
          <span className="mb-1 block font-bold text-[#25306B]">{titulo}</span>
          {texto}
        </div>,
        document.body,
      )}
    </span>
  );
}
