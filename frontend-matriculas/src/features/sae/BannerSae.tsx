import { useState } from 'react';
import { AlertOctagon, AlertTriangle, CheckCircle2, Info, Loader2 } from 'lucide-react';
import { llamarApi } from '../usuarios/api';
import { puedeAutorizarExcepcionSae, puedeSolicitarExcepcionSae } from '../../config/roles';
import type { EvaluacionSae } from './hooks/useSae';

const MOTIVO_MIN = 10;
const MOTIVO_MAX = 500;

interface Props {
  evaluacion: EvaluacionSae | null;
  cargando?: boolean;
  rut: string;
  anio: number | string;
  idEstablecimiento?: number | string | null;
  nombreAlumno?: string;
  /** Curso elegido (matricula nueva): permite excepcionar tambien el bloqueo por nivel de ensenanza. */
  codTipo?: number | string | null;
  codGrado?: number | string | null;
  rol?: string | null;
  /** Se invoca tras crear la excepcion para reevaluar. */
  onCambio: () => void;
}

/**
 * Resultado de la evaluacion SAE: bloqueo rojo con el mensaje para el apoderado, advertencias amarillas,
 * aviso de lista no cargada y formulario de excepcion (Director/a autoriza, Matriculador solicita).
 */
export default function BannerSae({ evaluacion, cargando, rut, anio, idEstablecimiento, nombreAlumno, rol, onCambio, codTipo, codGrado }: Props) {
  const [motivo, setMotivo] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');

  if (cargando && !evaluacion) {
    return (
      <p role="status" className="flex items-center gap-2 text-xs text-gray-500">
        <Loader2 size={14} className="animate-spin" aria-hidden="true" /> Consultando la lista de admisión (SAE)...
      </p>
    );
  }
  if (!evaluacion) return null;

  if (!evaluacion.lista_cargada) {
    return (
      <div role="status" className="flex items-start gap-2 border border-gray-200 bg-gray-50 p-3 text-xs text-gray-600" data-testid="sae-sin-lista">
        <Info size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
        <p>{evaluacion.mensaje || 'La lista de resultados del SAE aún no está cargada para este colegio y año: no se aplican las reglas de admisión.'}</p>
      </div>
    );
  }

  const puedeAutorizar = puedeAutorizarExcepcionSae(rol);
  const puedeSolicitar = puedeSolicitarExcepcionSae(rol);
  const estadoExc = evaluacion.excepcion?.estado;
  const solicitudPendiente = estadoExc === 'solicitada';
  const valido = motivo.trim().length >= MOTIVO_MIN;

  const enviar = async () => {
    setEnviando(true);
    setError('');
    try {
      await llamarApi('/sae/excepciones', {
        metodo: 'POST',
        cuerpo: {
          run: rut.trim(), anio: Number(anio), motivo: motivo.trim(),
          ...(idEstablecimiento ? { establecimiento_id: Number(idEstablecimiento) } : {}),
          ...(nombreAlumno ? { nombre_alumno: nombreAlumno } : {}),
          ...(codTipo && codGrado ? { cod_tipo_ensenanza: Number(codTipo), cod_grado: Number(codGrado) } : {}),
        },
      });
      setMotivo('');
      onCambio();
    } catch (e: any) {
      setError(e.message || 'No se pudo registrar la excepción.');
    } finally {
      setEnviando(false);
    }
  };

  if (evaluacion.accion === 'declarar') {
    // Etapa «Anótate en la lista»: no es un bloqueo. Se matricula con la declaración del colegio (último paso).
    return (
      <div role="status" className="flex items-start gap-2 border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" data-testid="sae-declarar">
        <Info size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
        <p>{evaluacion.mensaje || 'El estudiante no figura en la lista del SAE de este colegio. Si ingresó por «Anótate en la lista», podrá matricularlo declarando que lo verificó en la lista final del proceso.'}</p>
      </div>
    );
  }
  if (evaluacion.accion === 'bloquear') {
    return (
      <div role="alert" className="space-y-3 border-2 border-red-300 bg-red-50 p-4 text-red-900" data-testid="sae-bloqueo">
        <div className="flex items-start gap-3">
          <AlertOctagon size={22} className="mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
          <div className="space-y-1">
            <p className="text-sm font-black uppercase tracking-wide">No se puede matricular según el SAE</p>
            <p className="text-sm">{evaluacion.mensaje}</p>
            {evaluacion.nombre_sae && <p className="text-xs text-red-800">Nombre en la lista SAE: {evaluacion.nombre_sae}</p>}
          </div>
        </div>
        {solicitudPendiente && (
          <p className="text-xs font-semibold text-amber-900 bg-amber-50 border border-amber-200 p-2">
            Hay una solicitud de excepción pendiente: el Director/a debe resolverla.
          </p>
        )}
        {estadoExc === 'rechazada' && (
          <p className="text-xs font-semibold text-red-800">La última solicitud de excepción fue rechazada.</p>
        )}
        {(puedeAutorizar || (puedeSolicitar && !solicitudPendiente)) && (
          <div className="space-y-2 border-t border-red-200 pt-3">
            <label htmlFor="sae-motivo" className="block text-xs font-bold uppercase text-red-900">
              {puedeAutorizar ? 'Motivo de la excepción (obligatorio)' : 'Motivo para solicitar la excepción (obligatorio)'}
            </label>
            <textarea
              id="sae-motivo" rows={3} value={motivo} maxLength={MOTIVO_MAX} onChange={(e) => setMotivo(e.target.value)}
              placeholder="Explique por qué corresponde matricular (mínimo 10 caracteres)"
              className="w-full border border-gray-300 bg-white p-2 text-sm text-gray-800 outline-none focus:ring-2 focus:ring-[#006BB9]"
            />
            <p className="text-[11px] text-red-800">{motivo.trim().length}/{MOTIVO_MAX} · mínimo {MOTIVO_MIN}. La excepción se usa una sola vez y queda registrada.</p>
            {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
            <button
              type="button" onClick={enviar} disabled={!valido || enviando}
              className="inline-flex h-9 items-center gap-2 bg-red-600 px-4 text-sm font-semibold text-white hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {enviando && <Loader2 size={14} className="animate-spin" aria-hidden="true" />}
              {puedeAutorizar ? 'Autorizar excepción' : 'Solicitar excepción al Director/a'}
            </button>
          </div>
        )}
      </div>
    );
  }

  const avisos = evaluacion.avisos.length > 0 ? evaluacion.avisos : (evaluacion.mensaje ? [evaluacion.mensaje] : []);
  const excepcionAutorizada = evaluacion.codigo === 'excepcion_autorizada';
  if (excepcionAutorizada) {
    return (
      <div role="status" className="flex items-start gap-3 border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900" data-testid="sae-excepcion">
        <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-600" aria-hidden="true" />
        <p>Excepción SAE autorizada para este alumno (un solo uso). {evaluacion.mensaje}</p>
      </div>
    );
  }
  if (avisos.length === 0) {
    return (
      <p role="status" className="flex items-center gap-2 text-xs text-emerald-800" data-testid="sae-ok">
        <CheckCircle2 size={14} aria-hidden="true" /> Consta en la lista SAE de este colegio.
      </p>
    );
  }
  return (
    <div role="status" className="space-y-1 border border-yellow-300 bg-yellow-50 p-3 text-sm text-yellow-900" data-testid="sae-aviso">
      {avisos.map((a, i) => (
        <p key={i} className="flex items-start gap-2"><AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />{a} Este aviso no impide matricular.</p>
      ))}
    </div>
  );
}
