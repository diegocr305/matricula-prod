import { useState } from 'react';
import { formatearRun, mensajeRun, validarRun, esIpe } from '../utils/rut';

interface Props {
  value: string;
  onChange: (valor: string) => void;
  id?: string;
  required?: boolean;
  placeholder?: string;
  /** Texto para el mensaje de error: "El RUN del estudiante no es válido…". */
  etiqueta?: string;
  className?: string;
  disabled?: boolean;
  maxLength?: number;
}

const BASE = 'w-full border rounded-lg p-2.5 text-sm font-mono outline-none focus:ring-2';

/** Campo de RUN/IPE con validación en vivo. Entrega el valor ya formateado ('12345678-5' o IPE sin guion). */
export default function InputRun({ value, onChange, id, required, placeholder = 'Ej: 12345678-5', etiqueta = 'RUN', className, disabled, maxLength = 15 }: Props) {
  const [tocado, setTocado] = useState(false);
  const completo = value.replace(/[^0-9kK]/g, '').length >= 8;
  const error = tocado || completo ? mensajeRun(value, etiqueta) : '';
  const ok = !!value.trim() && validarRun(value);
  const idMsg = id ? `${id}-msg` : undefined;
  const color = error ? 'border-red-400 focus:ring-red-400' : ok ? 'border-green-400 focus:ring-green-500' : 'border-gray-300 focus:ring-blue-500';

  return (
    <div>
      <input
        id={id} type="text" required={required} disabled={disabled} maxLength={maxLength}
        value={value} placeholder={placeholder} autoComplete="off"
        onChange={(e) => onChange(formatearRun(e.target.value))}
        onBlur={() => setTocado(true)}
        aria-invalid={!!error} aria-describedby={idMsg}
        className={className || `${BASE} ${color}`}
      />
      <div id={idMsg} aria-live="polite">
        {error && <p className="mt-1 text-xs font-medium text-red-600">{error}</p>}
        {!error && ok && <p className="mt-1 text-xs font-medium text-green-700">✓ {esIpe(value) ? 'IPE válido' : 'RUN válido'}</p>}
      </div>
    </div>
  );
}
