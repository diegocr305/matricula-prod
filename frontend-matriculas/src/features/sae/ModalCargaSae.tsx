import { useState } from 'react';
import { Upload, CheckCircle2, AlertTriangle } from 'lucide-react';
import ModalBase, { CLASE_PRIMARIO, CLASE_SECUNDARIO } from '../usuarios/components/ModalBase';
import { API_BASE_URL } from '../../config/api';
import { consulta, etiquetaEstadoSae, type CargaPrevia } from './hooks/useSae';

interface Props {
  /** Obligatorio para UATP y TI; el Director/a carga siempre en su colegio. */
  idEstablecimiento?: number | string | null;
  onCerrar: () => void;
  onAplicado: () => void;
}

async function enviarArchivo(ruta: string, archivo: File): Promise<CargaPrevia> {
  const datos = new FormData();
  datos.append('archivo', archivo);
  const res = await fetch(`${API_BASE_URL}${ruta}`, {
    method: 'POST', body: datos, headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
  });
  if (!res.ok) {
    let mensaje = `No se pudo completar la operación (error ${res.status}).`;
    try { const d = await res.json(); if (typeof d?.detail === 'string') mensaje = d.detail; } catch { /* sin cuerpo */ }
    throw new Error(mensaje);
  }
  return res.json();
}

/** Carga de la lista de resultados SAE: vista previa (no escribe) y luego «Aplicar». */
export default function ModalCargaSae({ idEstablecimiento, onCerrar, onAplicado }: Props) {
  const [archivo, setArchivo] = useState<File | null>(null);
  const [anioManual, setAnioManual] = useState('');
  const [resultado, setResultado] = useState<CargaPrevia | null>(null);
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState('');

  const enviar = async (aplicar: boolean) => {
    if (!archivo) return;
    setTrabajando(true);
    setError('');
    try {
      const q = consulta({ aplicar: String(aplicar), establecimiento_id: idEstablecimiento || undefined, anio: anioManual.trim() || undefined });
      const r = await enviarArchivo(`/sae/carga?${q}`, archivo);
      setResultado(r);
      if (aplicar && r.aplicado) onAplicado();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setTrabajando(false);
    }
  };

  const r = resultado?.resumen;
  const puedeAplicar = !!resultado && !resultado.aplicado && !resultado.sin_cambios;
  const pie = (
    <>
      <button type="button" onClick={onCerrar} className={CLASE_SECUNDARIO}>{resultado?.aplicado ? 'Cerrar' : 'Cancelar'}</button>
      {puedeAplicar && (
        <button type="button" disabled={trabajando} onClick={() => enviar(true)} className={CLASE_PRIMARIO}>
          <CheckCircle2 size={16} aria-hidden="true" /> Aplicar la lista
        </button>
      )}
    </>
  );

  return (
    <ModalBase titulo="Cargar lista de resultados SAE" onCerrar={onCerrar} pie={pie} ancho="max-w-2xl">
      <ol className="list-decimal space-y-1 pl-5 text-sm text-gray-700">
        <li>Suba el archivo Excel (.xlsx) o CSV del SAE tal como lo entrega el sistema (no cambie su nombre: trae el RBD). En el Excel el año sale del nombre; en el CSV escríbalo en el campo Año.</li>
        <li>Revise la vista previa. <strong>Nada se guarda todavía.</strong></li>
        <li>Presione «Aplicar la lista». Reemplaza la lista vigente de ese colegio y año.</li>
      </ol>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[16rem] flex-1">
          <label htmlFor="archivo-sae" className="mb-1 block text-xs font-bold text-gray-600">Archivo (.xlsx o .csv)</label>
          <input
            id="archivo-sae" type="file" accept=".xlsx,.csv"
            onChange={e => { setArchivo(e.target.files?.[0] ?? null); setResultado(null); setError(''); }}
            className="block w-full text-sm text-gray-700 file:mr-3 file:h-9 file:rounded-md file:border file:border-gray-300 file:bg-white file:px-3 file:font-semibold file:text-[#25306B]"
          />
        </div>
        <div>
          <label htmlFor="anio-sae" className="mb-1 block text-xs font-bold text-gray-600">Año (obligatorio en CSV, ej. 2027)</label>
          <input
            id="anio-sae" inputMode="numeric" maxLength={4} value={anioManual} onChange={e => setAnioManual(e.target.value.replace(/\D/g, ''))}
            className="h-9 w-24 rounded-md border border-gray-300 px-2 text-sm"
          />
        </div>
        <button type="button" disabled={!archivo || trabajando} onClick={() => enviar(false)} className={CLASE_PRIMARIO}>
          <Upload size={16} aria-hidden="true" /> {trabajando ? 'Procesando…' : 'Validar archivo'}
        </button>
      </div>
      {error && <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {resultado && r && (
        <div className="space-y-3" data-testid="sae-vista-previa">
          <div role="status" className={`rounded-md border px-3 py-2 text-sm ${resultado.aplicado ? 'border-green-200 bg-green-50 text-green-800' : 'border-blue-200 bg-blue-50 text-[#25306B]'}`}>
            {resultado.aplicado ? 'Lista aplicada. ' : 'Vista previa (aún no se guarda nada). '}
            RBD {resultado.rbd} · {resultado.colegio || resultado.nombre_colegio} · año {resultado.anio}.
          </div>
          {resultado.sin_cambios && (
            <p className="rounded-md border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-700">Este archivo es idéntico a la lista vigente: no hay cambios que aplicar.</p>
          )}
          {resultado.reemplaza_lista && !resultado.sin_cambios && !resultado.aplicado && (
            <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">Ya hay una lista vigente para este colegio y año: al aplicar se reemplaza por esta.</p>
          )}
          <dl className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-5">
            {([['Total', r.total], [etiquetaEstadoSae.continua, r.continua], [etiquetaEstadoSae.nuevo, r.nuevo], [etiquetaEstadoSae.se_va, r.se_va], ['Filas inválidas', r.invalidas]] as [string, number][]).map(([t, v]) => (
              <div key={t} className="border border-gray-200 p-2 text-center"><dt className="text-xs text-gray-500">{t}</dt><dd className="text-lg font-bold text-[#25306B]">{v}</dd></div>
            ))}
          </dl>
          {r.desconocido > 0 && (
            <p className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
              {r.desconocido} alumno(s) con estado no reconocido{r.estados_desconocidos?.length ? ` («${r.estados_desconocidos.join('», «')}»)` : ''}: se tratarán como bloqueo hasta que el Director/a autorice una excepción.
            </p>
          )}
          {(resultado.advertencias ?? []).map((a, i) => (
            <p key={i} className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">{a}</p>
          ))}
          {resultado.invalidas.length > 0 && (
            <div className="max-h-40 overflow-auto border border-gray-200">
              <table className="w-full text-xs">
                <thead className="bg-[#EDF0F5] text-left text-gray-600"><tr><th className="px-2 py-1">Fila</th><th className="px-2 py-1">RUN</th><th className="px-2 py-1">Motivo</th></tr></thead>
                <tbody className="divide-y divide-gray-100">
                  {resultado.invalidas.map((f, i) => (
                    <tr key={i}><td className="px-2 py-1">{f.fila}</td><td className="px-2 py-1">{f.run ?? '—'}</td><td className="px-2 py-1 text-red-700">{f.motivo}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </ModalBase>
  );
}
