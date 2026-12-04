import { Copy } from 'lucide-react';
import type { Domicilio } from '../utils/domicilio';
import SelectComuna from './SelectComuna';

interface Props {
  titulo: string;
  value: Domicilio;
  onChange: (d: Domicilio) => void;
  /** Si se entrega, muestra el botón para copiar el domicilio del alumno. */
  onCopiar?: () => void;
  textoCopiar?: string;
  /** Prefijo para los id de los campos (accesibilidad). */
  idBase?: string;
}

const inp = 'w-full border border-gray-300 rounded-lg p-2.5 text-sm outline-none focus:ring-2 focus:ring-blue-500 bg-white';
const lbl = 'block text-xs font-bold text-gray-700 mb-1';

/** Domicilio desglosado (georreferenciable): calle, número y comuna obligatorios; sector/cerro opcional. */
export default function CampoDomicilio({ titulo, value, onChange, onCopiar, textoCopiar = 'Copiar domicilio del alumno', idBase = 'dom' }: Props) {
  const set = (campo: keyof Domicilio, v: string) => onChange({ ...value, [campo]: v });
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-xs font-black text-gray-700 uppercase tracking-wide">{titulo} <span className="text-red-500">*</span></h4>
        {onCopiar && (
          <button type="button" onClick={onCopiar} className="flex items-center gap-1 text-xs font-bold text-blue-600 hover:text-blue-800">
            <Copy size={14} aria-hidden="true" /> {textoCopiar}
          </button>
        )}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div>
          <label htmlFor={`${idBase}-calle`} className={lbl}>Calle <span className="text-red-500">*</span></label>
          <input id={`${idBase}-calle`} required className={inp} value={value.calle} onChange={(e) => set('calle', e.target.value)} placeholder="Ej: Av. Argentina" />
        </div>
        <div>
          <label htmlFor={`${idBase}-numero`} className={lbl}>Número <span className="text-red-500">*</span></label>
          <input id={`${idBase}-numero`} required className={inp} value={value.numero} onChange={(e) => set('numero', e.target.value)} placeholder="Ej: 123 (o S/N)" />
        </div>
        <div>
          <label htmlFor={`${idBase}-sector`} className={lbl}>Sector / Cerro</label>
          <input id={`${idBase}-sector`} className={inp} value={value.sector} onChange={(e) => set('sector', e.target.value)} placeholder="Ej: Cerro Alegre" />
        </div>
        <div>
          <label htmlFor={`${idBase}-comuna`} className={lbl}>Comuna <span className="text-red-500">*</span></label>
          <SelectComuna id={`${idBase}-comuna`} required className={inp} value={value.comuna} onChange={(c) => set('comuna', c)} />
        </div>
      </div>
    </div>
  );
}
