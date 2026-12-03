import { Download, Gauge } from 'lucide-react';
import { useMonitoreoOferta } from './hooks/useMonitoreoOferta';
import { ETIQUETA_SEMAFORO, type SemaforoOferta } from './hooks/useOfertaColegio';

const entradaClase = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';
const SEMAFOROS: SemaforoOferta[] = ['sin_reconocimiento', 'sobre_capacidad', 'en_capacidad', 'ok', 'sin_datos'];

function Insignia({ semaforo }: { semaforo: SemaforoOferta }) {
  const e = ETIQUETA_SEMAFORO[semaforo];
  return <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border whitespace-nowrap ${e.clase}`}>{e.texto}</span>;
}

export default function MonitoreoOferta() {
  const h = useMonitoreoOferta();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Gauge className="w-7 h-7 text-blue-900" />
          <div>
            <h1 className="text-2xl font-bold text-blue-900">Monitoreo de oferta educativa</h1>
            <p className="text-sm text-gray-500">
              Reconocimiento oficial, capacidad, cupos y vacantes por colegio y curso, según lo que registra cada Director/a. Solo lectura.
            </p>
          </div>
        </div>
        <button
          className="inline-flex items-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800 disabled:opacity-50"
          onClick={h.exportar} disabled={!h.datos || h.datos.filas.length === 0}
        >
          <Download className="w-4 h-4" /> Exportar Excel
        </button>
      </div>

      <div className="flex flex-wrap gap-3 items-end">
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Año
          <select className={entradaClase} value={h.anio} onChange={(e) => h.setAnio(Number(e.target.value))}>
            {[2026, 2027, 2028].map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Colegio (ID del establecimiento)
          <input
            className={`${entradaClase} w-44`} inputMode="numeric" value={h.colegio} placeholder="Todos"
            onChange={(e) => h.setColegio(e.target.value.replace(/\D/g, ''))}
          />
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Estado
          <select className={entradaClase} value={h.semaforo} onChange={(e) => h.setSemaforo(e.target.value as SemaforoOferta | '')}>
            <option value="">Todos</option>
            {SEMAFOROS.map((s) => <option key={s} value={s}>{ETIQUETA_SEMAFORO[s].texto}</option>)}
          </select>
        </label>
      </div>

      {h.error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{h.error}</p>}
      {h.errorDescarga && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{h.errorDescarga}</p>}

      {h.cargando ? (
        <p className="text-sm text-gray-500">Cargando…</p>
      ) : h.datos && (
        <>
          <div className="flex flex-wrap gap-2">
            {SEMAFOROS.map((s) => (
              <div key={s} className="bg-white border border-gray-200 rounded-lg px-3 py-2 text-sm">
                <Insignia semaforo={s} /> <strong className="ml-1">{h.datos!.conteos[s] ?? 0}</strong>
              </div>
            ))}
          </div>

          {h.datos.colegios.length === 0 ? (
            <p className="text-sm text-gray-500">No hay cursos que coincidan con el filtro.</p>
          ) : h.datos.colegios.map((c) => (
            <section key={c.id_establecimiento} className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-bold text-blue-900">
                  {c.nombre ?? `Establecimiento ${c.id_establecimiento}`} {c.rbd && <span className="text-gray-500 font-normal">· RBD {c.rbd}</span>}
                </h3>
                <div className="flex flex-wrap gap-3 text-xs text-gray-600">
                  <span>Cursos: <strong>{c.cursos}</strong></span>
                  <span>Matriculados: <strong>{c.matriculados}</strong></span>
                  <span>En proceso: <strong>{c.en_proceso}</strong></span>
                  <span>Vacantes: <strong>{c.vacantes}</strong></span>
                </div>
              </div>
              <table className="w-full text-sm">
                <thead className="text-left text-gray-500 border-b">
                  <tr>
                    <th className="py-1 pr-3 font-medium">Curso</th>
                    <th className="py-1 pr-3 font-medium">Reconocimiento</th>
                    <th className="py-1 pr-3 font-medium">Capacidad</th>
                    <th className="py-1 pr-3 font-medium">Cupos</th>
                    <th className="py-1 pr-3 font-medium">Matriculados</th>
                    <th className="py-1 pr-3 font-medium">En proceso</th>
                    <th className="py-1 pr-3 font-medium">Vacantes</th>
                    <th className="py-1 pr-3 font-medium">Estado</th>
                  </tr>
                </thead>
                <tbody>
                  {h.datos!.filas.filter((f) => f.id_establecimiento === c.id_establecimiento).map((f) => (
                    <tr key={`${f.cod_tipo_ensenanza}-${f.cod_grado}-${f.letra}`} className="border-b last:border-0">
                      <td className="py-1 pr-3 font-semibold text-blue-900">{f.curso_etiqueta}</td>
                      <td className="py-1 pr-3">
                        {f.reconocimiento_oficial === null ? 'Sin registrar' : f.reconocimiento_oficial ? `Sí${f.rex_reconocimiento_numero ? ` (${f.rex_reconocimiento_numero})` : ''}` : 'No'}
                      </td>
                      <td className="py-1 pr-3">{f.capacidad_autorizada ?? '—'}</td>
                      <td className="py-1 pr-3">{f.cupos_ofrecidos ?? '—'}</td>
                      <td className="py-1 pr-3">{f.matriculados}</td>
                      <td className="py-1 pr-3">{f.en_proceso}</td>
                      <td className={`py-1 pr-3 font-semibold ${f.vacantes !== null && f.vacantes < 0 ? 'text-red-700' : ''}`}>{f.vacantes ?? '—'}</td>
                      <td className="py-1 pr-3"><Insignia semaforo={f.semaforo} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ))}
        </>
      )}
    </div>
  );
}
