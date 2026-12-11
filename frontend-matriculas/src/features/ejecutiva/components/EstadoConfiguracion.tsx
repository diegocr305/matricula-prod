import type { ColegioRef, VistaEjecutivaDatos } from '../hooks/useVistaEjecutiva';

function Grupo({ titulo, colegios, cantidad, resaltar }: { titulo: string; colegios: ColegioRef[]; cantidad?: number; resaltar?: boolean }) {
  const n = cantidad ?? colegios.length;
  return (
    <details className="border border-gray-200 rounded-lg bg-white">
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

/** Estado de configuracion del proceso: quienes no han iniciado, configuran, no activan o tienen cursos sin capacidad. */
export default function EstadoConfiguracion({ c }: { c: VistaEjecutivaDatos['configuracion'] }) {
  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
      <h2 className="font-bold text-blue-900 mb-1">Estado de configuración</h2>
      <p className="text-xs text-gray-500 mb-3">No incluye los establecimientos que no requieren el proceso.</p>
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2">
        <Grupo titulo="No han iniciado" colegios={c.no_iniciado} resaltar />
        <Grupo titulo="En configuración" colegios={c.en_configuracion} />
        <Grupo titulo="Estructura confirmada sin activar" colegios={c.estructura_confirmada_sin_activar} />
        <Grupo titulo="Con cursos sin capacidad autorizada" colegios={c.con_cursos_sin_capacidad} cantidad={c.con_cursos_sin_capacidad_cantidad} resaltar />
        <Grupo titulo="Activos sin firmas" colegios={c.activos_sin_firmas} resaltar />
      </div>
    </section>
  );
}
