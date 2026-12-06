import { useState } from 'react';
import { Link } from 'react-router-dom';
import { UserPlus } from 'lucide-react';
import ModalCargaSae from '../../sae/ModalCargaSae';
import { useAccionesProceso } from '../hooks/useProcesoAnual';
import { itemDelPaso } from '../hooks/useAsistentePaso';
import { EncabezadoPaso, PiePaso, QueFalta, type PropsPaso } from './comun';

/** Paso 2: cargar la lista de resultados del SAE o declarar que no aplica al colegio. */
export default function PasoSae({ colegio, estado, onCambio, anterior, siguiente }: PropsPaso) {
  const item = itemDelPaso(estado, 'sae');
  const acciones = useAccionesProceso(colegio);
  const [modal, setModal] = useState(false);
  const [mostrarNoAplica, setMostrarNoAplica] = useState(false);
  const [motivo, setMotivo] = useState('');
  return (
    <div className="space-y-4">
      <EncabezadoPaso numero={2} titulo="Lista SAE" item={item}>
        <p>El sistema usa la lista de resultados del SAE para saber qué alumnos nuevos llegan al colegio y calcular la demanda de cupos.</p>
        <p>Si el colegio no participa del SAE (por ejemplo, educación parvularia), declare que no aplica y explique el motivo.</p>
      </EncabezadoPaso>
      <QueFalta item={item} />
      {estado.sae_estado === 'no_aplica' && estado.sae_motivo_no_aplica && (
        <p className="text-sm text-gray-700 bg-gray-50 border border-gray-200 rounded-lg p-3">Motivo declarado: {estado.sae_motivo_no_aplica}</p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" className="bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800" onClick={() => setModal(true)}>
          Subir lista SAE
        </button>
        {estado.sae_estado !== 'cargada' && (
          <button type="button" className="border border-gray-300 bg-white px-4 py-2 rounded-lg text-sm font-semibold text-gray-700 hover:bg-gray-50" onClick={() => setMostrarNoAplica((v) => !v)}>
            El SAE no aplica a este colegio
          </button>
        )}
        <Link to="/solicitar-acceso?funcion=sae" className="inline-flex items-center gap-1 border border-blue-900 text-blue-900 px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-50">
          <UserPlus className="w-4 h-4" aria-hidden="true" /> Solicitar acceso del Encargado/a SAE
        </Link>
      </div>
      <p className="text-xs text-gray-500">La lista SAE la carga el Director/a. El Encargado/a SAE puede ver el resumen y crear las pre-matrículas.</p>
      {mostrarNoAplica && (
        <div className="bg-white border border-gray-200 rounded-lg p-3 space-y-2">
          <label className="text-sm text-gray-700 flex flex-col gap-1">
            Motivo (entre 10 y 500 caracteres)
            <textarea className="border border-gray-300 rounded-lg px-3 py-2 text-sm" rows={2} maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          </label>
          <button
            type="button" className="bg-blue-900 text-white px-3 py-1.5 rounded-lg text-sm font-semibold disabled:opacity-50"
            disabled={acciones.trabajando || motivo.trim().length < 10}
            onClick={async () => { if (await acciones.saeNoAplica(motivo.trim())) { setMostrarNoAplica(false); setMotivo(''); onCambio(); } }}
          >
            Declarar que no aplica
          </button>
        </div>
      )}
      {acciones.error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{acciones.error}</p>}
      {acciones.mensaje && <p role="status" className="text-sm text-green-800">{acciones.mensaje}</p>}
      {modal && <ModalCargaSae idEstablecimiento={estado.id_establecimiento} onCerrar={() => setModal(false)} onAplicado={() => { setModal(false); onCambio(); }} />}
      <PiePaso anterior={anterior} siguiente={siguiente} />
    </div>
  );
}
