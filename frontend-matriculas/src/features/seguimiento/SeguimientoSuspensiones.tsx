import { AlertTriangle, CalendarX, Download } from 'lucide-react';
import { useSeguimientoSuspensiones, type ColegioSeguimiento, type SuspensionSeguimiento } from './hooks/useSeguimientoSuspensiones';
import { ESTADOS_SUSPENSION } from '../academico/components/SuspensionesClases';
import type { EstadoSuspension } from '../academico/hooks/useConfiguracionCalendario';

const entradaClase = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';
const fechaCorta = (iso: string) => {
  const [a, m, d] = iso.split('-');
  return `${d}-${m}-${a}`;
};

function Insignia({ estado }: { estado: EstadoSuspension }) {
  const e = ESTADOS_SUSPENSION[estado];
  return <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${e.clase}`}>{e.texto}</span>;
}

function Tabla({ titulo, vacio, filas, columnas }: {
  titulo: string;
  vacio: string;
  filas: SuspensionSeguimiento[];
  columnas: { titulo: string; celda: (s: SuspensionSeguimiento) => React.ReactNode }[];
}) {
  return (
    <div>
      <h4 className="text-sm font-semibold text-gray-700 mb-1">{titulo} ({filas.length})</h4>
      {filas.length === 0 ? (
        <p className="text-xs text-gray-400">{vacio}</p>
      ) : (
        <table className="w-full text-sm">
          <thead className="text-left text-gray-500 border-b">
            <tr>{columnas.map((c) => <th key={c.titulo} className="py-1 pr-3 font-medium">{c.titulo}</th>)}</tr>
          </thead>
          <tbody>
            {filas.map((s) => (
              <tr key={s.id} className="border-b last:border-0 align-top">
                {columnas.map((c) => <td key={c.titulo} className="py-1 pr-3">{c.celda(s)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

const BASE = [
  { titulo: 'Día suspendido', celda: (s: SuspensionSeguimiento) => fechaCorta(s.fecha) },
  { titulo: 'Alcance', celda: (s: SuspensionSeguimiento) => s.alcance },
  { titulo: 'Motivo', celda: (s: SuspensionSeguimiento) => s.motivo },
];

function TarjetaColegio({ c }: { c: ColegioSeguimiento }) {
  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-bold text-blue-900">{c.nombre ?? `Establecimiento ${c.id_establecimiento}`} {c.rbd && <span className="text-gray-500 font-normal">· RBD {c.rbd}</span>}</h3>
        <div className="flex flex-wrap gap-3 text-xs text-gray-600">
          <span>En trámite: <strong>{c.conteos.en_tramite}</strong></span>
          <span>Autorizadas: <strong>{c.conteos.autorizada}</strong></span>
          <span>Rechazadas: <strong>{c.conteos.rechazada}</strong></span>
          {c.conteos.atrasadas > 0 && <span className="text-red-700 font-semibold">Atrasadas: {c.conteos.atrasadas}</span>}
        </div>
      </div>
      <Tabla
        titulo="Sin REX" vacio="Ninguna suspensión en trámite." filas={c.sin_rex}
        columnas={[
          ...BASE,
          { titulo: 'Oficio', celda: (s) => `${s.oficio_numero} (${fechaCorta(s.oficio_fecha)})` },
          {
            titulo: 'Días sin REX',
            celda: (s) => (
              <span className={s.atrasada ? 'text-red-700 font-semibold inline-flex items-center gap-1' : ''}>
                {s.atrasada && <AlertTriangle className="w-3 h-3" />}{s.dias_transcurridos}{s.atrasada ? ' · atrasada' : ''}
              </span>
            ),
          },
        ]}
      />
      <Tabla
        titulo="Rechazadas" vacio="Ninguna suspensión rechazada." filas={c.rechazadas}
        columnas={[...BASE, { titulo: 'Motivo del rechazo', celda: (s) => s.motivo_rechazo ?? '' }]}
      />
      <Tabla
        titulo="Recuperaciones pendientes" vacio="Sin recuperaciones pendientes." filas={c.recuperaciones_pendientes}
        columnas={[
          ...BASE,
          { titulo: 'Estado', celda: (s) => <Insignia estado={s.estado} /> },
          {
            titulo: 'Recuperación',
            celda: (s) => s.sin_recuperacion_registrada
              ? 'Sin recuperación registrada'
              : `${s.recuperaciones_registradas} registrada(s), ninguna realizada`,
          },
        ]}
      />
    </section>
  );
}

export default function SeguimientoSuspensiones() {
  const h = useSeguimientoSuspensiones();
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <CalendarX className="w-7 h-7 text-blue-900" />
          <div>
            <h1 className="text-2xl font-bold text-blue-900">Seguimiento de suspensiones de clases</h1>
            <p className="text-sm text-gray-500">
              Suspensiones por emergencia de los colegios: cuáles esperan la REX, cuáles se rechazaron y qué recuperaciones faltan. Solo lectura.
            </p>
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
          <select className={entradaClase} value={h.anio} onChange={(e) => h.setAnio(Number(e.target.value))}>
            {[2026, 2027, 2028].map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Colegio (ID del establecimiento)
          <input className={entradaClase} type="number" placeholder="Todos" value={h.colegio} onChange={(e) => h.setColegio(e.target.value)} />
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Estado
          <select className={entradaClase} value={h.estado} onChange={(e) => h.setEstado(e.target.value as EstadoSuspension | '')}>
            <option value="">Todos</option>
            <option value="en_tramite">En trámite</option>
            <option value="autorizada">Autorizada</option>
            <option value="rechazada">Rechazada</option>
          </select>
        </label>
      </div>

      {h.errorDescarga && <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 px-4 py-3 text-sm">{h.errorDescarga}</div>}
      {h.cargando && <p className="text-gray-500 text-sm">Cargando…</p>}
      {!h.cargando && h.error && <div className="bg-amber-50 border border-amber-200 rounded-xl p-5 text-amber-800 text-sm">{h.error}</div>}
      {h.datos && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            {[
              ['En trámite', h.datos.totales.en_tramite], ['Autorizadas', h.datos.totales.autorizada],
              ['Rechazadas', h.datos.totales.rechazada], ['Atrasadas (sin REX)', h.datos.totales.atrasadas],
              ['Sin recuperación registrada', h.datos.totales.sin_recuperacion],
            ].map(([titulo, valor]) => (
              <div key={String(titulo)} className="bg-white rounded-lg border border-gray-200 shadow-sm px-4 py-3">
                <p className="text-xs text-gray-500 font-medium">{titulo}</p>
                <p className="text-2xl font-bold text-[#25306B] tabular-nums">{valor}</p>
              </div>
            ))}
          </div>
          {h.datos.colegios.length === 0 && <p className="text-sm text-gray-400">No hay suspensiones registradas con esos filtros.</p>}
          {h.datos.colegios.map((c) => <TarjetaColegio key={c.id_establecimiento} c={c} />)}
        </>
      )}
    </div>
  );
}
