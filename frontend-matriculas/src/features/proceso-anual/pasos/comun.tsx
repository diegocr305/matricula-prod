import type { ReactNode } from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import type { EstadoProcesoColegio, ItemChecklist } from '../hooks/useProcesoAnual';
import type { ClavePaso } from '../hooks/useAsistentePaso';

/** Props comunes de las pantallas de cada paso del asistente. */
export interface PropsPaso {
  colegio: string;
  estado: EstadoProcesoColegio;
  /** Vuelve a pedir estado y proyeccion al servidor tras una accion. */
  onCambio: () => void;
  irA: (paso: ClavePaso) => void;
  anterior: () => void;
  siguiente: () => void;
}

/** Insignia roja (pendiente obligatorio), ambar (pendiente opcional) o verde (completo). */
export function Insignia({ item }: { item?: ItemChecklist }) {
  if (!item) return null;
  if (item.ok) {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded-full border bg-green-50 text-green-800 border-green-200">
        <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" /> Completo
      </span>
    );
  }
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded-full border ${item.obligatorio ? 'bg-red-50 text-red-800 border-red-200' : 'bg-yellow-50 text-yellow-800 border-yellow-200'}`}>
      <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" /> {item.obligatorio ? 'Pendiente' : 'Pendiente (opcional)'}
    </span>
  );
}

/** Recuadro "Que falta" con el conteo y la lista de cursos pendientes. */
export function QueFalta({ item }: { item?: ItemChecklist }) {
  if (!item) return null;
  if (item.ok) {
    return <p className="text-sm text-green-800 bg-green-50 border border-green-200 rounded-lg p-3">{item.detalle}</p>;
  }
  return (
    <div role="status" className={`rounded-lg border p-3 space-y-2 ${item.obligatorio ? 'bg-amber-50 border-amber-300' : 'bg-gray-50 border-gray-200'}`}>
      <p className="text-sm font-semibold text-gray-900">
        Qué falta{item.cantidad > 0 && <span className="ml-2 text-xs font-bold bg-red-600 text-white rounded-full px-2 py-0.5">{item.cantidad}</span>}
      </p>
      <p className="text-sm text-gray-800">{item.detalle}</p>
      {item.pendientes.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label="Cursos pendientes">
          {item.pendientes.slice(0, 40).map((c) => (
            <li key={c} className="text-xs bg-white border border-amber-300 text-amber-900 rounded-full px-2 py-0.5">{c}</li>
          ))}
          {item.pendientes.length > 40 && <li className="text-xs text-gray-600">y {item.pendientes.length - 40} más</li>}
        </ul>
      )}
    </div>
  );
}

interface EncabezadoProps { numero: number; titulo: string; item?: ItemChecklist; children: ReactNode }

/** Titulo del paso con su insignia y las instrucciones en lenguaje simple. */
export function EncabezadoPaso({ numero, titulo, item, children }: EncabezadoProps) {
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-bold text-blue-900">Paso {numero}: {titulo}</h2>
        <Insignia item={item} />
      </div>
      <div className="text-sm text-gray-700 space-y-1">{children}</div>
    </div>
  );
}

interface PieProps {
  anterior?: () => void;
  siguiente?: () => void;
  textoSiguiente?: string;
  /** Texto de ayuda a la derecha, por ejemplo "Este paso es opcional". */
  nota?: ReactNode;
}

/** Botones Volver / Siguiente de cada paso (la navegacion nunca esta bloqueada). */
export function PiePaso({ anterior, siguiente, textoSiguiente = 'Siguiente', nota }: PieProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
      <button type="button" className="px-4 py-2 rounded-lg text-sm border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-40" disabled={!anterior} onClick={anterior}>
        Volver
      </button>
      {nota && <span className="text-xs text-gray-500">{nota}</span>}
      {siguiente && (
        <button type="button" className="px-4 py-2 rounded-lg text-sm font-semibold bg-blue-900 text-white hover:bg-blue-800" onClick={siguiente}>
          {textoSiguiente}
        </button>
      )}
    </div>
  );
}
