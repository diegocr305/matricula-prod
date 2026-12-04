import { useState } from 'react';
import { AlertTriangle, Loader2 } from 'lucide-react';
import ModalBase, { CLASE_PELIGRO, CLASE_SECUNDARIO } from '../usuarios/components/ModalBase';
import { llamarApi } from '../usuarios/api';

interface Props {
  idMatricula: number | null;
  estudiante?: string;
  onCerrar: () => void;
  onListo: () => void;
}

/** Marca «No renueva (motivo SAE)» una pre-matrícula de un alumno que figura «se va» en la lista SAE. No borra nada. */
export default function ModalNoRenuevaSae({ idMatricula, estudiante, onCerrar, onListo }: Props) {
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  if (idMatricula == null) return null;

  const confirmar = async () => {
    setEnviando(true);
    setError('');
    try {
      await llamarApi(`/sae/matricula/${idMatricula}/no-renueva`, { metodo: 'POST' });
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
      <button type="button" onClick={confirmar} disabled={enviando} className={CLASE_PELIGRO}>
        {enviando && <Loader2 size={14} className="animate-spin" aria-hidden="true" />} Marcar como No renueva
      </button>
    </>
  );

  return (
    <ModalBase titulo="No renueva (SAE)" onCerrar={onCerrar} pie={pie}>
      {estudiante && <p className="text-sm font-medium text-gray-700">{estudiante}</p>}
      <div className="flex gap-2 border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
        <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
        <p>
          La lista del SAE indica que este alumno se va del establecimiento. La pre-matrícula quedará como «No renueva» con la
          nota «[No renueva - SAE]». No se borra nada ni se cambia el estado de la matrícula.
        </p>
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </ModalBase>
  );
}
