import { useEffect, useRef, useState } from 'react';
import { ChevronDown, Check } from 'lucide-react';

export const NIVELES = [
  { clave: 'parvularia', nombre: 'Educación Parvularia' },
  { clave: 'basica', nombre: 'Enseñanza Básica' },
  { clave: 'media', nombre: 'Enseñanza Media (jóvenes)' },
  { clave: 'adultos', nombre: 'Educación de Adultos' },
  { clave: 'especial', nombre: 'Educación Especial' },
];

interface Props {
  seleccionados: string[];
  onChange: (claves: string[]) => void;
}

// Selector múltiple de niveles: permite contar todo o excluir niveles (ej. todo menos adultos y especial).
export default function NivelFiltro({ seleccionados, onChange }: Props) {
  const [abierto, setAbierto] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const cerrar = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setAbierto(false);
    };
    document.addEventListener('mousedown', cerrar);
    return () => document.removeEventListener('mousedown', cerrar);
  }, []);

  const todos = seleccionados.length === NIVELES.length;
  const alternar = (clave: string) => {
    if (seleccionados.includes(clave)) {
      if (seleccionados.length === 1) return; // siempre al menos un nivel
      onChange(seleccionados.filter(c => c !== clave));
    } else {
      onChange(NIVELES.map(n => n.clave).filter(c => c === clave || seleccionados.includes(c)));
    }
  };
  const resumen = todos
    ? 'Todos los niveles'
    : seleccionados.length === 1
      ? NIVELES.find(n => n.clave === seleccionados[0])?.nombre
      : `${seleccionados.length} de ${NIVELES.length} niveles`;
  const sinAdultosNiEspecial = ['parvularia', 'basica', 'media'];

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setAbierto(!abierto)}
        className="bg-white px-4 py-2 rounded-md border border-gray-300 shadow-sm flex items-center gap-3 text-sm"
      >
        <span className="text-xs font-bold text-gray-500 uppercase tracking-wider">Niveles:</span>
        <span className="font-extrabold text-blue-900">{resumen}</span>
        <ChevronDown size={16} className="text-gray-500" />
      </button>
      {abierto && (
        <div className="absolute right-0 mt-2 w-72 bg-white border border-gray-200 rounded-lg shadow-lg z-30 p-2">
          <div className="flex gap-2 px-2 pb-2 mb-1 border-b border-gray-100 text-xs">
            <button type="button" onClick={() => onChange(NIVELES.map(n => n.clave))} className="text-blue-700 font-semibold hover:underline">Todos</button>
            <span className="text-gray-300">|</span>
            <button type="button" onClick={() => onChange(sinAdultosNiEspecial)} className="text-blue-700 font-semibold hover:underline">Sin adultos ni especial</button>
          </div>
          {NIVELES.map(n => {
            const activo = seleccionados.includes(n.clave);
            return (
              <label key={n.clave} className="flex items-center gap-3 px-2 py-2 rounded-md hover:bg-gray-50 cursor-pointer text-sm text-gray-800">
                <span className={`w-4 h-4 rounded border flex items-center justify-center ${activo ? 'bg-blue-700 border-blue-700' : 'border-gray-400 bg-white'}`}>
                  {activo && <Check size={12} className="text-white" />}
                </span>
                <input type="checkbox" className="sr-only" checked={activo} onChange={() => alternar(n.clave)} />
                {n.nombre}
              </label>
            );
          })}
        </div>
      )}
    </div>
  );
}
