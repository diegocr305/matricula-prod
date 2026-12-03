import { useEffect, useState } from 'react';
import { GraduationCap } from 'lucide-react';
import { useCalificacionesAlumno } from '../hooks/useCalificacionesAlumno';

const colorNota = (n: number | null) => (n === null ? 'text-gray-500' : n < 4 ? 'text-red-600' : 'text-gray-800');

/** Calificaciones finales por año del alumno (carga histórica SIGE). Nunca bloquea la ficha. */
export default function CalificacionesAlumno({ rut }: { rut?: string }) {
  const { anios, cargando, noDisponible, error } = useCalificacionesAlumno(rut);
  const [anioSel, setAnioSel] = useState<number | null>(null);

  useEffect(() => { setAnioSel(anios.length ? anios[0].anio : null); }, [anios]);
  const actual = anios.find((a) => a.anio === anioSel) ?? null;

  return (
    <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
      <div className="flex items-center justify-between mb-4 pb-4 border-b border-gray-100">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-purple-50 rounded-lg text-purple-600"><GraduationCap size={24} /></div>
          <div>
            <h2 className="text-lg font-bold text-gray-800">Calificaciones</h2>
            <p className="text-xs text-gray-400">Notas finales por año (SIGE)</p>
          </div>
        </div>
        {anios.length > 0 && (
          <select
            value={anioSel ?? ''}
            onChange={(e) => setAnioSel(Number(e.target.value))}
            aria-label="Año de las calificaciones"
            className="border border-gray-300 rounded-lg p-2 text-sm bg-white"
          >
            {anios.map((a) => <option key={a.anio} value={a.anio}>{a.anio}</option>)}
          </select>
        )}
      </div>

      {cargando && <p className="text-sm text-center text-gray-400 py-4">Cargando calificaciones…</p>}
      {!cargando && noDisponible && (
        <p className="text-sm text-center text-gray-400 py-4">Calificaciones no disponibles aún.</p>
      )}
      {!cargando && error && <p className="text-sm text-center text-red-600 py-4">{error}</p>}
      {!cargando && !noDisponible && !error && anios.length === 0 && (
        <p className="text-sm text-center text-gray-400 py-4">Sin calificaciones registradas</p>
      )}

      {actual && (
        <>
          <p className="text-xs text-gray-500 mb-2">Curso {actual.curso}</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase text-gray-500 border-b border-gray-100">
                  <th className="py-2 pr-2">Asignatura</th>
                  <th className="py-2 px-2 text-center">Nota</th>
                  <th className="py-2 px-2 text-center">Concepto</th>
                  <th className="py-2 pl-2 text-center">Eximido</th>
                </tr>
              </thead>
              <tbody>
                {actual.asignaturas.map((n) => (
                  <tr key={n.cod_subsector} className="border-b border-gray-50">
                    <td className="py-2 pr-2 text-gray-800">{n.asignatura}</td>
                    <td className={`py-2 px-2 text-center font-mono font-semibold ${colorNota(n.nota)}`}>
                      {n.nota !== null ? n.nota.toFixed(1) : '—'}
                    </td>
                    <td className="py-2 px-2 text-center">{n.concepto ?? '—'}</td>
                    <td className="py-2 pl-2 text-center">{n.eximido ? 'Sí' : '—'}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <td className="pt-3 pr-2 text-xs font-bold text-gray-600 uppercase">Promedio (solo notas numéricas)</td>
                  <td className={`pt-3 px-2 text-center font-mono font-bold ${colorNota(actual.promedio)}`}>
                    {actual.promedio !== null ? actual.promedio.toFixed(1) : '—'}
                  </td>
                  <td colSpan={2}></td>
                </tr>
              </tfoot>
            </table>
          </div>
        </>
      )}
    </div>
  );
}