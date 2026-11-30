import { useId, useRef } from 'react';
import type { ClipboardEvent, KeyboardEvent } from 'react';

interface Props {
  valor: string; // solo dígitos, largo máximo = longitud
  onChange: (valor: string) => void;
  longitud?: number;
  etiqueta: string; // nombre accesible del grupo (ej. "Código de verificación")
  ayuda?: string;
  error?: string;
  oculto?: boolean; // muestra puntos en vez de dígitos (PIN)
  autoFocus?: boolean;
  disabled?: boolean;
  onCompleto?: (valor: string) => void; // se llama al completar todos los dígitos
  onReenviar?: () => void; // si existe, se muestra el enlace "Reenviar"
  textoReenviar?: string;
  reenviarDeshabilitado?: boolean;
  // Pie de modal del kit: texto "Cancelar" + botón primario "Continuar" (se muestra si hay alguna acción)
  onCancelar?: () => void;
  onContinuar?: () => void;
  textoContinuar?: string;
  continuarDeshabilitado?: boolean;
  className?: string;
}

// Campo de código de un solo uso del Kit Digital del Estado: casillas cuadradas de un dígito,
// teclado numérico, avance automático, retroceso, pegado del código completo y enlace "Reenviar".
export default function CodigoOtp({
  valor, onChange, longitud = 6, etiqueta, ayuda, error, oculto = false, autoFocus = false, disabled = false, onCompleto,
  onReenviar, textoReenviar = 'Reenviar', reenviarDeshabilitado = false,
  onCancelar, onContinuar, textoContinuar = 'Continuar', continuarDeshabilitado = false, className = '',
}: Props) {
  const idBase = useId();
  const casillas = useRef<Array<HTMLInputElement | null>>([]);
  const digitos = Array.from({ length: longitud }, (_, i) => valor[i] || '');

  const poner = (nuevo: string, foco: number) => {
    const limpio = nuevo.replace(/\D/g, '').slice(0, longitud);
    onChange(limpio);
    if (limpio.length === longitud && onCompleto) onCompleto(limpio);
    const destino = Math.min(foco, longitud - 1);
    requestAnimationFrame(() => casillas.current[destino]?.focus());
  };

  const escribir = (i: number, texto: string) => {
    let nums = texto.replace(/\D/g, '');
    // si la casilla ya tenía un dígito y se escribió otro encima, se descarta el anterior
    if (digitos[i] && nums.length > 1) nums = nums.replace(digitos[i], '');
    if (!nums) return;
    // varios dígitos de golpe (autocompletado del teléfono o del navegador) se reparten desde la casilla actual
    poner(valor.slice(0, i) + nums + valor.slice(i + 1), i + nums.length);
  };

  const teclas = (i: number, e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace') {
      e.preventDefault();
      if (digitos[i]) poner(valor.slice(0, i) + valor.slice(i + 1), i);
      else if (i > 0) poner(valor.slice(0, i - 1) + valor.slice(i), i - 1);
    } else if (e.key === 'ArrowLeft' && i > 0) { e.preventDefault(); casillas.current[i - 1]?.focus(); }
    else if (e.key === 'ArrowRight' && i < longitud - 1) { e.preventDefault(); casillas.current[i + 1]?.focus(); }
    else if (e.key === 'Enter' && onContinuar && !continuarDeshabilitado) { e.preventDefault(); onContinuar(); }
  };

  const pegar = (e: ClipboardEvent<HTMLInputElement>) => {
    const texto = e.clipboardData.getData('text').replace(/\D/g, '');
    if (!texto) return;
    e.preventDefault();
    poner(texto, texto.length);
  };

  const hayPie = !!(onCancelar || onContinuar);

  return (
    <div className={className}>
      <div role="group" aria-label={etiqueta} aria-describedby={ayuda ? `${idBase}-ayuda` : undefined} aria-invalid={!!error} className="flex justify-center gap-2">
        {digitos.map((d, i) => (
          <input
            key={i}
            ref={(el) => { casillas.current[i] = el; }}
            type={oculto ? 'password' : 'text'}
            inputMode="numeric" pattern="[0-9]*" autoComplete={i === 0 ? 'one-time-code' : 'off'} maxLength={longitud}
            autoFocus={autoFocus && i === 0}
            disabled={disabled}
            value={d}
            aria-label={`${etiqueta}, dígito ${i + 1} de ${longitud}`}
            onChange={(e) => escribir(i, e.target.value)}
            onKeyDown={(e) => teclas(i, e)}
            onPaste={pegar}
            onFocus={(e) => e.target.select()}
            className={`h-12 w-11 border bg-white text-center text-xl font-bold text-[#25306B] outline-none focus:border-[#0F69C4] focus:ring-2 focus:ring-[#0F69C4] disabled:bg-gray-100 sm:h-14 sm:w-12 ${error ? 'border-red-600' : 'border-gray-400'}`}
          />
        ))}
      </div>
      {ayuda && <p id={`${idBase}-ayuda`} className="mt-2 text-center text-xs text-gray-500">{ayuda}</p>}
      {error && <p role="alert" className="mt-2 text-center text-xs font-semibold text-red-700">{error}</p>}
      {onReenviar && (
        <p className="mt-3 text-center text-sm text-gray-600">
          ¿No recibiste el código?{' '}
          <button type="button" onClick={onReenviar} disabled={reenviarDeshabilitado}
            className="font-semibold text-[#0F69C4] underline hover:text-[#0B4F96] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0F69C4] disabled:text-gray-400 disabled:no-underline">
            {textoReenviar}
          </button>
        </p>
      )}
      {hayPie && (
        <div className="mt-6 flex items-center justify-end gap-4 border-t border-gray-200 pt-4">
          {onCancelar && (
            <button type="button" onClick={onCancelar} className="text-sm font-semibold text-[#0F69C4] hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0F69C4]">Cancelar</button>
          )}
          {onContinuar && (
            <button type="button" onClick={onContinuar} disabled={continuarDeshabilitado}
              className="bg-[#0F69C4] px-6 py-2.5 text-sm font-bold text-white hover:bg-[#0B4F96] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0F69C4] focus-visible:ring-offset-2 disabled:bg-gray-300">
              {textoContinuar}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
