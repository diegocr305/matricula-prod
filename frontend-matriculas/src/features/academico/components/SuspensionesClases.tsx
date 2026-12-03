import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, Plus, Trash2, XCircle } from 'lucide-react';
import type { EstadoSuspension, NuevaSuspension, Suspension, useConfiguracionCalendario } from '../hooks/useConfiguracionCalendario';
import SelectorAlcance from './SelectorAlcance';
import {
  claveAlcance, errorFechaDocumento, errorFechaEnAnio, textoAlcance, validarAlcance, type ModoAlcance,
} from '../../../config/alcanceCalendario';

type Props = {
  h: ReturnType<typeof useConfiguracionCalendario>;
  puedeEditar: boolean;
  ejecutar: (accion: () => Promise<void>, exito: string) => Promise<void>;
};

const VACIA: NuevaSuspension = { fecha: '', cod_tipo_ensenanza: null, cod_grado: null, letra: '', motivo: '', oficio_numero: '', oficio_fecha: '' };
const entradaClase = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';
const fechaCorta = (iso: string) => {
  const [a, m, d] = iso.split('-');
  return `${d}-${m}-${a}`;
};

export const ESTADOS_SUSPENSION: Record<EstadoSuspension, { texto: string; clase: string }> = {
  en_tramite: { texto: 'En trámite', clase: 'bg-amber-100 text-amber-800 border-amber-300' },
  autorizada: { texto: 'Autorizada', clase: 'bg-green-100 text-green-800 border-green-300' },
  rechazada: { texto: 'Rechazada', clase: 'bg-red-100 text-red-800 border-red-300' },
};

export const alcanceSuspension = (
  s: Pick<Suspension, 'cod_tipo_ensenanza' | 'cod_grado' | 'letra'>, etiquetas?: Map<string, string>,
) => textoAlcance(s, etiquetas);

/** Valida la suspensión antes de enviarla. Lista vacía = correcta. */
export const erroresSuspension = (s: NuevaSuspension, modo: ModoAlcance, anio: number): string[] => {
  const errores: string[] = [];
  const errFecha = errorFechaEnAnio(s.fecha, anio, 'El día suspendido');
  if (errFecha) errores.push(errFecha);
  if (!s.oficio_numero.trim()) errores.push('Indique el N° de oficio o solicitud.');
  if (!s.oficio_fecha) errores.push('Indique la fecha del oficio.');
  else {
    const errDoc = errorFechaDocumento(s.oficio_fecha, 'La fecha del oficio');
    if (errDoc) errores.push(errDoc);
  }
  if (!s.motivo.trim()) errores.push('Indique el motivo de la suspensión.');
  errores.push(...validarAlcance(modo, s));
  return errores;
};

