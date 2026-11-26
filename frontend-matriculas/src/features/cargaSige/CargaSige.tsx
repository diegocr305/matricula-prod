import React, { useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, ClipboardList, Download, FileSpreadsheet, Loader2, RotateCcw, ShieldAlert, Trash2, UploadCloud, X } from 'lucide-react';
import Stepper from '../../components/Stepper';
import { useCargaSige } from './hooks/useCargaSige';
import type { ColegioTrabajo, EstadoColegio, FilaRevisar } from './hooks/useCargaSige';

const ACCIONES: Record<string, string> = {
  MATRICULA_NUEVA: 'Matrículas nuevas', ESTUDIANTE_NUEVO: 'Alumnos nuevos', MATRICULA_RETIRO: 'Retiros', MATRICULA_REACTIVAR: 'Reactivaciones', MATRICULA_CURSO: 'Cambios de curso',
  MATRICULA_COMPLETAR: 'Matrículas completadas', ESTUDIANTE_COMPLETAR: 'Fichas de alumno completadas', APODERADO_NUEVO: 'Apoderados nuevos',
  APODERADO_VINCULAR: 'Apoderados vinculados', APODERADO_COMPLETAR: 'Apoderados completados', FICHA_NUEVA: 'Fichas de salud nuevas',
  FICHA_COMPLETAR: 'Fichas de salud completadas',
};
const REVISAR: Record<string, string> = {
  SOLO_PLANILLA: 'Solo en la planilla (no están en SIGE)', SOLO_RGM: 'Solo en el RGM (no están en SIGE)',
  REACTIVACION: 'Retirados en el RGM y vigentes en SIGE', APODERADO_RUT_PENDIENTE: 'Apoderados sin RUT (identificador provisorio)',
  RUT_PROVISORIO: 'Apoderados con RUT provisorio (IPA)', APODERADO_DISTINTO: 'Apoderado distinto al guardado',
  IDENTIDAD_DISTINTA: 'Nombre o fecha de nacimiento distintos', PROTEGIDO_RETIRO: 'Retiros no aplicados (colegio protegido)',
  PROTEGIDO_CURSO: 'Cursos no cambiados (colegio protegido)', VIGENTE_EN_OTRO_COLEGIO: 'Vigentes también en otro colegio',
  SIN_FECHA_NACIMIENTO: 'Sin fecha de nacimiento (se crea con 1900-01-01)',
};
const ESTADOS: Record<EstadoColegio, { texto: string; clase: string }> = {
  PENDIENTE: { texto: 'Pendiente', clase: 'bg-gray-100 text-gray-600' },
  ANALIZANDO: { texto: 'Analizando…', clase: 'bg-blue-50 text-blue-700' },
  ANALIZADO: { texto: 'Listo para aplicar', clase: 'bg-amber-50 text-amber-700' },
  APLICANDO: { texto: 'Aplicando…', clase: 'bg-blue-50 text-blue-700' },
  APLICADO: { texto: 'Aplicado', clase: 'bg-green-50 text-green-700' },
  ERROR: { texto: 'Con error', clase: 'bg-red-50 text-red-700' },
};
const suma = (o?: Record<string, number>) => Object.values(o || {}).reduce((a, b) => a + b, 0);
const mb = (n: number) => `${(n / 1024 / 1024).toFixed(1)} MB`;

