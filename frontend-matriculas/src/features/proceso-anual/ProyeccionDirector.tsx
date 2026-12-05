import { Fragment, useState } from 'react';
import { AlertTriangle, Info } from 'lucide-react';
import {
  ANIO_PROCESO, CLASE_NIVEL, ETIQUETA_ESTADO_GRADO, ORDEN_NIVEL, useAccionesProceso,
  type Avance, type GradoProyeccion, type Proyeccion,
} from './hooks/useProcesoAnual';

const entrada = 'border border-gray-300 rounded-lg px-2 py-1 text-sm bg-white';

const pct = (parte: number, total: number) => (total > 0 ? Math.min(100, Math.round((parte / total) * 100)) : 0);

function BarraAvance({ avance }: { avance: Avance }) {
  const filas: [string, number, string][] = [
    ['Matriculados', avance.matriculados, 'bg-blue-700'],
    ['Pendientes de firma', avance.confirmados, 'bg-yellow-500'],
    ['Firmados', avance.firmados, 'bg-green-600'],
  ];
  return (
    <div className="space-y-1 min-w-[160px]">
      {filas.map(([nombre, valor, color]) => (
        <div key={nombre} className="text-xs text-gray-600">
          <div className="flex justify-between"><span>{nombre}</span><span className="tabular-nums">{valor} / {avance.proyectado}</span></div>
          <div className="h-1.5 bg-gray-200 rounded"><div className={`h-1.5 rounded ${color}`} style={{ width: `${pct(valor, avance.proyectado)}%` }} /></div>
        </div>
      ))}
    </div>
  );
}

