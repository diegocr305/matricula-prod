import { useOutletContext } from 'react-router-dom';
import { Gauge, Loader2 } from 'lucide-react';
import { useSemaforoAvance, type SemaforoColor } from '../hooks/useSemaforoAvance';

const COLOR_BARRA: Record<SemaforoColor, string> = {
  rojo: 'bg-red-500',
  amarillo: 'bg-amber-500',
  verde: 'bg-emerald-500',
};

/** Semaforo de avance del proceso de matricula por establecimiento (nivel central, "Todos los establecimientos"). */
export default function SemaforoAvanceProceso({ anio }: { anio: number }) {
  const { colegios, cargando, error } = useSemaforoAvance(anio);
  const ctx = useOutletContext<{ setColegioSeleccionado?: (id: string) => void }>() || {};

  // Sin permiso o servicio no disponible: aviso discreto, sin cerrar sesion.
  if (error) {
    return <p className="text-xs text-gray-400 px-1">El semáforo de avance del proceso no está disponible por ahora.</p>;
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
      <div className="p-5 border-b border-gray-100 bg-gradient-to-r from-slate-800 to-slate-700 text-white">
        <h3 className="font-bold text-lg flex items-center gap-2">
          <Gauge size={20} /> Semáforo de avance del proceso {anio}
        </h3>
        <p className="text-slate-300 text-xs mt-0.5">
          Matriculados sobre proyectados por establecimiento. Haga clic en un colegio para ver su detalle.
        </p>
      </div>

      {cargando ? (
        <div className="p-10 flex items-center justify-center text-gray-500">
          <Loader2 className="animate-spin mr-2" size={18} /> Calculando avance del proceso...
        </div>
      ) : colegios.length === 0 ? (
        <div className="p-6 text-sm text-gray-500">Sin establecimientos para mostrar.</div>
      ) : (
        <div className="max-h-[420px] overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-gray-50 border-b border-gray-200 text-[11px] uppercase tracking-wider text-gray-500">
              <tr>
                <th className="text-left p-3 font-medium">Establecimiento</th>
                <th className="text-left p-3 font-medium w-48">% avance</th>
                <th className="text-center p-3 font-medium w-32">Matriculados / proyectados</th>
                <th className="text-center p-3 font-medium w-24">Pendientes de firma</th>
                <th className="text-center p-3 font-medium w-24">Nuevos SAE sin matricular</th>
                <th className="text-left p-3 font-medium w-48">Estado</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {colegios.map((c) => {
                const noAplica = !c.requiere_proceso;
                const pct = Math.max(0, Math.min(100, c.pct_avance ?? 0));
                return (
                  <tr key={c.id_establecimiento} className={`hover:bg-gray-50 ${noAplica ? 'text-gray-400' : ''}`}>
                    <td className="p-3">
                      <button
                        type="button"
                        className={`text-left font-semibold leading-tight underline decoration-dotted ${noAplica ? 'text-gray-400' : 'text-gray-800 hover:text-blue-800'}`}
                        title="Ver el Panel de este establecimiento"
                        onClick={() => ctx.setColegioSeleccionado?.(String(c.id_establecimiento))}
                      >
                        {c.nombre ?? `Establecimiento ${c.id_establecimiento}`}
                      </button>
                      {c.rbd && <span className="text-gray-500 text-xs"> · RBD {c.rbd}</span>}
                    </td>
                    <td className="p-3">
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-2.5 bg-gray-100 rounded-full overflow-hidden min-w-[60px]">
                          <div
                            className={`h-full rounded-full transition-all duration-500 ${noAplica ? 'bg-gray-300' : COLOR_BARRA[c.semaforo]}`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="text-xs font-bold w-12 text-right">{c.pct_avance === null ? '—' : `${c.pct_avance}%`}</span>
                      </div>
                    </td>
                    <td className="p-3 text-center tabular-nums">{c.matriculados} / {c.proyectados}</td>
                    <td className="p-3 text-center tabular-nums">{c.pendientes_firma ?? '—'}</td>
                    <td className="p-3 text-center tabular-nums">{c.nuevos_sae_sin_matricular ?? '—'}</td>
                    <td className="p-3 text-xs">{c.etiqueta}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