export default function CargaSige() {
  const c = useCargaSige();
  const [seleccion, setSeleccion] = useState<File[]>([]);
  const [arrastrando, setArrastrando] = useState(false);
  const [confirmar, setConfirmar] = useState<{ titulo: string; texto: string; accion: () => void } | null>(null);
  const [lista, setLista] = useState<{ rbd: string; total: number; filas: FilaRevisar[] } | null>(null);
  const entrada = useRef<HTMLInputElement>(null);

  if (!c.permiso) return <div className="p-10 text-center text-gray-500"><Loader2 className="inline animate-spin mr-2" size={18} />Cargando…</div>;
  if (!c.permiso.permitido) {
    return (
      <div className="max-w-xl mx-auto mt-16 bg-white rounded-xl border border-gray-200 shadow-sm p-10 text-center">
        <ShieldAlert className="mx-auto text-red-500 mb-3" size={40} />
        <h1 className="text-xl font-bold text-[#25306B] mb-2">Módulo exclusivo del equipo de TI</h1>
        <p className="text-sm text-gray-600">Tu usuario no tiene permiso para cargar nóminas SIGE.</p>
      </div>
    );
  }

  const t = c.trabajo;
  const enProceso = !!t && ['CLASIFICANDO', 'ANALIZANDO', 'APLICANDO'].includes(t.estado);
  const paso = !t || t.estado === 'SUBIENDO' ? 1 : enProceso && t.estado !== 'APLICANDO' ? 2 : 3;
  const agregar = (archivos: FileList | File[]) => {
    const nuevos = Array.from(archivos).filter((f) => /\.(xls|xlsx)$/i.test(f.name));
    setSeleccion((prev) => [...prev, ...nuevos.filter((n) => !prev.some((p) => p.name === n.name && p.size === n.size))]);
  };
  const colegios = t ? Object.entries(t.colegios).sort((a, b) => a[0].length - b[0].length || a[0].localeCompare(b[0])) : [];
  const pendientes = colegios.filter(([, x]) => x.estado === 'ANALIZADO').map(([rbd]) => rbd);
  const problemas = (t?.archivos || []).filter((a) => a.estado === 'NO_VALIDO' || a.estado === 'SIN_COLEGIO');
  const pct = t && t.progreso.total ? Math.round((t.progreso.hecho / t.progreso.total) * 100) : 0;

  const pedirAplicar = (rbds: string[]) => {
    const total = rbds.reduce((n, r) => n + (t?.colegios[r].resumen?.cambios || 0), 0);
    setConfirmar({
      titulo: rbds.length === 1 ? `Aplicar la carga de ${t?.colegios[rbds[0]].nombre || rbds[0]}` : `Aplicar ${rbds.length} colegios`,
      texto: `Se guardarán aproximadamente ${total.toLocaleString('es-CL')} cambios en la base de datos. Cada cambio queda registrado y la carga se puede revertir desde el historial.`,
      accion: () => c.aplicar(rbds),
    });
  };
  const abrirLista = async (rbd: string) => { try { setLista({ rbd, ...(await c.verLista(rbd)) }); } catch (e: any) { c.setError(e.message); } };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#25306B]">Carga SIGE</h1>
        <p className="text-sm text-gray-600">Sube las nóminas de SIGE y las planillas de los colegios. Primero se simula con los datos reales; nada se guarda hasta que apliques cada colegio.</p>
      </div>

      <Stepper pasoActual={paso} pasos={[{ titulo: 'Subir archivos', descripcion: 'Nóminas y planillas' }, { titulo: 'Análisis', descripcion: 'Simulación sin guardar' }, { titulo: 'Revisar y aplicar', descripcion: 'Por colegio' }]} />

      {c.error && (
        <div className="flex items-start gap-3 p-4 rounded-lg bg-red-50 border border-red-200 text-sm text-red-800">
          <AlertTriangle size={18} className="shrink-0 mt-0.5" /><span className="flex-1">{c.error}</span>
          <button onClick={() => c.setError('')}><X size={16} /></button>
        </div>
      )}

      {/* PASO 1 */}
      {paso === 1 && (
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 space-y-4">
          <div
            onDragOver={(e) => { e.preventDefault(); setArrastrando(true); }} onDragLeave={() => setArrastrando(false)}
            onDrop={(e) => { e.preventDefault(); setArrastrando(false); agregar(e.dataTransfer.files); }}
            onClick={() => entrada.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-10 text-center transition-colors ${arrastrando ? 'border-[#006BB9] bg-blue-50' : 'border-gray-300 hover:border-[#006BB9]'}`}>
            <UploadCloud className="mx-auto text-[#006BB9] mb-2" size={36} />
            <p className="font-semibold text-[#25306B]">Arrastra aquí los archivos o haz clic para elegirlos</p>
            <p className="text-xs text-gray-500 mt-1">Nóminas SIGE (.xls) y planillas de los colegios (.xlsx). Puedes subir varios colegios a la vez.</p>
            <input ref={entrada} type="file" multiple accept=".xls,.xlsx" className="hidden" onChange={(e) => { if (e.target.files) agregar(e.target.files); e.target.value = ''; }} />
          </div>
          {seleccion.length > 0 && (
            <>
              <ul className="divide-y divide-gray-100 border border-gray-200 rounded-lg max-h-72 overflow-auto text-sm">
                {seleccion.map((f, i) => (
                  <li key={i} className="flex items-center gap-3 px-3 py-2">
                    <FileSpreadsheet size={16} className={/\.xls$/i.test(f.name) ? 'text-blue-600' : 'text-green-600'} />
                    <span className="flex-1 truncate">{f.name}</span>
                    <span className="text-xs text-gray-400">{/\.xls$/i.test(f.name) ? 'Nómina SIGE' : 'Planilla'} · {mb(f.size)}</span>
                    <button onClick={() => setSeleccion(seleccion.filter((_, j) => j !== i))} className="text-gray-400 hover:text-red-600"><Trash2 size={14} /></button>
                  </li>
                ))}
              </ul>
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">{seleccion.length} archivo(s) · {seleccion.filter((f) => /\.xls$/i.test(f.name)).length} nómina(s) SIGE · {seleccion.filter((f) => /\.xlsx$/i.test(f.name)).length} planilla(s)</span>
                <button disabled={c.ocupado} onClick={async () => { await c.subirYAnalizar(seleccion); setSeleccion([]); }}
                  className="px-5 py-2 rounded-lg bg-[#006BB9] text-white font-semibold hover:bg-[#25306B] disabled:opacity-50">
                  {c.subida ? `Subiendo ${c.subida.hecho + 1} de ${c.subida.total}…` : 'Subir y analizar'}
                </button>
              </div>
            </>
          )}
        </div>
      )}

      {/* PASO 2 */}
      {paso === 2 && t && (
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-8 text-center space-y-3">
          <Loader2 className="mx-auto animate-spin text-[#006BB9]" size={32} />
          <p className="font-semibold text-[#25306B]">{t.mensaje || 'Analizando…'}</p>
          {t.progreso.total > 0 && (
            <>
              <div className="h-2 bg-gray-100 rounded-full overflow-hidden max-w-md mx-auto"><div className="h-full bg-[#006BB9] transition-all" style={{ width: `${pct}%` }} /></div>
              <p className="text-xs text-gray-500">{t.progreso.hecho} de {t.progreso.total} colegios{t.progreso.actual ? ` · ahora RBD ${t.progreso.actual}` : ''}</p>
            </>
          )}
        </div>
      )}

      {/* PASO 3 */}
      {paso === 3 && t && (
        <>
          {t.estado === 'ERROR' && (
            <div className="p-4 rounded-lg bg-red-50 border border-red-200 text-sm text-red-800">{t.mensaje}
              <button onClick={c.nuevoTrabajo} className="ml-3 underline">Empezar de nuevo</button></div>
          )}
          {t.mensaje && t.estado !== 'ERROR' && <p className="text-sm text-gray-600">{t.mensaje}{t.anio ? ` · Año escolar ${t.anio}` : ''}</p>}
          {problemas.length > 0 && (
            <div className="p-4 rounded-lg bg-amber-50 border border-amber-200 text-sm text-amber-900">
              <p className="font-semibold mb-1">Archivos que no se pudieron usar</p>
              <ul className="list-disc ml-5">{problemas.map((a, i) => <li key={i}><b>{a.nombre}</b>: {a.motivo}</li>)}</ul>
            </div>
          )}
          {t.estado === 'APLICANDO' && (
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 flex items-center gap-4">
              <Loader2 className="animate-spin text-[#006BB9]" size={24} />
              <div className="flex-1"><p className="font-semibold text-[#25306B]">Aplicando… {t.progreso.actual ? `RBD ${t.progreso.actual}` : ''}</p>
                <div className="h-2 bg-gray-100 rounded-full overflow-hidden mt-2"><div className="h-full bg-[#006BB9] transition-all" style={{ width: `${pct}%` }} /></div></div>
            </div>
          )}
          <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3 border-b border-gray-100">
              <h2 className="font-bold text-[#25306B]">Colegios ({colegios.length})</h2>
              <div className="flex items-center gap-3">
                <button disabled={!c.permiso.puede_aplicar_todos || pendientes.length < 2 || t.estado !== 'LISTO' || c.ocupado} onClick={() => pedirAplicar(pendientes)}
                  title={c.permiso.puede_aplicar_todos ? '' : `Se habilita después de aplicar ${c.permiso.minimo_para_todos} colegios sin problemas (van ${c.permiso.colegios_aplicados})`}
                  className="px-4 py-1.5 text-sm rounded-lg bg-[#25306B] text-white font-semibold disabled:opacity-40">
                  Aplicar todos los pendientes ({pendientes.length})
                </button>
                <button disabled={enProceso} onClick={c.nuevoTrabajo} className="text-sm text-gray-500 hover:text-red-600 disabled:opacity-40">Nueva carga</button>
              </div>
            </div>
            {!c.permiso.puede_aplicar_todos && <p className="px-5 py-2 text-xs text-gray-500 bg-gray-50 border-b border-gray-100">
              Aplicar varios colegios a la vez se habilita después de aplicar {c.permiso.minimo_para_todos} colegios sin problemas (van {c.permiso.colegios_aplicados}). Mientras tanto, aplica de a uno.</p>}
            <div className="divide-y divide-gray-100">
              {colegios.map(([rbd, col]) => <FilaColegio key={rbd} rbd={rbd} col={col} puede={t.estado === 'LISTO' && !c.ocupado} onAplicar={() => pedirAplicar([rbd])} onLista={() => abrirLista(rbd)} onDescargar={() => c.descargarLista(rbd)} />)}
            </div>
          </div>
        </>
      )}

      {/* HISTORIAL */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
        <div className="flex items-center gap-2 px-5 py-3 border-b border-gray-100"><ClipboardList size={18} className="text-[#25306B]" /><h2 className="font-bold text-[#25306B]">Historial de cargas</h2></div>
        {c.historial.length === 0 ? <p className="p-5 text-sm text-gray-500">Aún no se ha aplicado ninguna carga.</p> : (
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-xs text-gray-500 uppercase"><tr><th className="text-left px-4 py-2">N°</th><th className="text-left px-4 py-2">Colegio</th><th className="text-left px-4 py-2">Fecha</th><th className="text-left px-4 py-2">Usuario</th><th className="text-right px-4 py-2">Cambios</th><th className="px-4 py-2">Estado</th><th /></tr></thead>
            <tbody className="divide-y divide-gray-100">
              {c.historial.map((h) => (
                <tr key={h.id_carga}>
                  <td className="px-4 py-2 font-mono">#{h.id_carga}</td>
                  <td className="px-4 py-2">{h.colegio || h.rbd}{h.protegido && <span className="ml-2 text-xs text-amber-700">protegido</span>}</td>
                  <td className="px-4 py-2 text-gray-500">{h.fecha}</td><td className="px-4 py-2 text-gray-500">{h.usuario}</td>
                  <td className="px-4 py-2 text-right">{h.cambios.toLocaleString('es-CL')}</td>
                  <td className="px-4 py-2 text-center text-xs">{h.revierte_a ? `Reversa de #${h.revierte_a}` : h.estado === 'REVERTIDA' ? 'Revertida' : h.estado === 'COMPLETADA' ? 'Aplicada' : h.estado}</td>
                  <td className="px-4 py-2 text-right">{h.reversible && (
                    <button disabled={c.ocupado} onClick={() => setConfirmar({ titulo: `Revertir la carga #${h.id_carga}`, texto: 'Se restauran los datos que nadie haya modificado después. Las matrículas creadas pasan a Anulada; los alumnos y apoderados creados se conservan.', accion: () => c.revertir(h.id_carga) })}
                      className="inline-flex items-center gap-1 text-xs text-red-600 hover:underline disabled:opacity-40"><RotateCcw size={13} />Revertir</button>)}</td>
                </tr>))}
            </tbody>
          </table>)}
      </div>

      {confirmar && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-lg font-bold text-[#25306B]">{confirmar.titulo}</h3>
            <p className="text-sm text-gray-600">{confirmar.texto}</p>
            <div className="flex justify-end gap-3">
              <button onClick={() => setConfirmar(null)} className="px-4 py-2 text-sm rounded-lg border border-gray-300">Cancelar</button>
              <button onClick={() => { const a = confirmar.accion; setConfirmar(null); a(); }} className="px-4 py-2 text-sm rounded-lg bg-[#006BB9] text-white font-semibold">Confirmar</button>
            </div>
          </div>
        </div>)}

      {lista && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-5xl w-full max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between px-5 py-3 border-b border-gray-100">
              <h3 className="font-bold text-[#25306B]">Para revisar · RBD {lista.rbd} ({lista.total.toLocaleString('es-CL')})</h3>
              <div className="flex items-center gap-3">
                <button onClick={() => c.descargarLista(lista.rbd)} className="inline-flex items-center gap-1 text-sm text-[#006BB9] hover:underline"><Download size={14} />Descargar CSV completo</button>
                <button onClick={() => setLista(null)}><X size={18} /></button>
              </div>
            </div>
            <div className="overflow-auto">
              <table className="w-full text-xs"><thead className="bg-gray-50 text-gray-500 uppercase sticky top-0"><tr><th className="text-left px-3 py-2">Tipo</th><th className="text-left px-3 py-2">RUT</th><th className="text-left px-3 py-2">Nombre</th><th className="text-left px-3 py-2">Curso</th><th className="text-left px-3 py-2">Detalle</th></tr></thead>
                <tbody className="divide-y divide-gray-100">{lista.filas.map((f, i) => <tr key={i}><td className="px-3 py-1.5 whitespace-nowrap">{REVISAR[f.tipo] || f.tipo}</td><td className="px-3 py-1.5 font-mono">{f.rut_cuerpo}</td><td className="px-3 py-1.5">{f.nombre}</td><td className="px-3 py-1.5">{f.curso}</td><td className="px-3 py-1.5 text-gray-600">{f.detalle}</td></tr>)}</tbody></table>
              {lista.total > lista.filas.length && <p className="p-3 text-xs text-gray-500">Se muestran los primeros {lista.filas.length}. Descarga el CSV para ver todos.</p>}
            </div>
          </div>
        </div>)}
    </div>
  );
}

