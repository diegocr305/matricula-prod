import { useState } from 'react';
import { AlertTriangle, X } from 'lucide-react';
import { API_BASE_URL } from '../../../config/api';

interface Props {
  idMatricula: number;
  estudiante: string;
  onCerrar: () => void;
  onListo: () => void;
}

const MIN = 10;
const MAX = 500;

/** Formaliza un retiro «Pendiente de retiro» cuando el apoderado no responde la encuesta confidencial. */
export default function ModalFormalizarRetiro({ idMatricula, estudiante, onCerrar, onListo }: Props) {
  const [motivo, setMotivo] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const valido = motivo.trim().length >= MIN && motivo.trim().length <= MAX;

  const enviar = async () => {
    setEnviando(true);
    setError('');
    try {
      const r = await fetch(`${API_BASE_URL}/matriculas/${idMatricula}/formalizar-retiro`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${localStorage.getItem('token')}` },
        body: JSON.stringify({ motivo: motivo.trim() }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'No se pudo formalizar el retiro.');
      onListo();
      onCerrar();
    } catch (e: any) {
      setError(e.message || 'Error de conexión.');
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Formalizar retiro sin encuesta">
      <div className="bg-white shadow-2xl w-full max-w-md">
        <div className="flex items-start justify-between bg-[#25306B] p-5 text-white">
          <div>
            <h3 className="text-lg font-bold">Formalizar retiro sin encuesta</h3>
            <p className="mt-0.5 text-sm text-blue-200">{estudiante}</p>
          </div>
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="text-blue-200 hover:text-white"><X size={20} /></button>
        </div>
        <div className="space-y-4 p-6 text-sm text-gray-800">
          <p className="flex items-start gap-2 border border-amber-200 bg-amber-50 p-3 text-amber-900">
            <AlertTriangle size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
            <span>
              Use esto solo si el apoderado <strong>no responde</strong> la encuesta confidencial de retiro. La matrícula pasará a
              <strong> «Retirado»</strong>, liberará el cupo y quedará registrado quién lo formalizó y por qué.
            </span>
          </p>
          <label className="block">
            <span className="mb-1 block font-semibold">Motivo <span className="text-red-600">*</span></span>
            <textarea value={motivo} onChange={(e) => setMotivo(e.target.value)} rows={3} maxLength={MAX}
              placeholder="Ej: El apoderado informó el retiro por escrito y no respondió la encuesta pese a los recordatorios."
              className="w-full border border-gray-300 p-2 focus:border-[#006BB9] focus:outline-none focus:ring-2 focus:ring-[#006BB9]/30" />
            <span className="text-xs text-gray-500">Entre {MIN} y {MAX} caracteres ({motivo.trim().length} escritos).</span>
          </label>
          {error && <p role="alert" className="border border-red-200 bg-red-50 p-3 text-red-800">{error}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onCerrar} className="h-10 border border-gray-300 px-4 font-semibold">Cancelar</button>
            <button type="button" onClick={enviar} disabled={!valido || enviando}
              className="h-10 bg-red-600 px-4 font-semibold text-white hover:bg-red-700 disabled:opacity-50">
              {enviando ? 'Guardando…' : 'Formalizar retiro'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
