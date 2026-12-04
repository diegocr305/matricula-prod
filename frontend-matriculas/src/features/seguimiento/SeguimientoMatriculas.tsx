import { Users } from 'lucide-react';
import { useSeguimientoMatriculas } from './hooks/useSeguimientoMatriculas';

const entradaClase = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';
const fechaCorta = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString('es-CL') : '—');

const ESTADOS = [
  { valor: '', texto: 'Todos' },
  { valor: 'abierta', texto: 'Abierta' },
  { valor: 'informativa', texto: 'Informativa' },
  { valor: 'resuelta', texto: 'Gestionada' },
];

/** Seguimiento de matrículas entre establecimientos (nivel central, solo lectura). */
export default function SeguimientoMatriculas() {
  const { anio, setAnio, estado, setEstado, duplicados, alertas, cargando, error } = useSeguimientoMatriculas();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-[#25306B] flex items-center gap-2">
          <Users size={22} aria-hidden="true" /> Seguimiento de matrículas entre establecimientos
        </h1>
        <div className="flex flex-wrap items-center gap-3">
          <label className="text-sm text-gray-700 flex items-center gap-2">
            Año
            <input type="number" min={2022} max={2100} value={anio} onChange={(e) => setAnio(Number(e.target.value) || anio)} className={`${entradaClase} w-24`} />
          </label>
          <label className="text-sm text-gray-700 flex items-center gap-2">
            Estado de la alerta
            <select value={estado} onChange={(e) => setEstado(e.target.value)} className={entradaClase}>
              {ESTADOS.map((e) => <option key={e.valor} value={e.valor}>{e.texto}</option>)}
            </select>
          </label>
        </div>
      </div>

      {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{error}</p>}
      {cargando && <p className="text-sm text-gray-500">Cargando…</p>}

      <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-3">
        <h2 className="font-bold text-blue-900">Alumnos con doble matrícula vigente ({duplicados.length})</h2>
        <p className="text-xs text-gray-500">Mismo alumno con matrícula Activa, Pendiente de retiro o Pendiente de firma en más de un establecimiento el mismo año. Es una consulta: el sistema no anula nada.</p>
        {duplicados.length === 0 ? (
          <p className="text-xs text-gray-400">No hay casos para el año seleccionado.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-gray-500 border-b">
              <tr><th className="py-1 pr-3 font-medium">Alumno</th><th className="py-1 pr-3 font-medium">RUN</th><th className="py-1 pr-3 font-medium">Matrículas vigentes</th></tr>
            </thead>
            <tbody>
              {duplicados.map((d) => (
                <tr key={`${d.id_estudiante}-${d.anio}`} className="border-b last:border-0 align-top">
                  <td className="py-1 pr-3">{d.alumno}</td>
                  <td className="py-1 pr-3">{d.run ?? '—'}</td>
                  <td className="py-1 pr-3">
                    <ul className="space-y-0.5">
                      {d.matriculas.map((m) => (
                        <li key={m.id_matricula}>{m.colegio ?? `Establecimiento ${m.id_establecimiento}`} · {m.curso ?? '—'} · {m.estado}</li>
                      ))}
                    </ul>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-3">
        <h2 className="font-bold text-blue-900">Alertas de matrícula en otro establecimiento ({alertas.length})</h2>
        {alertas.length === 0 ? (
          <p className="text-xs text-gray-400">No hay alertas con este filtro.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-gray-500 border-b">
              <tr>
                {['Fecha', 'Alumno', 'Colegio de origen', 'Colegio de destino', 'Estado', 'Nota de gestión'].map((t) => <th key={t} className="py-1 pr-3 font-medium">{t}</th>)}
              </tr>
            </thead>
            <tbody>
              {alertas.map((a) => (
                <tr key={a.id} className="border-b last:border-0 align-top">
                  <td className="py-1 pr-3">{fechaCorta(a.creada_en)}</td>
                  <td className="py-1 pr-3">{a.alumno}</td>
                  <td className="py-1 pr-3">{a.colegio_origen ?? a.id_establecimiento_origen}</td>
                  <td className="py-1 pr-3">{a.colegio_destino ?? a.id_establecimiento_destino} · {a.curso_destino ?? '—'}</td>
                  <td className="py-1 pr-3">{ESTADOS.find((e) => e.valor === a.estado)?.texto ?? a.estado}</td>
                  <td className="py-1 pr-3">{a.nota_resolucion ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
