import AyudaTermino from '../../../../components/AyudaTermino';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ShieldCheck, X } from 'lucide-react';

export type ViaFirma = 'mineduc' | 'totp_rgm';

interface Props {
  abierto: boolean;
  firmando: boolean;
  folio: string | null;
  /** Mensaje del ultimo intento (el servidor lo redacta). Un codigo incorrecto llega como 422 y el modal sigue abierto. */
  error: string;
  bloqueado: boolean;
  /** Mineduc no respondio: el respaldo solo se ofrece si el servidor lo permite. */
  mineducCaido: { respaldoDisponible: boolean } | null;
  tieneRun: boolean;
  onCerrar: () => void;
  onFirmar: (via: ViaFirma, codigo: string) => Promise<void>;
}

/** Pide el codigo OTP de 6 digitos. Vive solo en estado local y se borra tras cada intento y al cerrar. */
export default function ModalFirmarDocumento({ abierto, firmando, folio, error, bloqueado, mineducCaido, tieneRun, onCerrar, onFirmar }: Props) {
  const [via, setVia] = useState<ViaFirma>('mineduc');
  const [codigo, setCodigo] = useState('');
  const respaldo = !!mineducCaido?.respaldoDisponible;

  useEffect(() => { if (!abierto) { setCodigo(''); setVia('mineduc'); } }, [abierto]);
  useEffect(() => { setVia(respaldo ? 'totp_rgm' : 'mineduc'); }, [respaldo]);

  if (!abierto) return null;
  const valido = /^\d{6}$/.test(codigo);

  const enviar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!valido || firmando) return;
    const c = codigo;
    setCodigo('');
    await onFirmar(via, c);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-labelledby="titulo-firma-doc">
      <form onSubmit={enviar} autoComplete="off" className="bg-white rounded-xl shadow-xl w-full max-w-md p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-6 h-6 text-blue-900" />
            <h2 id="titulo-firma-doc" className="text-lg font-bold text-blue-900">Firmar documento</h2>
          </div>
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="text-gray-400 hover:text-gray-600"><X className="w-5 h-5" /></button>
        </div>
        {folio && <p className="text-sm text-gray-600">Folio <span className="font-mono">{folio}</span> <AyudaTermino termino="correlativo_folio" />. Firma electrónica simple <AyudaTermino termino="firma_simple" />.</p>}

        {!tieneRun && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-sm px-3 py-2">
            Primero registre su RUN en <Link to="/academico/mi-firma" className="underline font-medium">Mi firma</Link>.
          </div>
        )}

        {mineducCaido && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-sm px-3 py-2">
            {respaldo
              ? 'El verificador de Mineduc no responde. Puede firmar con el código RGM de respaldo; la firma queda provisoria.'
              : <>El verificador de Mineduc no responde. Los documentos se firman solo con ese código: intente de nuevo más tarde.</>}
          </div>
        )}

        {respaldo && (
          <fieldset className="space-y-2">
            <legend className="text-sm text-gray-600 mb-1">Origen del código</legend>
            <label className="flex items-start gap-2 text-sm">
              <input type="radio" name="via-doc" checked={via === 'mineduc'} onChange={() => setVia('mineduc')} className="mt-1" />
              <span className="font-medium">Verificador Mineduc</span>
            </label>
            <label className="flex items-start gap-2 text-sm">
              <input type="radio" name="via-doc" checked={via === 'totp_rgm'} onChange={() => setVia('totp_rgm')} className="mt-1" />
              <span className="font-medium">Código RGM (respaldo)</span>
            </label>
          </fieldset>
        )}

        <label className="text-sm text-gray-600 flex flex-col gap-1">
          {via === 'totp_rgm' ? 'Código de respaldo RGM de 6 dígitos' : 'Código de 6 dígitos del verificador OTP del Mineduc'} <AyudaTermino termino="otp_mineduc" />
          <input type="text" inputMode="numeric" autoComplete="off" autoCorrect="off" spellCheck={false}
            maxLength={6} pattern="\d{6}" value={codigo} autoFocus
            onChange={(e) => setCodigo(e.target.value.replace(/\D/g, '').slice(0, 6))}
            className="border border-gray-300 rounded-lg px-3 py-2 text-lg tracking-[0.4em] text-center tabular-nums" />
        </label>

        {error && (
          <div role="alert" className={`rounded-lg border text-sm px-3 py-2 ${bloqueado ? 'border-amber-300 bg-amber-50 text-amber-900' : 'border-red-200 bg-red-50 text-red-700'}`}>{error}</div>
        )}

        <div className="flex justify-end gap-2">
          <button type="button" onClick={onCerrar} className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50">Cancelar</button>
          <button type="submit" disabled={!valido || firmando || !tieneRun || bloqueado}
            className="px-4 py-2 text-sm rounded-lg bg-blue-900 text-white hover:bg-blue-800 disabled:opacity-50">
            {firmando ? 'Firmando…' : 'Firmar'}
          </button>
        </div>
      </form>
    </div>
  );
}
