import { useCallback, useEffect, useState } from 'react';
import ModalBase, { CLASE_PRIMARIO, CLASE_SECUNDARIO } from '../usuarios/components/ModalBase';
import { llamarApi } from '../usuarios/api';
import { consulta, type ExcepcionSae } from './hooks/useSae';

interface Props {
  anio: number;
  idEstablecimiento: string | number;
  onCerrar: () => void;
  /** Tras aprobar o rechazar: refresca contadores y grilla. */
  onCambio: () => void;
}

const MOTIVO_MIN = 10;

/** Solicitudes de excepción SAE pendientes del colegio: el Director/a aprueba o rechaza (con motivo). */
export default function ModalSolicitudesSae({ anio, idEstablecimiento, onCerrar, onCambio }: Props) {
  const [lista, setLista] = useState<ExcepcionSae[]>([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [rechazando, setRechazando] = useState<number | null>(null);
  const [motivo, setMotivo] = useState('');
  const [trabajando, setTrabajando] = useState(false);

  const cargar = useCallback(async () => {
    setCargando(true);
    setError('');
    try {
      const d = await llamarApi<{ excepciones: ExcepcionSae[] }>(`/sae/excepciones?${consulta({ anio, establecimiento_id: idEstablecimiento })}`);
      setLista((d.excepciones ?? []).filter(e => e.estado === 'solicitada'));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setCargando(false);
    }
  }, [anio, idEstablecimiento]);

  useEffect(() => { cargar(); }, [cargar]);

  const resolver = async (id: number, accion: 'aprobar' | 'rechazar') => {
    setTrabajando(true);
    setError('');
    try {
      await llamarApi(`/sae/excepciones/${id}/${accion}`, { metodo: 'POST', ...(accion === 'rechazar' ? { cuerpo: { motivo: motivo.trim() } } : {}) });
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

  return (
    <ModalBase titulo="Solicitudes de excepción SAE" onCerrar={onCerrar} ancho="max-w-2xl" pie={<button type="button" onClick={onCerrar} className={CLASE_SECUNDARIO}>Cerrar</button>}>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {cargando && <p className="text-sm text-gray-500">Cargando…</p>}
      {!cargando && lista.length === 0 && <p className="text-sm text-gray-500">No hay solicitudes pendientes.</p>}
      <ul className="space-y-3">
        {lista.map(s => (
          <li key={s.id} className="space-y-2 border border-gray-200 p-3 text-sm">
            <p className="font-semibold text-gray-800">{s.nombre_alumno || s.run} <span className="font-mono text-xs text-gray-500">{s.run}</span></p>
            <p className="text-xs text-gray-600">Estado SAE: {s.estado_sae ?? '—'} · Solicitó: {s.solicitante ?? '—'}</p>
            <p className="text-gray-700">Motivo: {s.motivo}</p>
            {rechazando === s.id ? (
              <div className="space-y-2">
                <label htmlFor={`rechazo-sae-${s.id}`} className="block text-xs font-bold uppercase text-gray-600">Motivo del rechazo</label>
                <textarea
                  id={`rechazo-sae-${s.id}`} rows={2} maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)}
                  className="w-full border border-gray-300 p-2 text-sm"
                />
                <div className="flex gap-2">
                  <button type="button" disabled={trabajando || motivo.trim().length < MOTIVO_MIN} onClick={() => resolver(s.id, 'rechazar')} className={CLASE_PRIMARIO}>Rechazar solicitud</button>
                  <button type="button" onClick={() => { setRechazando(null); setMotivo(''); }} className={CLASE_SECUNDARIO}>Cancelar</button>
                </div>
                <p className="text-[11px] text-gray-500">Mínimo {MOTIVO_MIN} caracteres.</p>
              </div>
            ) : (
              <div className="flex gap-2">
                <button type="button" disabled={trabajando} onClick={() => resolver(s.id, 'aprobar')} className={CLASE_PRIMARIO}>Autorizar excepción</button>
                <button type="button" disabled={trabajando} onClick={() => { setRechazando(s.id); setMotivo(''); }} className={CLASE_SECUNDARIO}>Rechazar…</button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </ModalBase>
  );
}
