import type { ColegioAvance, SemaforoColor } from '../../dashboard/hooks/useSemaforoAvance';

const SEMAFORO: Record<SemaforoColor, { texto: string; punto: string; clase: string }> = {
  rojo: { texto: 'Rojo', punto: 'bg-red-500', clase: 'bg-red-50 text-red-800 border-red-200' },
  amarillo: { texto: 'Amarillo', punto: 'bg-yellow-400', clase: 'bg-yellow-50 text-yellow-800 border-yellow-200' },
  verde: { texto: 'Verde', punto: 'bg-green-500', clase: 'bg-green-50 text-green-800 border-green-200' },
};

interface Props {
  colegios: ColegioAvance[];
  alVer: (id: number) => void;
}

/** Tabla por establecimiento con semaforo y selector «Ver establecimiento» (lleva al Panel filtrado). */
export default function TablaEstablecimientos({ colegios, alVer }: Props) {
  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
      <div className="flex flex-wrap items-end justify-between gap-3 mb-3">
        <h2 className="font-bold text-blue-900">Establecimientos</h2>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Ver establecimiento
          <select
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white max-w-xs"
            value=""
            onChange={(e) => { if (e.target.value) alVer(Number(e.target.value)); }}
          >
            <option value="">Seleccione…</option>
            {colegios.map((c) => (
              <option key={c.id_establecimiento} value={c.id_establecimiento}>
                {c.nombre ?? `Establecimiento ${c.id_establecimiento}`}{c.rbd ? ` · ${c.rbd}` : ''}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-gray-500 border-b">
            <tr>
              <th className="py-1 pr-3 font-medium">Semáforo</th>
              <th className="py-1 pr-3 font-medium">Establecimiento</th>
              <th className="py-1 pr-3 font-medium">Estado</th>
              <th className="py-1 pr-3 font-medium">Proyectados</th>
              <th className="py-1 pr-3 font-medium">Matriculados</th>
              <th className="py-1 pr-3 font-medium">% avance</th>
              <th className="py-1 pr-3 font-medium">Firmadas</th>
              <th className="py-1 pr-3 font-medium">Nuevos SAE sin matricular</th>
            </tr>
          </thead>
          <tbody>
            {colegios.map((c) => {
              const s = SEMAFORO[c.semaforo];
              const noAplica = !c.requiere_proceso;
              return (
                <tr key={c.id_establecimiento} className={`border-b last:border-0 ${noAplica ? 'text-gray-400' : ''}`}>
                  <td className="py-1 pr-3">
                    {noAplica || !s ? <span className="text-xs">—</span> : (
                      <span className={`inline-flex items-center gap-1.5 text-xs font-semibold px-2 py-0.5 rounded-full border ${s.clase}`}>
                        <span className={`w-2 h-2 rounded-full ${s.punto}`} />{s.texto}
                      </span>
                    )}
                  </td>
                  <td className="py-1 pr-3 min-w-[220px]">
                    <button type="button" className="text-left font-semibold underline decoration-dotted hover:text-blue-700" onClick={() => alVer(c.id_establecimiento)}>
                      {c.nombre ?? `Establecimiento ${c.id_establecimiento}`}
                    </button>
                    {c.rbd && <span className="text-gray-500 font-normal"> · {c.rbd}</span>}
                  </td>
                  <td className="py-1 pr-3 whitespace-nowrap">{c.etiqueta}</td>
                  <td className="py-1 pr-3 tabular-nums">{c.proyectados}</td>
                  <td className="py-1 pr-3 tabular-nums">{c.matriculados}</td>
                  <td className="py-1 pr-3 tabular-nums">{c.pct_avance === null ? '—' : `${c.pct_avance}%`}</td>
                  <td className="py-1 pr-3 tabular-nums">{c.firmadas_cu + c.firmadas_papel}</td>
                  <td className="py-1 pr-3 tabular-nums">{c.nuevos_sae_sin_matricular ?? '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
