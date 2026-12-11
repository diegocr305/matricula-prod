import { ArrowDown, ArrowUp, Download, Gauge } from 'lucide-react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import {
  ETIQUETA_ESTADO, useMonitoreoProcesoAnual, type ClaveOrden, type ColegioMonitoreo, type EstadoProceso, type Semaforo,
} from './hooks/useProcesoAnual';

const entrada = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';
const ESTADOS: EstadoProceso[] = ['no_iniciado', 'en_configuracion', 'activo', 'cerrado'];
const ETIQUETA_SAE = { cargada: 'Cargada', no_aplica: 'No aplica', pendiente: 'Pendiente' } as const;
const SEMAFORO: Record<Semaforo, { texto: string; punto: string; clase: string }> = {
  rojo: { texto: 'Rojo', punto: 'bg-red-500', clase: 'bg-red-50 text-red-800 border-red-200' },
  amarillo: { texto: 'Amarillo', punto: 'bg-yellow-400', clase: 'bg-yellow-50 text-yellow-800 border-yellow-200' },
  verde: { texto: 'Verde', punto: 'bg-green-500', clase: 'bg-green-50 text-green-800 border-green-200' },
};
const AYUDA_SEMAFORO =
  'Rojo: proceso no iniciado con alumnos, o activo sin movimiento en 3 días. Amarillo: avance de firmas menor a 30%. Verde: el resto.';

const COLUMNAS: { clave: ClaveOrden; titulo: string; ayuda?: string }[] = [
  { clave: 'semaforo', titulo: 'Semáforo', ayuda: AYUDA_SEMAFORO },
  { clave: 'nombre', titulo: 'Colegio' },
  { clave: 'estado', titulo: 'Proceso' },
  { clave: 'estructura', titulo: 'Estructura confirmada' },
  { clave: 'activacion', titulo: 'Activación' },
  { clave: 'sae', titulo: 'Lista SAE' },
  { clave: 'cursos', titulo: 'Cursos' },
  { clave: 'sin_capacidad', titulo: 'Sin capacidad', ayuda: 'Cursos de la estructura sin capacidad autorizada registrada.' },
  { clave: 'proyectados', titulo: 'Proyectados', ayuda: 'Alumnos esperados: continuidad + nuevos del SAE que aún no se matriculan (sin «se va»).' },
  { clave: 'nuevos_sae', titulo: 'Nuevos SAE sin matricular', ayuda: 'Nuevos asignados por el SAE que aún no tienen matrícula. «Sin datos» si el colegio no tiene lista SAE.' },
  { clave: 'avance_proyectado', titulo: '% avance', ayuda: 'Avance del proceso: matriculados / proyectados.' },
  { clave: 'ocupacion', titulo: '% ocupación', ayuda: 'Ocupación de las salas: matriculados / capacidad autorizada de la estructura.' },
  { clave: 'matriculados', titulo: 'Matriculados', ayuda: 'Matrícula vigente: firmadas y matrículas nuevas confirmadas. No incluye pre-matrículas por confirmar.' },
  { clave: 'por_confirmar', titulo: 'Por confirmar', ayuda: 'Pre-matrículas que el apoderado aún no confirma.' },
  { clave: 'pendientes', titulo: 'Pendientes firma', ayuda: 'Renovaciones y matrículas nuevas que esperan la firma del apoderado.' },
  { clave: 'firmadas_cu', titulo: 'Firmadas Clave Única' },
  { clave: 'firmadas_papel', titulo: 'Firmadas papel' },
  { clave: 'nuevas', titulo: 'Matrículas nuevas', ayuda: 'Alumnos sin matrícula del año anterior en el colegio.' },
  { clave: 'no_renueva', titulo: 'No renueva' },
  { clave: 'egresados', titulo: 'Egresados año anterior', ayuda: 'Egresados de la matrícula del año anterior que no continúan en el colegio.' },
  { clave: 'avance', titulo: '% avance firmas', ayuda: 'Firmadas / (por confirmar + pendientes de firma + firmadas).' },
  { clave: 'movimiento', titulo: 'Último movimiento', ayuda: 'Última matrícula o firma del año.' },
  { clave: 'accion', titulo: 'Acción sugerida' },
];

