import { Download, Gauge } from 'lucide-react';
import {
  ETIQUETA_ESTADO, ETIQUETA_ESTADO_GRADO, useMonitoreoProcesoAnual, type EstadoProceso,
} from './hooks/useProcesoAnual';

const entrada = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';
const ESTADOS: EstadoProceso[] = ['no_iniciado', 'en_configuracion', 'activo', 'cerrado'];
const ETIQUETA_SAE = { cargada: 'Cargada', no_aplica: 'No aplica', pendiente: 'Sin lista' } as const;

/** Vista del nivel central (solo lectura): estado del proceso anual de cada colegio, demanda vs cupos, avance y alertas. */
export default function MonitoreoProcesoAnual() {
  const h = useMonitoreoProcesoAnual();
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Gauge className="w-7 h-7 text-blue-900" />
          <div>
            <h1 className="text-2xl font-bold text-blue-900">Monitoreo del proceso de matrícula</h1>
            <p className="text-sm text-gray-500">Activación, lista SAE, demanda proyectada contra cupos y avance por colegio. Solo lectura.</p>
          </div>
        </div>
        <button
          className="inline-flex items-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800 disabled:opacity-50"
          onClick={h.exportar} disabled={!h.datos || h.datos.colegios.length === 0}
        >
          <Download className="w-4 h-4" /> Exportar Excel
        </button>
      </div>

      <div className="flex flex-wrap gap-3 items-end">
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Año
          <select className={entrada} value={h.anio} onChange={(e) => h.setAnio(Number(e.target.value))}>
            {[2026, 2027, 2028].map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Colegio (ID del establecimiento)
          <input className={`${entrada} w-44`} inputMode="numeric" placeholder="Todos" value={h.colegio} onChange={(e) => h.setColegio(e.target.value.replace(/\D/g, ''))} />
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Estado
          <select className={entrada} value={h.estado} onChange={(e) => h.setEstado(e.target.value as EstadoProceso | '')}>
            <option value="">Todos</option>
            {ESTADOS.map((s) => <option key={s} value={s}>{ETIQUETA_ESTADO[s].texto}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-700 flex items-center gap-2 pb-2">
          <input type="checkbox" checked={h.soloAlertas} onChange={(e) => h.setSoloAlertas(e.target.checked)} />
          Solo con alertas críticas
        </label>
      </div>

      {h.error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{h.error}</p>}
      {h.errorDescarga && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{h.errorDescarga}</p>}

      {h.cargando ? <p className="text-sm text-gray-500">Cargando…</p> : h.datos && (
        <>
          <div className="flex flex-wrap gap-2 text-sm">
            {ESTADOS.map((s) => (
              <div key={s} className="bg-white border border-gray-200 rounded-lg px-3 py-2">
                <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${ETIQUETA_ESTADO[s].clase}`}>{ETIQUETA_ESTADO[s].texto}</span>
                <strong className="ml-2">{h.datos!.por_estado[s] ?? 0}</strong>
              </div>
            ))}
            <div className="bg-white border border-gray-200 rounded-lg px-3 py-2">Sin lista SAE <strong className="ml-1">{h.datos.sin_lista_sae}</strong></div>
            <div className="bg-white border border-gray-200 rounded-lg px-3 py-2">Con déficit de cupos <strong className="ml-1">{h.datos.con_deficit}</strong></div>
          </div>

          {h.colegios.length === 0 ? <p className="text-sm text-gray-500">No hay colegios que coincidan con el filtro.</p> : (
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-4 overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-gray-500 border-b">
                  <tr>
                    <th className="py-1 pr-3 font-medium">Colegio</th>
                    <th className="py-1 pr-3 font-medium">Estado</th>
                    <th className="py-1 pr-3 font-medium">SAE</th>
                    <th className="py-1 pr-3 font-medium">Demanda</th>
                    <th className="py-1 pr-3 font-medium">Cupos</th>
                    <th className="py-1 pr-3 font-medium">Diferencia</th>
                    <th className="py-1 pr-3 font-medium">Cupos vs demanda</th>
                    <th className="py-1 pr-3 font-medium">Matric.</th>
                    <th className="py-1 pr-3 font-medium">Confirm.</th>
                    <th className="py-1 pr-3 font-medium">Firm.</th>
                    <th className="py-1 pr-3 font-medium">Alertas</th>
                    <th className="py-1 pr-3 font-medium">Pasos pend.</th>
                  </tr>
                </thead>
                <tbody>
                  {h.colegios.map((c) => {
                    const e = ETIQUETA_ESTADO[c.estado];
                    const g = c.estado_proyeccion ? ETIQUETA_ESTADO_GRADO[c.estado_proyeccion] : null;
                    return (
                      <tr key={c.id_establecimiento} className="border-b last:border-0">
                        <td className="py-1 pr-3 font-semibold text-blue-900">{c.nombre ?? `Establecimiento ${c.id_establecimiento}`}{c.rbd && <span className="text-gray-500 font-normal"> · {c.rbd}</span>}</td>
                        <td className="py-1 pr-3"><span className={`text-xs font-semibold px-2 py-0.5 rounded-full border whitespace-nowrap ${e.clase}`}>{e.texto}</span></td>
                        <td className="py-1 pr-3">{ETIQUETA_SAE[c.sae]}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.demanda}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.oferta}</td>
                        <td className={`py-1 pr-3 tabular-nums font-semibold ${c.diferencia < 0 ? 'text-red-700' : ''}`}>{c.diferencia}</td>
                        <td className="py-1 pr-3">{g ? <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border whitespace-nowrap ${g.clase}`}>{g.texto}</span> : '—'}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.pct_matriculados}%</td>
                        <td className="py-1 pr-3 tabular-nums">{c.pct_confirmados}%</td>
                        <td className="py-1 pr-3 tabular-nums">{c.pct_firmados}%</td>
                        <td className="py-1 pr-3 whitespace-nowrap">
                          <span className="text-red-700 font-semibold">{c.alertas.critica}</span> / <span className="text-yellow-700">{c.alertas.advertencia}</span> / <span className="text-blue-700">{c.alertas.info}</span>
                        </td>
                        <td className="py-1 pr-3 tabular-nums">{c.pasos_pendientes}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <p className="text-xs text-gray-500 mt-2">Alertas: críticas / advertencias / informativas.</p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
