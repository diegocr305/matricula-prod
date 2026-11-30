import { useState } from 'react';
import { AYUDA_TELEFONO, advertenciaTelefono, formatearTelefono, normalizarTelefono, validarTelefono, type TipoTelefono } from '../utils/telefono';

interface Props {
  /** Valor limpio: hasta 9 dígitos, sin prefijo ni espacios. */
  value: string;
  onChange: (digitos: string) => void;
  tipo?: TipoTelefono;
  id?: string;
  required?: boolean;
  disabled?: boolean;
  /** Muestra el error aunque el campo aún no se haya tocado (p. ej. al intentar avanzar). */
  mostrarErrores?: boolean;
}

/** Campo de teléfono chileno: prefijo +56 visual, máscara, pegado con +56 y mensajes de validación. */
export default function InputTelefono({ value, onChange, tipo = 'movil', id, required, disabled, mostrarErrores }: Props) {
  const [tocado, setTocado] = useState(false);
  const hayValor = value.length > 0;
  const error = (tocado || mostrarErrores || value.length >= 9) && (hayValor || required) ? validarTelefono(value, tipo) : '';
  const aviso = !error ? advertenciaTelefono(value) : '';
  const idMsg = id ? `${id}-msg` : undefined;
  const color = error ? 'border-red-400 focus-within:ring-red-400' : 'border-gray-300 focus-within:ring-blue-500';

  return (
    <div>
      <div className={`flex items-center border rounded-lg bg-white focus-within:ring-2 ${color}`}>
        <span className="px-3 text-sm font-semibold text-gray-500 border-r border-gray-200 select-none">+56</span>
        <input
          id={id} type="tel" inputMode="numeric" autoComplete="tel-national"
          required={required} disabled={disabled} maxLength={16}
          value={formatearTelefono(value)}
          placeholder={tipo === 'fijo' ? '32 234 5678' : '9 8765 4321'}
          onChange={(e) => onChange(normalizarTelefono(e.target.value))}
          onBlur={() => setTocado(true)}
          aria-invalid={!!error} aria-describedby={idMsg}
          className="flex-1 min-w-0 bg-transparent p-2.5 text-sm outline-none"
        />
      </div>
      <div id={idMsg} aria-live="polite">
        {error && <p className="mt-1 text-xs font-medium text-red-600">{error}</p>}
        {aviso && <p className="mt-1 text-xs font-medium text-amber-700">{aviso}</p>}
        {!error && !aviso && <p className="mt-1 text-xs text-gray-500">{AYUDA_TELEFONO}</p>}
      </div>
    </div>
  );
}
