import { useState } from 'react';
import { AlertTriangle, Loader2, X } from 'lucide-react';
import { API_BASE_URL } from '../config/api';

const MOTIVO_MIN = 10;
const MOTIVO_MAX = 500;

interface Props {
  abierto: boolean;
  onCerrar: () => void;
  idMatricula: number | null;
  estudiante?: string;
  /** true = el Director/a o TI anula; false = Matriculador/Profesor jefe solicitan. */
  directo: boolean;
  onListo: () => void;
}

/** Anulación (o solicitud de anulación) de una matrícula por error de registro. Nada se borra. */
export default function ModalAnularMatricula({ abierto, onCerrar, idMatricula, estudiante, directo, onListo }: Props) {
  const [motivo, setMotivo] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  if (!abierto || idMatricula == null) return null;
  const valido = motivo.trim().length >= MOTIVO_MIN;

  const enviar = async () => {
    setEnviando(true);
    setError('');
    try {
      const token = localStorage.getItem('token');
      const ruta = directo ? `matricula/${idMatricula}` : `matricula/${idMatricula}/solicitar`;
      const resp = await fetch(`${API_BASE_URL}/anulaciones/${ruta}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ motivo: motivo.trim() }),
      });
      if (!resp.ok) {
        const d = await resp.json().catch(() => ({}));
        throw new Error(typeof d.detail === 'string' ? d.detail : 'No se pudo completar la operación.');
      }
      setMotivo('');
      onListo();
      onCerrar();
    } catch (e: any) {
      setError(e.message || 'Error de conexión.');
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true" aria-labelledby="titulo-anular">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-6 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <h2 id="titulo-anular" className="text-lg font-bold text-[#25306B]">
            {directo ? 'Anular matrícula' : 'Solicitar anulación de matrícula'}
          </h2>
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="text-gray-400 hover:text-gray-700"><X size={20} /></button>
        </div>
        {estudiante && <p className="text-sm text-gray-700 font-medium">{estudiante}</p>}
        <div className="flex gap-2 p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
          <AlertTriangle size={16} className="shrink-0 mt-0.5" aria-hidden="true" />
          <p>
            Use esta opción solo ante un error de registro. No se borra nada: la matrícula queda como «Anulada» con su motivo y
            la auditoría. El número correlativo no se reutiliza y no se revierten retiros ni promociones que esta matrícula haya
            provocado en otros registros. Se avisará a quien la registró.
            {!directo && ' El Director/a deberá aprobar la solicitud.'}
          </p>
        </div>
        <div>
          <label htmlFor="motivo-anulacion" className="block text-xs font-bold text-gray-700 uppercase mb-1">Motivo (obligatorio)</label>
          <textarea
            id="motivo-anulacion"
            value={motivo}
            maxLength={MOTIVO_MAX}
            onChange={(e) => setMotivo(e.target.value)}
            rows={4}
            className="w-full border border-gray-300 rounded-lg p-2 text-sm outline-none focus:ring-2 focus:ring-[#006BB9]"
            placeholder="Explique el error de registro (mínimo 10 caracteres)"
          />
          <p className="text-[11px] text-gray-500 mt-1">{motivo.trim().length}/{MOTIVO_MAX} · mínimo {MOTIVO_MIN}</p>
        </div>
        {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onCerrar} className="h-9 px-4 rounded-md border border-gray-300 text-sm text-gray-700 hover:bg-gray-50">Cancelar</button>
          <button
            type="button"
            onClick={enviar}
            disabled={!valido || enviando}
            className="inline-flex items-center gap-2 h-9 px-4 rounded-md bg-red-600 hover:bg-red-700 text-white text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {enviando && <Loader2 size={14} className="animate-spin" aria-hidden="true" />}
            {directo ? 'Anular matrícula' : 'Enviar solicitud'}
          </button>
        </div>
      </div>
    </div>
  );
}