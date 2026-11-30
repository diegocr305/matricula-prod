import React from 'react';

export type TonoBadge = 'exito' | 'aviso' | 'info' | 'neutro' | 'peligro' | 'morado';

interface BadgeProps {
  tono: TonoBadge;
  children: React.ReactNode;
  titulo?: string;
  className?: string;
}

// Clases por tono (colores del Kit Digital + estados ya usados en el sistema)
const TONOS: Record<TonoBadge, { caja: string; punto: string }> = {
  exito: { caja: 'bg-emerald-50 text-emerald-800 border-emerald-300', punto: 'bg-emerald-500' },
  aviso: { caja: 'bg-amber-50 text-amber-800 border-amber-300', punto: 'bg-amber-500' },
  info: { caja: 'bg-blue-50 text-[#006BB9] border-blue-300', punto: 'bg-[#006BB9]' },
  neutro: { caja: 'bg-gray-100 text-gray-700 border-gray-300', punto: 'bg-gray-400' },
  peligro: { caja: 'bg-red-50 text-red-700 border-red-200', punto: 'bg-[#FF1D3D]' },
  morado: { caja: 'bg-purple-50 text-purple-800 border-purple-300', punto: 'bg-purple-500' },
};

/** Etiqueta de estado compacta (punto + texto). */
export default function Badge({ tono, children, titulo, className = '' }: BadgeProps) {
  const t = TONOS[tono];
  return (
    <span
      title={titulo}
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-bold border whitespace-nowrap ${t.caja} ${className}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${t.punto}`} aria-hidden="true"></span>
      {children}
    </span>
  );
}