export default function SuspensionesClases({ h, puedeEditar, ejecutar }: Props) {
  const [nueva, setNueva] = useState<NuevaSuspension>(VACIA);
  const [modo, setModo] = useState<ModoAlcance>('colegio');
  const [errores, setErrores] = useState<string[]>([]);
  const suspensiones = h.calendario?.suspensiones ?? [];
  const etiquetas = new Map(h.cursos.map((c) => [claveAlcance({ cod_tipo_ensenanza: c.cod_tipo_ensenanza, cod_grado: c.cod_grado, letra: c.letra }), c.curso_etiqueta]));

  const registrar = async () => {
    const encontrados = erroresSuspension(nueva, modo, h.anio);
    setErrores(encontrados);
    if (encontrados.length > 0) return;
    await ejecutar(async () => {
      let r: { fuera_de_plazo_solicitud: boolean };
      try {
        r = await h.registrarSuspension(modo === 'colegio' ? { ...nueva, cod_tipo_ensenanza: null, cod_grado: null, letra: '' } : nueva);
      } catch (e: any) {
        setErrores([e.message]);
        throw e;
      }
      setNueva(VACIA);
      setModo('colegio');
      setErrores([]);
      if (r.fuera_de_plazo_solicitud) {
        throw new Error('Suspensión registrada. Aviso: el oficio se emitió después de 5 días hábiles del día suspendido (fuera del plazo de solicitud de la REX).');
      }
    }, 'Suspensión registrada. El día quedó sin clases mientras llega la REX.');
  };

  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-4">
      <h2 className="font-bold text-gray-800">Suspensión de clases en trámite</h2>
      <p className="text-sm text-gray-500">
        Ante una emergencia (lluvia, corte de agua, otra) el colegio suspende las clases y envía el oficio a la SEREMI.
        Mientras llega la REX el día queda sin clases y sin toma de asistencia. Si la REX se rechaza, el día vuelve a ser lectivo.
        Los días de recuperación son solo un registro: para que un día sea lectivo se usa una modificación con REX.
      </p>
      <p className="text-sm text-blue-900 bg-blue-50 border border-blue-100 rounded-lg px-3 py-2">
        Qué hacer después: cuando llegue la resolución, pulse «Completar con REX» (el día queda autorizado) o «Registrar rechazo» (el día vuelve a ser lectivo).
        Si se acuerda recuperar la clase, agregue el «día de recuperación» para llevar el registro.
      </p>
      {suspensiones.length === 0 && <p className="text-sm text-gray-400">Sin suspensiones registradas.</p>}
      <div className="space-y-3">
        {suspensiones.map((s) => (
          <TarjetaSuspension key={s.id} s={s} h={h} puedeEditar={puedeEditar} ejecutar={ejecutar} etiquetas={etiquetas} />
        ))}
      </div>
      {puedeEditar && (
        <div className="border-t pt-4 space-y-3">
          <h3 className="text-sm font-semibold text-gray-700">Registrar una suspensión</h3>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <label className="text-xs text-gray-500 flex flex-col gap-1">
              Día suspendido
              <input type="date" className={entradaClase} value={nueva.fecha} min={`${h.anio}-01-01`} max={`${h.anio}-12-31`} onChange={(e) => setNueva({ ...nueva, fecha: e.target.value })} />
            </label>
            <label className="text-xs text-gray-500 flex flex-col gap-1">
              N° de oficio o solicitud (obligatorio)
              <input className={entradaClase} maxLength={40} value={nueva.oficio_numero} onChange={(e) => setNueva({ ...nueva, oficio_numero: e.target.value })} />
            </label>
            <label className="text-xs text-gray-500 flex flex-col gap-1">
              Fecha del oficio
              <input type="date" className={entradaClase} value={nueva.oficio_fecha} onChange={(e) => setNueva({ ...nueva, oficio_fecha: e.target.value })} />
            </label>
            <label className="text-xs text-gray-500 flex flex-col gap-1">
              Motivo (obligatorio)
              <input className={entradaClase} maxLength={500} value={nueva.motivo} onChange={(e) => setNueva({ ...nueva, motivo: e.target.value })} />
            </label>
            <SelectorAlcance
              idBase="susp" modo={modo} valor={nueva} cursos={h.cursos} anio={h.anio}
              onModo={setModo} onValor={(a) => setNueva({ ...nueva, ...a })}
            />
          </div>
          {errores.length > 0 && (
            <ul role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-4 py-2 list-disc list-inside">
              {errores.map((e) => <li key={e}>{e}</li>)}
            </ul>
          )}
          <button
            className="inline-flex items-center justify-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800"
            onClick={registrar}
          >
            <Plus className="w-4 h-4" /> Registrar suspensión
          </button>
        </div>
      )}
      {!puedeEditar && <p className="text-xs text-gray-500">Solo Director/a y TI registran suspensiones. Usted las ve en modo lectura.</p>}
    </section>
  );
}