function FilaColegio({ rbd, col, puede, onAplicar, onLista, onDescargar }: { rbd: string; col: ColegioTrabajo; puede: boolean; onAplicar: () => void; onLista: () => void; onDescargar: () => void }) {
  const r = col.resumen;
  const est = ESTADOS[col.estado];
  const nRevisar = suma(r?.revisar);
  const desalineados = r?.info.desalineados || [];
  return (
    <div className="px-5 py-4 space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-mono text-sm text-gray-500">{rbd}</span>
        <span className="font-semibold text-[#25306B] flex-1 min-w-[200px]">{col.nombre || 'Colegio no encontrado'}{r?.protegido && <span className="ml-2 text-xs font-normal text-amber-700">protegido: no se aplican retiros ni cambios de curso</span>}</span>
        <span className={`px-2.5 py-1 rounded-full text-xs font-bold ${est.clase}`}>{est.texto}</span>
        {col.estado === 'ANALIZADO' && <button disabled={!puede} onClick={onAplicar} className="px-4 py-1.5 text-sm rounded-lg bg-[#006BB9] text-white font-semibold hover:bg-[#25306B] disabled:opacity-40">Aplicar</button>}
        {col.estado === 'APLICADO' && <span className="inline-flex items-center gap-1 text-sm text-green-700"><CheckCircle2 size={16} />Carga #{col.id_carga}</span>}
      </div>
      {col.error && <p className="text-sm text-red-700">{col.error}</p>}
      {r && (
        <>
          <p className="text-xs text-gray-500">SIGE: {r.info.alumnos_sige} alumnos ({r.info.retirados_sige} retirados) · Planilla: {r.info.planilla_utilizable ? `${r.info.alumnos_planilla} alumnos` : 'sin planilla utilizable'} · RGM hoy: {r.info.en_rgm} matrículas · {col.archivos_sige.length} archivo(s) SIGE</p>
          {desalineados.length > 0 && <p className="text-xs text-amber-700">La planilla tenía datos corridos de columna ({desalineados.map((d) => d.bloque === 'apt' ? 'apoderado titular' : 'apoderado suplente').join(', ')}); se corrigió al leer.</p>}
          <div className="flex flex-wrap gap-2">
            {Object.entries(r.plan).sort((a, b) => b[1] - a[1]).map(([k, v]) => <span key={k} className="px-2 py-0.5 rounded bg-blue-50 text-[#25306B] text-xs">{ACCIONES[k] || k}: <b>{v.toLocaleString('es-CL')}</b></span>)}
            {Object.keys(r.plan).length === 0 && <span className="text-xs text-gray-500">Sin cambios por aplicar</span>}
          </div>
          {nRevisar > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              {Object.entries(r.revisar).sort((a, b) => b[1] - a[1]).map(([k, v]) => <span key={k} className="px-2 py-0.5 rounded bg-amber-50 text-amber-800 text-xs">{REVISAR[k] || k}: <b>{v}</b></span>)}
              <button onClick={onLista} className="text-xs text-[#006BB9] hover:underline">Ver lista</button>
              <button onClick={onDescargar} className="text-xs text-[#006BB9] hover:underline inline-flex items-center gap-1"><Download size={12} />CSV</button>
            </div>)}
        </>)}
    </div>
  );
}
