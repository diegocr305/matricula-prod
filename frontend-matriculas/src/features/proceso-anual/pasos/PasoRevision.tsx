import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Circle, Info } from 'lucide-react';
import {
  ANIO_PROCESO, CLASE_NIVEL, ORDEN_NIVEL, useAccionesProceso, type Proyeccion,
} from '../hooks/useProcesoAnual';
import { PASOS, type ClavePaso } from '../hooks/useAsistentePaso';
import { EncabezadoPaso, PiePaso, type PropsPaso } from './comun';

/** Paso del asistente al que lleva cada alerta (la lista SAE y la estructura se corrigen en su paso). */
const PASO_DE_ALERTA: Record<string, ClavePaso> = {
  sin_lista_sae: 'sae',
  estructura_no_confirmada: 'cursos',
  grado_con_demanda_sin_cursos: 'cursos',
  deficit_cupos: 'cursos',
  cupos_sobre_capacidad: 'cursos',
  curso_sin_demanda: 'cursos',
  holgura_excesiva: 'cursos',
  prematricula_en_curso_no_confirmado: 'cursos',
  paso_activacion_pendiente: 'revision',
};

interface Props extends PropsPaso { proyeccion: Proyeccion | null }

/** Paso 5: resumen de los pasos, alertas criticas y activacion del proceso (Activar explica por que esta deshabilitado). */
export default function PasoRevision({ colegio, estado, onCambio, irA, anterior, proyeccion }: Props) {
  const acciones = useAccionesProceso(colegio);
  const [acepta, setAcepta] = useState(false);
  const [modal, setModal] = useState(false);
  const activo = estado.estado === 'activo';
  const motivos = estado.motivos_no_activar ?? estado.faltantes;
  const alertas = [...(proyeccion?.alertas ?? [])].sort((a, b) => ORDEN_NIVEL[a.nivel] - ORDEN_NIVEL[b.nivel]);
  const criticas = alertas.filter((a) => a.nivel === 'critica').length;
  const puedeActivar = estado.puede_activar && acepta;
  const activar = async () => {
    if (await acciones.activar()) { setModal(false); onCambio(); }
  };
  return (
    <div className="space-y-4">
      <EncabezadoPaso numero={5} titulo="Revisión y activación">
        <p>Revise que cada paso esté completo. Al activar, el colegio puede matricular para {ANIO_PROCESO} y los cursos confirmados quedan disponibles.</p>
      </EncabezadoPaso>

      <ul className="space-y-1" aria-label="Resumen de pasos">
        {estado.checklist.map((i) => {
          const nombre = PASOS.find((p) => p.clave === i.paso)?.titulo ?? i.codigo;
          return (
            <li key={i.codigo} className="flex items-start gap-2 text-sm">
              {i.ok ? <CheckCircle2 className="w-4 h-4 mt-0.5 text-green-700 shrink-0" aria-label="Completo" /> : <Circle className="w-4 h-4 mt-0.5 text-amber-600 shrink-0" aria-label="Pendiente" />}
              <span className="flex-1">
                <button type="button" className="font-semibold text-blue-900 underline" onClick={() => irA(i.paso)}>{nombre}</button>
                {!i.obligatorio && <span className="text-gray-500"> (opcional)</span>}
                <span className="block text-xs text-gray-600">{i.detalle}</span>
              </span>
            </li>
          );
        })}
      </ul>

      {alertas.length > 0 && (
        <div className="space-y-1">
          <p className="text-sm font-semibold text-gray-800">Alertas del proceso{criticas > 0 && <span className="ml-2 text-xs font-bold bg-red-600 text-white rounded-full px-2 py-0.5">{criticas} crítica(s)</span>}</p>
          <ul className="space-y-1" aria-label="Alertas del proceso">
            {alertas.map((a) => {
              const destino = PASO_DE_ALERTA[a.codigo];
              return (
                <li key={a.codigo} className={`flex items-start gap-2 text-sm border rounded-lg px-3 py-2 ${CLASE_NIVEL[a.nivel]}`}>
                  {a.nivel === 'info' ? <Info className="w-4 h-4 mt-0.5 shrink-0" /> : <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />}
                  <span className="flex-1">{a.texto}{a.cantidad > 0 && <strong className="ml-1">({a.cantidad})</strong>}</span>
                  {destino && destino !== 'revision' && (
                    <button type="button" className="text-xs font-semibold underline whitespace-nowrap" onClick={() => irA(destino)}>Ir al paso</button>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {activo ? (
        <p className="text-sm text-green-800 bg-green-50 border border-green-200 rounded-lg p-3">El proceso {ANIO_PROCESO} de este colegio ya está activo.</p>
      ) : (
        <div className="space-y-2 border-t pt-3">
          <label className="flex items-start gap-2 text-sm text-gray-800">
            <input type="checkbox" className="mt-1" checked={acepta} onChange={(e) => setAcepta(e.target.checked)} />
            Declaro que revisé los pasos y que los cursos, cupos y la lista SAE corresponden a la realidad del colegio.
          </label>
          <button
            type="button" className="bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-green-800 disabled:opacity-50"
            disabled={!puedeActivar || acciones.trabajando} aria-describedby="motivo-no-activar" onClick={() => setModal(true)}
          >
            Activar proceso {ANIO_PROCESO}
          </button>
          <div id="motivo-no-activar" className="text-sm">
            {!estado.puede_activar && motivos.length > 0 && (
              <div className="text-amber-900 bg-amber-50 border border-amber-300 rounded-lg p-3">
                <p className="font-semibold">Todavía no se puede activar. Falta:</p>
                <ul className="list-disc ml-5">{motivos.map((m) => <li key={m}>{m}</li>)}</ul>
              </div>
            )}
            {estado.puede_activar && !acepta && <p className="text-gray-600">Marque la declaración para poder activar.</p>}
          </div>
        </div>
      )}
      {acciones.error && !modal && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{acciones.error}</p>}

      {modal && (
        <div role="dialog" aria-modal="true" aria-labelledby="titulo-activar" className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-lg w-full p-6 space-y-4">
            <h3 id="titulo-activar" className="text-lg font-bold text-blue-900">Activar el proceso {ANIO_PROCESO}</h3>
            <p className="text-sm text-gray-700">Quedan registrados su nombre y la fecha. Después de activar, los cambios a la estructura exigen un motivo.</p>
            {criticas > 0 && <p className="text-sm text-red-800 bg-red-50 border border-red-200 rounded-lg p-2">Hay {criticas} alerta(s) crítica(s) sin resolver. Puede activar igual, y UATP será informada.</p>}
            {acciones.error && <p role="alert" className="text-sm text-red-700">{acciones.error}</p>}
            <div className="flex justify-end gap-2">
              <button type="button" className="px-4 py-2 rounded-lg text-sm border border-gray-300" onClick={() => setModal(false)}>Cancelar</button>
              <button type="button" className="px-4 py-2 rounded-lg text-sm font-semibold bg-green-700 text-white disabled:opacity-50" disabled={acciones.trabajando} onClick={activar}>Activar</button>
            </div>
          </div>
        </div>
      )}
      <PiePaso anterior={anterior} />
    </div>
  );
}
