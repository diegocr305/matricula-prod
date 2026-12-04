import { useState } from 'react';
import type { SelectHTMLAttributes } from 'react';
import { COMUNAS_PRIORITARIAS, COMUNAS_REGION, comunaCanonica } from '../config/comunas';

interface SelectComunaProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, 'children' | 'value' | 'onChange'> {
  value: string | null | undefined;
  /** Recibe el valor de la comuna ('' si no hay selección). */
  onChange: (comuna: string) => void;
  /** Clase del input de texto de «Otra comuna» (por defecto la del select). */
  claseInput?: string;
}

const OTRA = '__otra__';

/**
 * Selector de comuna compartido (domicilio de alumno, titular y suplente).
 * - Parte vacío: nunca se preselecciona ni se infiere Valparaíso.
 * - «Otra comuna…» muestra un campo de texto libre.
 * - Un valor histórico fuera del catálogo se muestra tal cual como opción adicional y no se reescribe.
 */
export default function SelectComuna({ value, onChange, claseInput, className, id, ...rest }: SelectComunaProps) {
  const actual = value == null ? '' : String(value);
  const canonica = comunaCanonica(actual);
  const [otra, setOtra] = useState(false);
  const esHistorico = actual.trim() !== '' && canonica === null && !otra;
  const seleccion = otra ? OTRA : canonica ?? (esHistorico ? actual : '');

  return (
    <div className="space-y-2">
      <select
        id={id}
        {...rest}
        className={className}
        value={seleccion}
        onChange={(e) => {
          const v = e.target.value;
          if (v === OTRA) { setOtra(true); onChange(''); return; }
          setOtra(false);
          onChange(v);
        }}
      >
        <option value="">Seleccione comuna</option>
        {esHistorico && <option value={actual}>{actual.trim()}</option>}
        <optgroup label="Territorio cercano">
          {COMUNAS_PRIORITARIAS.map((c) => <option key={c} value={c}>{c}</option>)}
        </optgroup>
        <optgroup label="Región de Valparaíso">
          {COMUNAS_REGION.map((c) => <option key={c} value={c}>{c}</option>)}
        </optgroup>
        <option value={OTRA}>Otra comuna…</option>
      </select>
      {otra && (
        <input
          type="text"
          aria-label="Escriba la comuna"
          className={claseInput ?? className}
          value={actual}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Escriba la comuna"
          autoFocus
          required={rest.required}
        />
      )}
    </div>
  );
}
