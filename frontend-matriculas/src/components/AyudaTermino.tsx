import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { HelpCircle } from 'lucide-react';
import { GLOSARIO, type ClaveGlosario } from '../config/glosario';

interface Props {
  /** Clave del término en config/glosario.ts. */
  termino: ClaveGlosario;
  /** Si se entrega, el texto se subraya con línea punteada y el ícono "?" va a su lado. */
  children?: ReactNode;
  className?: string;
}

/**
 * Ayuda contextual: ícono "?" (o texto subrayado) con la definición del término.
 * Se abre al pasar el mouse, al enfocar con teclado y al tocar; Escape lo cierra.
 */
export default function AyudaTermino({ termino, children, className = '' }: Props) {
  const entrada = GLOSARIO[termino];
  const id = useId();
  const [hover, setHover] = useState(false);
  const [foco, setFoco] = useState(false);
  const [fijo, setFijo] = useState(false);
  const [cerradoPorEsc, setCerradoPorEsc] = useState(false);
  const raiz = useRef<HTMLSpanElement>(null);
  const [alineaDerecha, setAlineaDerecha] = useState(false);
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

  if (!entrada) return <>{children}</>;

  const reabrir = () => setCerradoPorEsc(false);

  return (
    <span
      ref={raiz}
      className={`relative inline-flex items-center gap-1 normal-case font-normal tracking-normal ${className}`}
      onPointerEnter={(e) => { if (e.pointerType === 'touch') return; reabrir(); setHover(true); }}
      onPointerLeave={(e) => { if (e.pointerType === 'touch') return; setHover(false); setCerradoPorEsc(false); }}
    >
      {children && <span className="underline decoration-dotted decoration-gray-400 underline-offset-2">{children}</span>}
      <button
        type="button"
        aria-label={`Ayuda: ${entrada.termino}`}
        aria-describedby={abierto ? id : undefined}
        aria-expanded={abierto}
        onFocus={() => { reabrir(); setFoco(true); }}
        onBlur={() => setFoco(false)}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); reabrir(); setFijo(v => !v); }}
        className="inline-flex shrink-0 text-gray-400 hover:text-[#006BB9] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] rounded-full"
      >
        <HelpCircle size={14} aria-hidden="true" />
      </button>
      {abierto && (
        <span
          id={id}
          role="tooltip"
          className={`absolute ${alineaDerecha ? 'right-0' : 'left-0'} top-full z-50 mt-1 w-64 max-w-[80vw] rounded-md border border-gray-200 bg-white p-2.5 text-left text-xs leading-snug text-gray-700 shadow-lg`}
        >
          <span className="mb-0.5 block font-bold text-[#25306B]">{entrada.termino}</span>
          {entrada.definicion}
        </span>
      )}
    </span>
  );
}
