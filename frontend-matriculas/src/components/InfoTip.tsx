import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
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
 * y al tocar (móvil); Escape lo cierra. Misma mecánica que AyudaTermino, pero con el texto recibido por props.
 */
export default function InfoTip({ titulo, texto, className = '' }: Props) {
  const id = useId();
  const [hover, setHover] = useState(false);
  const [foco, setFoco] = useState(false);
  const [fijo, setFijo] = useState(false);
  const [cerradoPorEsc, setCerradoPorEsc] = useState(false);
  const [alineaDerecha, setAlineaDerecha] = useState(false);
  const raiz = useRef<HTMLSpanElement>(null);
  const abierto = (hover || foco || fijo) && !cerradoPorEsc;

  useLayoutEffect(() => {
    if (!abierto || !raiz.current) return;
    setAlineaDerecha(raiz.current.getBoundingClientRect().left + 256 > window.innerWidth);
  }, [abierto]);

  useEffect(() => {
    if (!abierto) return;
    const alPulsar = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setCerradoPorEsc(true); setFijo(false); }
    };
    const alTocarFuera = (e: Event) => {
      if (raiz.current && !raiz.current.contains(e.target as Node)) setFijo(false);
    };
    document.addEventListener('keydown', alPulsar);
    document.addEventListener('pointerdown', alTocarFuera);
    return () => {
      document.removeEventListener('keydown', alPulsar);
      document.removeEventListener('pointerdown', alTocarFuera);
    };
  }, [abierto]);

  const reabrir = () => setCerradoPorEsc(false);
  return (
    <span
      ref={raiz}
      className={`relative inline-flex items-center normal-case font-normal tracking-normal align-middle ${className}`}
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
      {abierto && (
        <span
          id={id}
          role="tooltip"
          className={`absolute ${alineaDerecha ? 'right-0' : 'left-0'} top-full z-50 mt-1 w-64 max-w-[80vw] rounded-md border border-gray-200 bg-white p-2.5 text-left text-xs leading-snug text-gray-700 shadow-lg`}
        >
          <span className="mb-0.5 block font-bold text-[#25306B]">{titulo}</span>
          {texto}
        </span>
      )}
    </span>
  );
}