const fechaCorta = (iso: string | null) => (iso ? iso.slice(0, 10).split('-').reverse().join('-') : '—');

function Total({ titulo, valor, ayuda }: { titulo: string; valor: string | number; ayuda?: string }) {
  return (
    <div className="bg-white border border-gray-200 rounded-lg px-3 py-2" title={ayuda}>
      <p className="text-[11px] text-gray-500">{titulo}</p>
      <p className="text-lg font-bold text-blue-900 tabular-nums">{valor}</p>
    </div>
  );
}

/** Vista del nivel central (solo lectura): una fila por establecimiento con el estado del proceso, las firmas y la acción sugerida. */
export default function MonitoreoProcesoAnual() {
  const h = useMonitoreoProcesoAnual();
  const navigate = useNavigate();
  const ctx = useOutletContext<{ setColegioSeleccionado?: (id: string) => void }>() || {};
  const t = h.totales;

  const verDetalle = (c: ColegioMonitoreo) => {
    ctx.setColegioSeleccionado?.(String(c.id_establecimiento));
    navigate('/proceso-anual');
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Gauge className="w-7 h-7 text-blue-900" />
          <div>
            <h1 className="text-2xl font-bold text-blue-900">Monitoreo del proceso de matrícula</h1>
            <p className="text-sm text-gray-500">Estado del proceso, lista SAE, avance de firmas y acción sugerida de cada establecimiento. Solo lectura.</p>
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
          Buscar colegio o RBD
          <input className={`${entrada} w-56`} placeholder="Nombre o RBD" value={h.texto} onChange={(e) => h.setTexto(e.target.value)} />
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Proceso
          <select className={entrada} value={h.estado} onChange={(e) => h.setEstado(e.target.value as EstadoProceso | '')}>
            <option value="">Todos</option>
            {ESTADOS.map((s) => <option key={s} value={s}>{ETIQUETA_ESTADO[s].texto}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1" title={AYUDA_SEMAFORO}>
          Semáforo
          <select className={entrada} value={h.semaforo} onChange={(e) => h.setSemaforo(e.target.value as Semaforo | '')}>
            <option value="">Todos</option>
            {(Object.keys(SEMAFORO) as Semaforo[]).map((s) => <option key={s} value={s}>{SEMAFORO[s].texto}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-700 flex items-center gap-2 pb-2">
          <input type="checkbox" checked={h.soloAlertas} onChange={(e) => h.setSoloAlertas(e.target.checked)} />
          Solo con alertas críticas
        </label>
      </div>

      {h.error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{h.error}</p>}
      {h.errorDescarga && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{h.errorDescarga}</p>}

      {h.cargando ? <p className="text-sm text-gray-500">Cargando… el cálculo de los establecimientos puede tardar unos segundos.</p> : h.datos && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-2">
            <Total titulo="Establecimientos" valor={t.colegios} />
            <Total titulo="Matriculados" valor={t.matriculados} ayuda="Matrícula vigente (sin pre-matrículas por confirmar)." />
            <Total titulo="Por confirmar" valor={t.por_confirmar} />
            <Total titulo="Pendientes de firma" valor={t.pendientes_firma} />
            <Total titulo="Firmadas (CU / papel)" valor={`${t.firmadas_clave_unica} / ${t.firmadas_papel}`} />
            <Total titulo="% avance firmas" valor={`${t.pct_avance_firmas}%`} ayuda="Firmadas / (por confirmar + pendientes de firma + firmadas)." />
            <Total titulo="Cursos sin capacidad" valor={t.cursos_sin_capacidad} />
            <div className="bg-white border border-gray-200 rounded-lg px-3 py-2" title={AYUDA_SEMAFORO}>
              <p className="text-[11px] text-gray-500">Semáforo</p>
              <p className="text-lg font-bold tabular-nums">
                <span className="text-red-600">{t.por_semaforo.rojo}</span> / <span className="text-yellow-600">{t.por_semaforo.amarillo}</span> / <span className="text-green-600">{t.por_semaforo.verde}</span>
              </p>
            </div>
          </div>
          <p className="text-xs text-gray-500">
            Los totales corresponden a los establecimientos que muestra la tabla. Un alumno matriculado en dos colegios cuenta en cada uno.
          </p>

          {h.colegios.length === 0 ? <p className="text-sm text-gray-500">No hay establecimientos que coincidan con el filtro.</p> : (
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-4 overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-gray-500 border-b">
                  <tr>
                    {COLUMNAS.map((c) => (
                      <th key={c.clave} className="py-1 pr-3 font-medium whitespace-nowrap" title={c.ayuda}
                        aria-sort={h.orden.clave === c.clave ? (h.orden.asc ? 'ascending' : 'descending') : 'none'}>
                        <button type="button" className="inline-flex items-center gap-1 hover:text-blue-900" onClick={() => h.ordenarPor(c.clave)}>
                          {c.titulo}
                          {h.orden.clave === c.clave && (h.orden.asc ? <ArrowUp className="w-3 h-3" /> : <ArrowDown className="w-3 h-3" />)}
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {h.colegios.map((c) => {
                    const e = ETIQUETA_ESTADO[c.estado];
                    const s = SEMAFORO[c.semaforo];
                    return (
                      <tr key={c.id_establecimiento} className="border-b last:border-0">
                        <td className="py-1 pr-3">
                          <span className={`inline-flex items-center gap-1.5 text-xs font-semibold px-2 py-0.5 rounded-full border ${s.clase}`}>
                            <span className={`w-2 h-2 rounded-full ${s.punto}`} />{s.texto}
                          </span>
                        </td>
                        <td className="py-1 pr-3 font-semibold text-blue-900 min-w-[220px]">
                          {c.estado !== 'no_iniciado' ? (
                            <button type="button" className="text-left underline decoration-dotted hover:text-blue-700" title="Ver el proceso de este colegio" onClick={() => verDetalle(c)}>
                              {c.nombre ?? `Establecimiento ${c.id_establecimiento}`}
                            </button>
                          ) : (c.nombre ?? `Establecimiento ${c.id_establecimiento}`)}
                          {c.rbd && <span className="text-gray-500 font-normal"> · {c.rbd}</span>}
                        </td>
                        <td className="py-1 pr-3"><span className={`text-xs font-semibold px-2 py-0.5 rounded-full border whitespace-nowrap ${e.clase}`}>{e.texto}</span></td>
                        <td className="py-1 pr-3">{c.estructura_confirmada ? 'Sí' : 'No'}</td>
                        <td className="py-1 pr-3 whitespace-nowrap">{fechaCorta(c.fecha_activacion)}</td>
                        <td className={`py-1 pr-3 ${c.sae === 'pendiente' && c.requiere_proceso ? 'text-red-700 font-semibold' : ''}`}>{ETIQUETA_SAE[c.sae]}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.cursos_estructura}</td>
                        <td className={`py-1 pr-3 tabular-nums ${c.cursos_sin_capacidad > 0 ? 'text-red-700 font-semibold' : ''}`}>{c.cursos_sin_capacidad}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.proyectados}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.nuevos_sae_pendientes ?? <span className="text-gray-400" title="Sin lista SAE cargada">Sin datos</span>}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.pct_avance_proyectado === null ? <span className="text-gray-400" title="Sin proyectados">Sin datos</span> : `${c.pct_avance_proyectado}%`}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.pct_ocupacion === null ? <span className="text-gray-400" title="Sin capacidad registrada">Sin datos</span> : `${c.pct_ocupacion}%`}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.matriculados}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.por_confirmar}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.pendientes_firma}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.firmadas_clave_unica}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.firmadas_papel}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.matriculas_nuevas}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.no_renueva}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.egresados}</td>
                        <td className="py-1 pr-3 tabular-nums">{c.pct_avance_firmas}%</td>
                        <td className="py-1 pr-3 whitespace-nowrap">{fechaCorta(c.ultimo_movimiento)}</td>
                        <td className="py-1 pr-3 min-w-[200px]">{c.accion_sugerida}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