function Reasignacion({ grado, colegio, onCambio }: { grado: GradoProyeccion; colegio: string; onCambio: () => void }) {
  const acciones = useAccionesProceso(colegio);
  const letras = grado.cursos.map((c) => c.letra);
  const [origen, setOrigen] = useState(letras[0] ?? '');
  const [destino, setDestino] = useState('');
  const [vista, setVista] = useState<{ cantidad: number; curso_destino: string } | null>(null);

  const previsualizar = async () => {
    setVista(null);
    const r = await acciones.reasignar(grado.cod_tipo_ensenanza, grado.cod_grado, origen, destino, false);
    if (r) setVista({ cantidad: r.cantidad, curso_destino: r.curso_destino });
  };
  const aplicar = async () => {
    const r = await acciones.reasignar(grado.cod_tipo_ensenanza, grado.cod_grado, origen, destino, true);
    if (r) { setVista(null); onCambio(); }
  };

  return (
    <div className="bg-gray-50 border border-gray-200 rounded-lg p-3 space-y-2">
      <p className="text-xs text-gray-600">
        Mueva las pre-matrículas «Por renovar» de una letra a otra. Las matrículas ya confirmadas o firmadas no se tocan.
      </p>
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-xs text-gray-600 flex flex-col gap-1">
          Desde la letra
          <select className={entrada} value={origen} onChange={(e) => { setOrigen(e.target.value); setVista(null); }}>
            {letras.map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
        </label>
        <label className="text-xs text-gray-600 flex flex-col gap-1">
          Hacia la letra
          <select className={entrada} value={destino} onChange={(e) => { setDestino(e.target.value); setVista(null); }}>
            <option value="">Elija…</option>
            {letras.filter((l) => l !== origen).map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
        </label>
        <button className="border border-blue-900 text-blue-900 px-3 py-1.5 rounded-lg text-sm font-semibold disabled:opacity-50" disabled={!origen || !destino || acciones.trabajando} onClick={previsualizar}>
          Ver cuántos se mueven
        </button>
      </div>
      {vista && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span>Se moverán <strong>{vista.cantidad}</strong> pre-matrícula(s) a <strong>{vista.curso_destino}</strong>.</span>
          {vista.cantidad > 0 && (
            <button className="bg-blue-900 text-white px-3 py-1.5 rounded-lg text-sm font-semibold disabled:opacity-50" disabled={acciones.trabajando} onClick={aplicar}>
              Confirmar el cambio
            </button>
          )}
        </div>
      )}
      {acciones.error && <p role="alert" className="text-sm text-red-700">{acciones.error}</p>}
    </div>
  );
}

interface Props {
  proyeccion: Proyeccion | null;
  /** Mensaje del servidor si la proyección no está disponible (por ejemplo 503 sin migración). */
  error: string;
  colegio: string;
  puedeReasignar: boolean;
  onCambio: () => void;
}

/** Proyectado vs real por grado y curso, avance de matrícula, alertas (críticas primero) y reasignación masiva por letra. */
export default function ProyeccionDirector({ proyeccion, error, colegio, puedeReasignar, onCambio }: Props) {
  const [abierto, setAbierto] = useState<string | null>(null);
  if (error && !proyeccion) {
    return <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{error}</p>;
  }
  if (!proyeccion) return null;
  const alertas = [...proyeccion.alertas].sort((a, b) => ORDEN_NIVEL[a.nivel] - ORDEN_NIVEL[b.nivel]);
  const t = proyeccion.totales;

  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-4">
      <div>
        <h2 className="font-bold text-blue-900">Proyección {ANIO_PROCESO}: demanda y cupos</h2>
        <p className="text-sm text-gray-500">
          Demanda = alumnos que continúan + alumnos nuevos del SAE que aún no se matriculan.
          {!proyeccion.sae.aplicable || proyeccion.sae.no_aplica
            ? ' El SAE no aplica a este colegio.'
            : !proyeccion.sae.lista_cargada && ' Falta cargar la lista del SAE: la demanda de alumnos nuevos no está incluida.'}
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          ['Continúan', t.continuidad], ['Nuevos (SAE)', t.nuevos_sae], ['Demanda total', t.demanda], ['Cupos ofrecidos', t.oferta],
        ].map(([titulo, valor]) => (
          <div key={titulo as string} className="border border-gray-200 rounded-lg px-3 py-2">
            <p className="text-xs text-gray-500">{titulo}</p>
            <p className="text-xl font-bold text-blue-900 tabular-nums">{(valor as number).toLocaleString('es-CL')}</p>
          </div>
        ))}
      </div>
      <p className={`text-sm font-semibold ${t.diferencia < 0 ? 'text-red-700' : 'text-gray-700'}`}>
        {t.diferencia < 0 ? `Faltan ${-t.diferencia} cupo(s) para cubrir la demanda.` : `Sobran ${t.diferencia} cupo(s) sobre la demanda.`}
      </p>

      {alertas.length > 0 && (
        <ul className="space-y-1" aria-label="Alertas del proceso">
          {alertas.map((a) => (
            <li key={a.codigo} className={`flex items-start gap-2 text-sm border rounded-lg px-3 py-2 ${CLASE_NIVEL[a.nivel]}`}>
              {a.nivel === 'info' ? <Info className="w-4 h-4 mt-0.5 shrink-0" /> : <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />}
              <span>{a.texto}{a.cantidad > 0 && <strong className="ml-1">({a.cantidad})</strong>}</span>
            </li>
          ))}
        </ul>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-gray-500 border-b">
            <tr>
              <th className="py-1 pr-3 font-medium">Grado</th>
              <th className="py-1 pr-3 font-medium">Continúan</th>
              <th className="py-1 pr-3 font-medium">Nuevos SAE</th>
              <th className="py-1 pr-3 font-medium">Demanda</th>
              <th className="py-1 pr-3 font-medium">Cupos</th>
              <th className="py-1 pr-3 font-medium">Diferencia</th>
              <th className="py-1 pr-3 font-medium">Estado</th>
              <th className="py-1 pr-3 font-medium">Avance</th>
            </tr>
          </thead>
          <tbody>
            {proyeccion.grados.map((g) => {
              const clave = `${g.cod_tipo_ensenanza}-${g.cod_grado}`;
              const e = ETIQUETA_ESTADO_GRADO[g.estado];
              return (
                <Fragment key={clave}>
                  <tr className="border-b align-top">
                    <td className="py-2 pr-3 font-semibold text-blue-900">
                      <button className="underline text-left" aria-expanded={abierto === clave} onClick={() => setAbierto(abierto === clave ? null : clave)}>
                        {g.etiqueta}
                      </button>
                    </td>
                    <td className="py-2 pr-3 tabular-nums">{g.continuidad}</td>
                    <td className="py-2 pr-3 tabular-nums">{g.nuevos_sae}</td>
                    <td className="py-2 pr-3 tabular-nums font-semibold">{g.demanda}</td>
                    <td className="py-2 pr-3 tabular-nums">{g.oferta}</td>
                    <td className={`py-2 pr-3 tabular-nums font-semibold ${g.diferencia < 0 ? 'text-red-700' : ''}`}>{g.diferencia}</td>
                    <td className="py-2 pr-3">
                      <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border whitespace-nowrap ${e.clase}`}>{e.texto}</span>
                      {g.curso_de_mas && <span className="block text-xs text-yellow-800 mt-1">Un curso podría no ser necesario</span>}
                    </td>
                    <td className="py-2 pr-3"><BarraAvance avance={g.avance} /></td>
                  </tr>
                  {abierto === clave && (
                    <tr key={`${clave}-detalle`} className="border-b bg-gray-50">
                      <td colSpan={8} className="p-3 space-y-3">
                        <table className="w-full text-xs">
                          <thead className="text-left text-gray-500">
                            <tr><th className="pr-3">Curso</th><th className="pr-3">Capacidad</th><th className="pr-3">Cupos</th><th className="pr-3">Matriculados</th><th className="pr-3">En proceso</th></tr>
                          </thead>
                          <tbody>
                            {g.cursos.map((c) => (
                              <tr key={c.letra}>
                                <td className="pr-3 font-semibold">{c.etiqueta}</td>
                                <td className="pr-3">{c.capacidad ?? '—'}</td>
                                <td className="pr-3">{c.cupos ?? '—'}</td>
                                <td className="pr-3">{c.matriculados}</td>
                                <td className="pr-3">{c.en_proceso}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                        {puedeReasignar && g.cursos.length > 1 && <Reasignacion grado={g} colegio={colegio} onCambio={onCambio} />}
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
