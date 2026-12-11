import { useState } from 'react';
import { AlertTriangle, Loader2 } from 'lucide-react';
import ModalBase, { CLASE_INPUT, CLASE_PELIGRO, CLASE_SECUNDARIO } from '../usuarios/components/ModalBase';
import { llamarApi } from '../usuarios/api';

interface Props {
  idMatricula: number | null;
  estudiante?: string;
  onCerrar: () => void;
  onListo: () => void;
}

const MIN = 10;
const MAX = 500;

/** «No renueva» general: pre-matrícula «Por renovar» o «Pendiente firma» que no volverá. Motivo obligatorio. No borra nada y libera el cupo. */
export default function ModalNoRenueva({ idMatricula, estudiante, onCerrar, onListo }: Props) {
  const [motivo, setMotivo] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  if (idMatricula == null) return null;
  const largo = motivo.trim().length;
  const valido = largo >= MIN && largo <= MAX;
  const confirmar = async () => {
    setEnviando(true);
    setError('');
    try {
      await llamarApi(`/matriculas/${idMatricula}/no-renueva`, { metodo: 'POST', cuerpo: { motivo: motivo.trim() } });
      onListo();
      onCerrar();
    } catch (e: any) {
      setError(e.message || 'No se pudo completar la operación.');
    } finally {
      setEnviando(false);
    }
  };
  const pie = (
    <>
      <button type="button" onClick={onCerrar} className={CLASE_SECUNDARIO}>Cancelar</button>
      <button type="button" onClick={confirmar} disabled={enviando || !valido} className={CLASE_PELIGRO}>
        {enviando && <Loader2 size={14} className="animate-spin" aria-hidden="true" />} Marcar como No renueva
      </button>
    </>
  );
  return (
    <ModalBase titulo="No renueva" onCerrar={onCerrar} pie={pie}>
      {estudiante && <p className="text-sm font-medium text-gray-700">{estudiante}</p>}
      <div className="flex gap-2 border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
        <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
        <p>
          La pre-matrícula quedará como «No renueva» y dejará de contar como «por confirmar»: libera el cupo del curso. No se borra nada
          ni se cambia el estado de la matrícula. El motivo queda en las observaciones y en la auditoría.
        </p>
      </div>
      <label htmlFor="motivo-no-renueva" className="block text-sm font-medium text-gray-700">Motivo (obligatorio, {MIN} a {MAX} caracteres)</label>
      <textarea id="motivo-no-renueva" value={motivo} onChange={(e) => setMotivo(e.target.value)} rows={3} maxLength={MAX}
        className={`${CLASE_INPUT} h-auto py-2`} placeholder="Ej.: La familia informó que el alumno se traslada a otra comuna." />
      <p className="text-xs text-gray-500">{largo}/{MAX}</p>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </ModalBase>
  );
}