function TarjetaSuspension({ s, h, puedeEditar, ejecutar, etiquetas }: { s: Suspension; etiquetas: Map<string, string> } & Props) {
  const [modo, setModo] = useState<'rex' | 'rechazo' | 'recuperacion' | null>(null);
  const [rex, setRex] = useState('');
  const [rexFecha, setRexFecha] = useState('');
  const [motivo, setMotivo] = useState('');
  const [fechaRec, setFechaRec] = useState('');
  const [obsRec, setObsRec] = useState('');
  const estado = ESTADOS_SUSPENSION[s.estado];
  const cerrar = () => setModo(null);

  return (
    <div className="border border-gray-200 rounded-lg p-4 space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${estado.clase}`}>{estado.texto}</span>
        <strong className="text-sm text-gray-800">{fechaCorta(s.fecha)}</strong>
        <span className="text-sm text-gray-500">· {alcanceSuspension(s, etiquetas)}</span>
        {s.estado === 'en_tramite' && (
          <span className="inline-flex items-center gap-1 text-xs text-gray-600"><Clock className="w-3 h-3" /> {s.dias_transcurridos} días desde el oficio</span>
        )}
        {s.atrasada && (
          <span className="inline-flex items-center gap-1 text-xs font-semibold text-red-700"><AlertTriangle className="w-3 h-3" /> Atrasada: más de 15 días sin REX</span>
        )}
        {s.fuera_de_plazo_solicitud && <span className="text-xs text-amber-700">Oficio fuera del plazo de solicitud (5 días hábiles)</span>}
      </div>
      <p className="text-sm text-gray-700">{s.motivo}</p>
      <p className="text-xs text-gray-500">
        Oficio {s.oficio_numero} del {fechaCorta(s.oficio_fecha)}
        {s.rex_numero && <> · REX {s.rex_numero}{s.rex_fecha && ` del ${fechaCorta(s.rex_fecha)}`}</>}
        {s.motivo_rechazo && <> · Motivo del rechazo: {s.motivo_rechazo}</>}
      </p>

      {s.recuperaciones.length > 0 && (
        <ul className="text-sm space-y-1">
          {s.recuperaciones.map((r) => (
            <li key={r.id} className="flex items-center gap-2">
              <input
                type="checkbox" checked={r.realizada} disabled={!puedeEditar} aria-label={`Recuperación ${fechaCorta(r.fecha_recuperacion)} realizada`}
                onChange={(e) => ejecutar(() => h.marcarRecuperacion(s.id, r.id, e.target.checked), 'Recuperación actualizada.')}
              />
              <span>Recuperación {fechaCorta(r.fecha_recuperacion)}{r.observacion ? ` · ${r.observacion}` : ''} {r.realizada ? '(realizada)' : '(pendiente)'}</span>
              {puedeEditar && (
                <button className="text-red-600 hover:text-red-800" aria-label="Eliminar recuperación" onClick={() => ejecutar(() => h.eliminarRecuperacion(s.id, r.id), 'Recuperación eliminada.')}>
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {puedeEditar && (
        <div className="flex flex-wrap gap-2 pt-1">
          {s.estado === 'en_tramite' && (
            <>
              <button className="inline-flex items-center gap-1 text-sm text-green-700 border border-green-300 rounded-lg px-3 py-1 hover:bg-green-50" onClick={() => setModo('rex')}>
                <CheckCircle2 className="w-4 h-4" /> Completar con REX
              </button>
              <button className="inline-flex items-center gap-1 text-sm text-red-700 border border-red-300 rounded-lg px-3 py-1 hover:bg-red-50" onClick={() => setModo('rechazo')}>
                <XCircle className="w-4 h-4" /> Registrar rechazo
              </button>
              {s.recuperaciones.length === 0 && (
                <button className="inline-flex items-center gap-1 text-sm text-gray-600 border border-gray-300 rounded-lg px-3 py-1 hover:bg-gray-50" onClick={() => ejecutar(() => h.eliminarSuspension(s.id), 'Suspensión eliminada.')}>
                  <Trash2 className="w-4 h-4" /> Eliminar (registro por error)
                </button>
              )}
            </>
          )}
          {s.estado !== 'rechazada' && (
            <button className="inline-flex items-center gap-1 text-sm text-blue-900 border border-blue-300 rounded-lg px-3 py-1 hover:bg-blue-50" onClick={() => setModo('recuperacion')}>
              <Plus className="w-4 h-4" /> Agregar día de recuperación
            </button>
          )}
        </div>
      )}

      {modo === 'rex' && (
        <div className="flex flex-wrap gap-2 items-end">
          <input className={entradaClase} placeholder="N° de REX (obligatorio)" maxLength={40} value={rex} onChange={(e) => setRex(e.target.value)} />
          <input type="date" className={entradaClase} aria-label="Fecha de la REX" value={rexFecha} onChange={(e) => setRexFecha(e.target.value)} />
          <button className="bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold disabled:opacity-50" disabled={!rex.trim()}
            onClick={() => ejecutar(async () => { await h.completarSuspensionConRex(s.id, rex, rexFecha); cerrar(); }, 'Suspensión autorizada con REX.')}>
            Guardar REX
          </button>
          <button className="text-sm text-gray-500" onClick={cerrar}>Cancelar</button>
        </div>
      )}
      {modo === 'rechazo' && (
        <div className="flex flex-wrap gap-2 items-end">
          <input className={`${entradaClase} min-w-[18rem]`} placeholder="Motivo del rechazo (obligatorio)" maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          <button className="bg-red-700 text-white px-4 py-2 rounded-lg text-sm font-semibold disabled:opacity-50" disabled={!motivo.trim()}
            onClick={() => ejecutar(async () => { await h.rechazarSuspension(s.id, motivo); cerrar(); }, 'Rechazo registrado. El día vuelve a ser lectivo.')}>
            Registrar rechazo
          </button>
          <button className="text-sm text-gray-500" onClick={cerrar}>Cancelar</button>
        </div>
      )}
      {modo === 'recuperacion' && (
        <div className="flex flex-wrap gap-2 items-end">
          <input type="date" className={entradaClase} aria-label="Día de recuperación" value={fechaRec} onChange={(e) => setFechaRec(e.target.value)} />
          <input className={entradaClase} placeholder="Observación (opcional)" maxLength={500} value={obsRec} onChange={(e) => setObsRec(e.target.value)} />
          <button className="bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold disabled:opacity-50" disabled={!fechaRec}
            onClick={() => ejecutar(async () => { await h.agregarRecuperacion(s.id, fechaRec, obsRec); setFechaRec(''); setObsRec(''); cerrar(); }, 'Día de recuperación registrado.')}>
            Agregar
          </button>
          <button className="text-sm text-gray-500" onClick={cerrar}>Cancelar</button>
        </div>
      )}
    </div>
  );
}
