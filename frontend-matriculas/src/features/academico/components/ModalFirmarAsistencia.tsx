import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ShieldCheck, X } from 'lucide-react';
import type { ResultadoFirma, ViaFirma } from '../hooks/useAsistenciaDia';

interface Props {
  abierto: boolean;
  guardando: boolean;
  /** Error del último intento (el servidor ya redacta el mensaje). */
  error: string;
  /** Bloqueo por intentos (429), si aplica. */
  bloqueado: boolean;
  /** Mineduc no respondió: se habilita el respaldo si está enrolado. */
  mineducCaido: { respaldoDisponible: boolean } | null;
  tieneRun: boolean;
  onCerrar: () => void;
  onFirmar: (via: ViaFirma, codigo: string) => Promise<ResultadoFirma>;
}

/** Pide el código de 6 dígitos. El código vive solo en este estado local y se borra al cerrar o tras cada intento. */
export default function ModalFirmarAsistencia({ abierto, guardando, error, bloqueado, mineducCaido, tieneRun, onCerrar, onFirmar }: Props) {
  const [via, setVia] = useState<ViaFirma>('mineduc');
  const [codigo, setCodigo] = useState('');

  useEffect(() => { if (!abierto) { setCodigo(''); setVia('mineduc'); } }, [abierto]);
  useEffect(() => { if (mineducCaido?.respaldoDisponible) setVia('totp_rgm'); }, [mineducCaido]);

  if (!abierto) return null;

  const valido = /^\d{6}$/.test(codigo);
  const enviar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!valido || guardando) return;
    const c = codigo;
    setCodigo('');
    await onFirmar(via, c);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-labelledby="titulo-firma">
      <form onSubmit={enviar} autoComplete="off" className="bg-white rounded-xl shadow-xl w-full max-w-md p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-6 h-6 text-blue-900" />
            <h2 id="titulo-firma" className="text-lg font-bold text-blue-900">Firmar y guardar asistencia</h2>
          </div>
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="text-gray-400 hover:text-gray-600"><X className="w-5 h-5" /></button>
        </div>

        {!tieneRun && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-sm px-3 py-2">
            Primero registre su RUN en <Link to="/academico/mi-firma" className="underline font-medium">Mi firma</Link>.
          </div>
        )}

        <fieldset className="space-y-2">
          <legend className="text-sm text-gray-600 mb-1">Origen del código</legend>
          <label className="flex items-start gap-2 text-sm">
            <input type="radio" name="via" checked={via === 'mineduc'} onChange={() => setVia('mineduc')} className="mt-1" />
            <span><span className="font-medium">Verificador Mineduc</span><br />
              <span className="text-gray-500">Código de 6 dígitos de su inscripción en el verificador OTP del Mineduc.</span></span>
          </label>
          <label className="flex items-start gap-2 text-sm">
            <input type="radio" name="via" checked={via === 'totp_rgm'} onChange={() => setVia('totp_rgm')} className="mt-1" />
            <span><span className="font-medium">Código RGM (respaldo)</span><br />
              <span className="text-gray-500">Solo si Mineduc no responde. Requiere haber activado el respaldo en Mi firma. La firma queda provisoria hasta que la ratifique con un código de Mineduc.</span></span>
          </label>
        </fieldset>

        {mineducCaido && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-sm px-3 py-2">
            {mineducCaido.respaldoDisponible
              ? 'El verificador de Mineduc no responde. Puede firmar con el código RGM de respaldo.'
              : <>El verificador de Mineduc no responde y no tiene el respaldo activo. Actívelo en <Link to="/academico/mi-firma" className="underline font-medium">Mi firma</Link> o guarde sin firmar si el sistema lo permite.</>}
          </div>
        )}

        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Código de 6 dígitos
          <input type="text" inputMode="numeric" autoComplete="off" autoCorrect="off" spellCheck={false}
            maxLength={6} pattern="\d{6}" value={codigo} autoFocus
            onChange={(e) => setCodigo(e.target.value.replace(/\D/g, '').slice(0, 6))}
            className="border border-gray-300 rounded-lg px-3 py-2 text-lg tracking-[0.4em] text-center tabular-nums" />
        </label>

        {error && (
          <div className={`rounded-lg border text-sm px-3 py-2 ${bloqueado ? 'border-amber-300 bg-amber-50 text-amber-900' : 'border-red-200 bg-red-50 text-red-700'}`}>{error}</div>
        )}

        <div className="flex justify-end gap-2">
          <button type="button" onClick={onCerrar} className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50">Cancelar</button>
          <button type="submit" disabled={!valido || guardando || !tieneRun || bloqueado}
            className="px-4 py-2 text-sm rounded-lg bg-blue-900 text-white hover:bg-blue-800 disabled:opacity-50">
            {guardando ? 'Firmando…' : 'Firmar y guardar'}
          </button>
        </div>
      </form>
    </div>
  );
}
