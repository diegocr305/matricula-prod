import type { ColegioRanking } from '../hooks/useVistaEjecutiva';

function Lista({ titulo, filas, color }: { titulo: string; filas: ColegioRanking[]; color: string }) {
  return (
    <div className="flex-1 min-w-[260px]">
      <h3 className="text-sm font-semibold text-gray-700 mb-2">{titulo}</h3>
      {filas.length === 0 ? <p className="text-xs text-gray-500">Sin datos.</p> : (
        <ol className="space-y-1.5">
          {filas.map((c) => (
            <li key={c.id_establecimiento} className="text-sm">
              <div className="flex justify-between gap-2">
                <span className="text-gray-800 truncate" title={c.nombre ?? ''}>{c.nombre ?? `Establecimiento ${c.id_establecimiento}`}</span>
                <span className="font-bold tabular-nums">{c.pct_avance === null ? '—' : `${c.pct_avance}%`}</span>
              </div>
              <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden">
                <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.max(0, Math.min(100, c.pct_avance ?? 0))}%` }} />
              </div>
              <p className="text-[11px] text-gray-500">{c.matriculados} / {c.proyectados}</p>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

export default function RankingAvance({ masAvance, masAtrasados }: { masAvance: ColegioRanking[]; masAtrasados: ColegioRanking[] }) {
  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
      <h2 className="font-bold text-blue-900 mb-3">Ranking de avance</h2>
      <div className="flex flex-wrap gap-6">
        <Lista titulo="Mayor avance" filas={masAvance} color="bg-emerald-500" />
        <Lista titulo="Más atrasados" filas={masAtrasados} color="bg-red-500" />
      </div>
    </section>
  );
}
