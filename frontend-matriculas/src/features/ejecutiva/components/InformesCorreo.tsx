import { useState } from 'react';
import { Eye, Mail, X } from 'lucide-react';
import { llamarApi } from '../../usuarios/api';
import type { ColegioAvance } from '../../dashboard/hooks/useSemaforoAvance';
import type { VistaEjecutivaDatos } from '../hooks/useVistaEjecutiva';

const DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'];

interface VistaPrevia { asunto: string; html: string; texto: string; destinatarios_cantidad: number }

/** Informes por correo (solo TI): envío inmediato al UATP y vista previa del correo al Director/a. Sin datos personales. */
export default function InformesCorreo({ anio, informes, colegios }: {
  anio: number;
  informes?: VistaEjecutivaDatos['informes'];
  colegios: ColegioAvance[];
}) {
  const [confirmar, setConfirmar] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [resultado, setResultado] = useState<{ ok: boolean; mensaje: string } | null>(null);
  const [idColegio, setIdColegio] = useState('');
  const [previa, setPrevia] = useState<VistaPrevia | null>(null);
  const [cargandoPrevia, setCargandoPrevia] = useState(false);
  const [errorPrevia, setErrorPrevia] = useState('');

  const enviar = async () => {
    setEnviando(true);
    setResultado(null);
    try {
      const r = await llamarApi<{ destinatarios: number }>(`/vista-ejecutiva/informe-uatp/enviar?anio=${anio}`, { metodo: 'POST' });
      setResultado({ ok: true, mensaje: `Informe enviado a ${r.destinatarios} destinatario(s) de UATP y TI.` });
    } catch (e: any) {
      setResultado({ ok: false, mensaje: e.message });
    } finally {
      setEnviando(false);
      setConfirmar(false);
    }
  };

  const verPrevia = async () => {
    if (!idColegio) return;
    setCargandoPrevia(true);
    setErrorPrevia('');
    try {
      setPrevia(await llamarApi<VistaPrevia>(`/vista-ejecutiva/informe-director/vista-previa?establecimiento_id=${idColegio}&anio=${anio}`));
    } catch (e: any) {
      setErrorPrevia(e.message);
    } finally {
      setCargandoPrevia(false);
    }
  };

  const estado = (activo?: boolean) => (activo ? 'activo' : 'apagado');
  const dias = (informes?.dias?.length ? informes.dias : [informes?.dia ?? 0]).map((d) => DIAS[d] ?? String(d));
  const programacion = informes ? `${dias.length > 1 ? dias.slice(0, -1).join(', ') + ' y ' + dias[dias.length - 1] : dias[0]}, desde las ${informes.hora}:00 (hora de Chile)` : '';

  return (
    <section className="bg-white border border-gray-200 rounded-xl p-4 space-y-3">
      <div className="flex items-center gap-2">
        <Mail className="w-5 h-5 text-blue-900" />
        <h2 className="font-bold text-blue-900">Informes por correo</h2>
      </div>
      {informes && (
        <p className="text-xs text-gray-600">
          Envío semanal automático: UATP {estado(informes.uatp_activo)}, Directores/as {estado(informes.director_activo)}
          {programacion && <> · {programacion}</>}. Se activa en la configuración del servidor.
        </p>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <button
          className="inline-flex items-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800 disabled:opacity-50"
          onClick={() => setConfirmar(true)} disabled={enviando}
        >
          <Mail className="w-4 h-4" /> Enviar informe UATP ahora
        </button>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Colegio
          <select className="border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white max-w-xs" value={idColegio} onChange={(e) => setIdColegio(e.target.value)}>
            <option value="">Seleccione…</option>
            {colegios.filter((c) => c.requiere_proceso).map((c) => (
              <option key={c.id_establecimiento} value={c.id_establecimiento}>{c.nombre}</option>
            ))}
          </select>
        </label>
        <button
          className="inline-flex items-center gap-2 bg-white text-blue-900 border border-blue-900 px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-50 disabled:opacity-50"
          onClick={verPrevia} disabled={!idColegio || cargandoPrevia}
        >
          <Eye className="w-4 h-4" /> {cargandoPrevia ? 'Preparando…' : 'Vista previa del correo al Director/a'}
        </button>
      </div>
      {resultado && (
        <p role={resultado.ok ? 'status' : 'alert'}
           className={`text-sm rounded-lg p-3 border ${resultado.ok ? 'text-green-800 bg-green-50 border-green-200' : 'text-red-700 bg-red-50 border-red-200'}`}>
          {resultado.mensaje}
        </p>
      )}
      {errorPrevia && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{errorPrevia}</p>}

      {confirmar && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="bg-white rounded-xl p-5 max-w-md w-full space-y-4">
            <h3 className="font-bold text-blue-900">¿Enviar el informe ahora?</h3>
            <p className="text-sm text-gray-700">
              Se enviará el informe del proceso {anio} a todos los usuarios activos de UATP y TI, con el Excel adjunto.
              No reemplaza el envío semanal automático.
            </p>
            <div className="flex justify-end gap-2">
              <button className="px-4 py-2 text-sm rounded-lg border border-gray-300" onClick={() => setConfirmar(false)} disabled={enviando}>Cancelar</button>
              <button className="px-4 py-2 text-sm rounded-lg bg-blue-900 text-white font-semibold disabled:opacity-50" onClick={enviar} disabled={enviando}>
                {enviando ? 'Enviando…' : 'Enviar'}
              </button>
            </div>
          </div>
        </div>
      )}

      {previa && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="bg-white rounded-xl max-w-3xl w-full max-h-[90vh] flex flex-col">
            <div className="flex items-start justify-between gap-3 p-4 border-b border-gray-200">
              <div>
                <p className="text-xs text-gray-500">Asunto</p>
                <p className="font-semibold text-blue-900">{previa.asunto}</p>
                <p className="text-xs text-gray-500 mt-1">Lo recibirían {previa.destinatarios_cantidad} Director/a(es). Esta vista no envía nada.</p>
              </div>
              <button aria-label="Cerrar" onClick={() => setPrevia(null)}><X className="w-5 h-5 text-gray-500" /></button>
            </div>
            <iframe title="Vista previa del correo" sandbox="" srcDoc={previa.html} className="flex-1 min-h-[420px] w-full border-0" />
          </div>
        </div>
      )}
    </section>
  );
}
