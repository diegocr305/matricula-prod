import React, { useEffect } from 'react';
import { X } from 'lucide-react';

export const CLASE_INPUT =
  'w-full h-9 px-3 rounded-md border border-gray-300 bg-white text-sm text-gray-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] disabled:bg-gray-100 disabled:text-gray-500';
export const CLASE_PRIMARIO =
  'inline-flex items-center justify-center gap-1.5 h-9 px-4 rounded-md bg-[#006BB9] hover:bg-[#25306B] text-white text-sm font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] focus-visible:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed';
export const CLASE_SECUNDARIO =
  'inline-flex items-center justify-center gap-1.5 h-9 px-4 rounded-md border border-gray-300 bg-white hover:bg-gray-50 text-[#25306B] text-sm font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] disabled:opacity-50 disabled:cursor-not-allowed';
export const CLASE_PELIGRO =
  'inline-flex items-center justify-center gap-1.5 h-9 px-4 rounded-md bg-[#FF1D3D] hover:bg-red-700 text-white text-sm font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#FF1D3D] focus-visible:ring-offset-2 disabled:opacity-50';

interface ModalBaseProps {
  titulo: string;
  onCerrar: () => void;
  children: React.ReactNode;
  pie?: React.ReactNode;
  ancho?: string;
}

/** Contenedor de diálogo accesible (role="dialog"), se cierra con Escape. */
export default function ModalBase({ titulo, onCerrar, children, pie, ancho = 'max-w-xl' }: ModalBaseProps) {
  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar(); };
    document.addEventListener('keydown', alTeclear);
    return () => document.removeEventListener('keydown', alTeclear);
  }, [onCerrar]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40" role="presentation">
      <div role="dialog" aria-modal="true" aria-label={titulo} className={`bg-white rounded-lg shadow-xl w-full ${ancho} max-h-[90vh] flex flex-col`}>
        <div className="flex items-center justify-between px-5 py-3 border-b border-gray-200">
          <h2 className="text-base font-bold text-[#25306B]">{titulo}</h2>
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="p-1.5 rounded text-gray-500 hover:bg-gray-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]">
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        <div className="px-5 py-4 overflow-auto space-y-4">{children}</div>
        {pie && <div className="px-5 py-3 border-t border-gray-200 flex justify-end gap-2">{pie}</div>}
      </div>
    </div>
  );
}
