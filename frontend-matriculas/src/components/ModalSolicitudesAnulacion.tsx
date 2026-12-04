import { useCallback, useEffect, useState } from 'react';
import { Loader2, X } from 'lucide-react';
import { API_BASE_URL } from '../config/api';

interface Solicitud {
  id: number;
  id_matricula: number;
  motivo: string;
  creado_en: string | null;
  curso: string;
  anio_escolar: number;
  estudiante: string;
  solicitante: string | null;
}

interface Props {
  abierto: boolean;
  onCerrar: () => void;
  /** Se invoca tras aprobar o rechazar para refrescar la grilla y el contador. */
  onCambio: () => void;
}

/** Solicitudes de anulación pendientes del colegio: el Director/a aprueba o rechaza (con motivo). */
export default function ModalSolicitudesAnulacion({ abierto, onCerrar, onCambio }: Props) {
  const [lista, setLista] = useState<Solicitud[]>([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [rechazando, setRechazando] = useState<number | null>(null);
  const [motivo, setMotivo] = useState('');
  const [trabajando, setTrabajando] = useState(false);

  const cabeceras = () => ({ 'Content-Type': 'application/json', Authorization: `Bearer ${localStorage.getItem('token')}` });

  const cargar = useCallback(async () => {
    setCargando(true);
    setError('');
    try {
      const resp = await fetch(`${API_BASE_URL}/anulaciones`, { headers: cabeceras() });
      if (!resp.ok) throw new Error('No se pudieron cargar las solicitudes.');
      setLista(await resp.json());
    } catch (e: any) {
      setError(e.message);
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => { if (abierto) cargar(); }, [abierto, cargar]);

  const resolver = async (id: number, accion: 'aprobar' | 'rechazar') => {
    setTrabajando(true);
    setError('');
    try {
      const resp = await fetch(`${API_BASE_URL}/anulaciones/${id}/${accion}`, {
        method: 'POST',
        headers: cabeceras(),
        body: JSON.stringify({ motivo: motivo.trim() }),
      });
      if (!resp.ok) {
        const d = await resp.json().catch(() => ({}));
        throw new Error(typeof d.detail === 'string' ? d.detail : 'No se pudo resolver la solicitud.');
      }
      setRechazando(null);
      setMotivo('');
      await cargar();
      onCambio();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setTrabajando(false);
    }
  };

  if (!abierto) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true" aria-labelledby="titulo-solicitudes">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl max-h-[85vh] overflow-auto p-6 space-y-4">
        <div className="flex items-start justify-between">
          <h2 id="titulo-solicitudes" className="text-lg font-bold text-[#25306B]">Solicitudes de anulación de matrícula</h2>
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="text-gray-400 hover:text-gray-700"><X size={20} /></button>
        </div>
        {cargando && <p className="text-sm text-gray-500 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Cargando...</p>}
        {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
        {!cargando && lista.length === 0 && <p className="text-sm text-gray-500">No hay solicitudes pendientes.</p>}
        <ul className="space-y-3">
          {lista.map((s) => (
            <li key={s.id} className="border border-gray-200 rounded-lg p-3 space-y-2">
              <p className="text-sm font-bold text-gray-800">{s.estudiante} · {s.curso} · {s.anio_escolar}</p>
              <p className="text-xs text-gray-500">Solicita: {s.solicitante || 'Funcionario'}{s.creado_en ? ` · ${new Date(s.creado_en).toLocaleDateString('es-CL')}` : ''}</p>
              <p className="text-sm text-gray-700">Motivo: {s.motivo}</p>
              {rechazando === s.id ? (
                <div className="space-y-2">
                  <label htmlFor={`rechazo-${s.id}`} className="block text-xs font-bold text-gray-700 uppercase">Motivo del rechazo (mínimo 10 caracteres)</label>
                  <textarea id={`rechazo-${s.id}`} value={motivo} onChange={(e) => setMotivo(e.target.value)} rows={2}
                    className="w-full border border-gray-300 rounded-lg p-2 text-sm" />
                  <div className="flex gap-2 justify-end">
                    <button type="button" onClick={() => { setRechazando(null); setMotivo(''); }} className="h-8 px-3 rounded-md border border-gray-300 text-xs">Cancelar</button>
                    <button type="button" disabled={trabajando || motivo.trim().length < 10} onClick={() => resolver(s.id, 'rechazar')}
                      className="h-8 px-3 rounded-md bg-red-600 text-white text-xs font-semibold disabled:opacity-50">Confirmar rechazo</button>
                  </div>
                </div>
              ) : (
                <div className="flex gap-2 justify-end">
                  <button type="button" disabled={trabajando} onClick={() => { setRechazando(s.id); setMotivo(''); }}
                    className="h-8 px-3 rounded-md border border-red-300 text-red-700 text-xs font-semibold hover:bg-red-50">Rechazar</button>
                  <button type="button" disabled={trabajando} onClick={() => resolver(s.id, 'aprobar')}
                    className="h-8 px-3 rounded-md bg-[#006BB9] hover:bg-[#25306B] text-white text-xs font-semibold disabled:opacity-50">Aprobar y anular</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}