import { useState } from 'react';
import type { ColegioRef, VistaEjecutivaDatos } from '../hooks/useVistaEjecutiva';

type Clave = 'no_iniciado' | 'en_configuracion' | 'sin_activar' | 'sin_capacidad' | 'sin_firmas';

function Grupo({ id, titulo, colegios, cantidad, resaltar, abierto, alCambiar }: {
  id: string; titulo: string; colegios: ColegioRef[]; cantidad?: number; resaltar?: boolean;
  abierto: boolean; alCambiar: (abierto: boolean) => void;
}) {
  const n = cantidad ?? colegios.length;
  return (
    <details id={id} open={abierto} onToggle={(e) => alCambiar((e.target as HTMLDetailsElement).open)}
      className="border border-gray-200 rounded-lg bg-white">
      <summary className="cursor-pointer select-none px-3 py-2 flex items-center justify-between text-sm">
        <span className="text-gray-700">{titulo}</span>
        <span className={`font-bold tabular-nums ${n > 0 && resaltar ? 'text-red-700' : 'text-blue-900'}`}>{n}</span>
      </summary>
      {colegios.length === 0 ? (
        <p className="px-3 pb-3 text-xs text-gray-500">Ninguno.</p>
      ) : (
        <ul className="px-3 pb-3 text-xs text-gray-700 space-y-0.5 max-h-48 overflow-y-auto">
          {colegios.map((c) => (
            <li key={c.id_establecimiento}>{c.nombre ?? `Establecimiento ${c.id_establecimiento}`}{c.rbd && <span className="text-gray-500"> · RBD {c.rbd}</span>}</li>
          ))}
        </ul>
      )}
    </details>
  );
}

/** Estado de configuración del proceso: barra apilada por etapa, alertas como insignias y listas de colegios por estado. */
export default function EstadoConfiguracion({ c, activos }: { c: VistaEjecutivaDatos['configuracion']; activos: number }) {
  const [abiertos, setAbiertos] = useState<Partial<Record<Clave, boolean>>>({});
  const sinCapacidad = c.con_cursos_sin_capacidad_cantidad ?? c.con_cursos_sin_capacidad.length;
  const etapas: { clave: Clave | null; texto: string; n: number; color: string }[] = [
    { clave: 'no_iniciado', texto: 'No han iniciado', n: c.no_iniciado.length, color: 'bg-gray-400' },
    { clave: 'en_configuracion', texto: 'En configuración', n: c.en_configuracion.length, color: 'bg-yellow-400' },
    { clave: 'sin_activar', texto: 'Estructura confirmada sin activar', n: c.estructura_confirmada_sin_activar.length, color: 'bg-lime-400' },
    { clave: null, texto: 'Activos', n: activos, color: 'bg-green-600' },
  ];
  const total = etapas.reduce((s, e) => s + e.n, 0);

  const ir = (clave: Clave) => {
    setAbiertos((a) => ({ ...a, [clave]: true }));
    requestAnimationFrame(() => document.getElementById(`estado-${clave}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }));
  };
  const props = (clave: Clave) => ({
    id: `estado-${clave}`, abierto: !!abiertos[clave],
    alCambiar: (v: boolean) => setAbiertos((a) => ({ ...a, [clave]: v })),
  });

  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
      <h2 className="font-bold text-blue-900 mb-1">Estado de configuración</h2>
      <p className="text-xs text-gray-500 mb-3">No incluye los establecimientos que no requieren el proceso.</p>

      {total > 0 && (
        <div className="flex w-full h-4 rounded-full overflow-hidden bg-gray-100" role="img"
          aria-label={etapas.map((e) => `${e.texto}: ${e.n}`).join('; ')}>
          {etapas.filter((e) => e.n > 0).map((e) => (
            <div key={e.texto} className={e.color} style={{ width: `${(e.n / total) * 100}%` }} title={`${e.texto}: ${e.n}`} />
          ))}
        </div>
      )}
      <ul className="mt-2 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-x-4 gap-y-1 text-sm">
        {etapas.map((e) => (
          <li key={e.texto} className="flex items-center gap-2">
            <span className={`inline-block w-3 h-3 rounded-sm ${e.color}`} aria-hidden="true" />
            {e.clave ? (
              <button type="button" className="text-left text-gray-700 hover:underline" onClick={() => ir(e.clave as Clave)}>{e.texto}</button>
            ) : (
              <span className="text-gray-700">{e.texto}</span>
            )}
            <b className="tabular-nums text-blue-900">{e.n}</b>
          </li>
        ))}
      </ul>

      <div className="mt-3 flex flex-wrap gap-2 text-xs">
        <button type="button" onClick={() => ir('sin_capacidad')}
          className={`px-2 py-1 rounded-full border font-medium ${sinCapacidad > 0 ? 'bg-red-50 text-red-800 border-red-200' : 'bg-gray-50 text-gray-600 border-gray-200'}`}>
          Con cursos sin capacidad: {sinCapacidad}
        </button>
        <button type="button" onClick={() => ir('sin_firmas')}
          className={`px-2 py-1 rounded-full border font-medium ${c.activos_sin_firmas.length > 0 ? 'bg-red-50 text-red-800 border-red-200' : 'bg-gray-50 text-gray-600 border-gray-200'}`}>
          Activos sin firmas: {c.activos_sin_firmas.length}
        </button>
      </div>

      <div className="mt-3 grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2">
        <Grupo titulo="No han iniciado" colegios={c.no_iniciado} resaltar {...props('no_iniciado')} />
        <Grupo titulo="En configuración" colegios={c.en_configuracion} {...props('en_configuracion')} />
        <Grupo titulo="Estructura confirmada sin activar" colegios={c.estructura_confirmada_sin_activar} {...props('sin_activar')} />
        <Grupo titulo="Con cursos sin capacidad autorizada" colegios={c.con_cursos_sin_capacidad} cantidad={c.con_cursos_sin_capacidad_cantidad} resaltar {...props('sin_capacidad')} />
        <Grupo titulo="Activos sin firmas" colegios={c.activos_sin_firmas} resaltar {...props('sin_firmas')} />
      </div>
    </section>
  );
}
