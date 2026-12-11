import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { PuntoCurva } from '../hooks/useVistaEjecutiva';

const fechaCorta = (iso: string) => iso.slice(0, 10).split('-').reverse().slice(0, 2).join('-');

/** Curva de avance diario (matriculados y firmadas por dia). Sin fotos diarias se muestra vacia con aviso. */
export default function CurvaAvance({ curva, disponible }: { curva: PuntoCurva[]; disponible: boolean }) {
  const vacia = !disponible || curva.length === 0;
  const datos = vacia ? [] : curva.map((p) => ({ ...p, dia: fechaCorta(p.fecha) }));
  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
      <h2 className="font-bold text-blue-900 mb-3">Avance diario</h2>
      <div className="relative h-64">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={datos} margin={{ top: 5, right: 16, left: 0, bottom: 5 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
            <XAxis dataKey="dia" tick={{ fontSize: 11 }} />
            <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
            <Tooltip />
            <Legend />
            <Line type="monotone" dataKey="matriculados" name="Matriculados" stroke="#1e3a8a" strokeWidth={2} dot={false} />
            <Line type="monotone" dataKey="firmadas" name="Firmadas" stroke="#059669" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
        {vacia && (
          <p className="absolute inset-0 flex items-center justify-center text-sm text-gray-500 pointer-events-none">
            Aún no hay fotos diarias
          </p>
        )}
      </div>
    </section>
  );
}
