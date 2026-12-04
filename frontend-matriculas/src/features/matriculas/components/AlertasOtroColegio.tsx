import { useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { useAlertasMias } from '../../seguimiento/hooks/useSeguimientoMatriculas';

/** Alertas de alumnos de este establecimiento matriculados en otro. El Director/a las marca como gestionadas. */
export default function AlertasOtroColegio({ activo, puedeResolver }: { activo: boolean; puedeResolver: boolean }) {
  const { alertas, error, resolver } = useAlertasMias(activo);
  const [abierta, setAbierta] = useState<number | null>(null);
  const [nota, setNota] = useState('');

  if (!activo || alertas.length === 0) return null;

  return (
    <section className="border border-amber-300 bg-amber-50 rounded-lg p-3 space-y-2" aria-label="Alumnos matriculados en otro establecimiento">
      <h2 className="text-sm font-bold text-amber-900 flex items-center gap-2">
        <AlertTriangle size={16} aria-hidden="true" /> Alumnos matriculados en otro establecimiento ({alertas.length})
      </h2>
      <ul className="space-y-2">
        {alertas.map((a) => (
          <li key={a.id} className="text-sm text-amber-900">
            <p>
              <strong>{a.alumno}</strong> fue matriculado/a {a.anio} en {a.colegio_destino ?? 'otro establecimiento'} ({a.curso_destino ?? '—'}).
            </p>
            {puedeResolver && (abierta === a.id ? (
              <div className="mt-1 flex flex-wrap items-center gap-2">
                <label className="sr-only" htmlFor={`nota-alerta-${a.id}`}>Nota de gestión</label>
                <input
                  id={`nota-alerta-${a.id}`} value={nota} onChange={(e) => setNota(e.target.value)} maxLength={500}
                  placeholder="Qué se gestionó (mínimo 5 caracteres)"
                  className="border border-gray-300 rounded px-2 py-1 text-sm bg-white flex-1 min-w-[220px]"
                />
                <button
                  type="button"
                  onClick={async () => { if (await resolver(a.id, nota)) { setAbierta(null); setNota(''); } }}
                  className="text-xs font-semibold bg-[#25306B] text-white px-3 py-1.5 rounded"
                >Guardar</button>
                <button type="button" onClick={() => setAbierta(null)} className="text-xs text-gray-600 underline">Cancelar</button>
              </div>
            ) : (
              <button type="button" onClick={() => { setAbierta(a.id); setNota(''); }} className="mt-1 text-xs font-semibold text-[#006BB9] underline">
                Marcar gestionada
              </button>
            ))}
          </li>
        ))}
      </ul>
      {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
    </section>
  );
}
