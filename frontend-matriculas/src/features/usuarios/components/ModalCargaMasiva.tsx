import { etiquetaRol } from '../../../config/roles';
import { useState } from 'react';
import { Download, Upload, CheckCircle2, AlertTriangle } from 'lucide-react';
import ModalBase, { CLASE_PRIMARIO, CLASE_SECUNDARIO } from './ModalBase';
import { API_BASE_URL } from '../../../config/api';

interface FilaResultado {
  fila: number;
  correo: string;
  rbd: string;
  establecimiento?: string;
  rol: string;
  cursos: string;
  accion: string;
  error?: string;
  aplicado?: boolean;
}

interface Resultado {
  aplicado: boolean;
  resumen: { total: number; crear: number; actualizar: number; desactivar: number; sin_cambios: number; errores: number };
  filas: FilaResultado[];
}

interface Props {
  onCerrar: () => void;
  onAplicado: () => void;
}

async function pedir(ruta: string, init: RequestInit): Promise<Response> {
  const token = localStorage.getItem('token');
  const res = await fetch(`${API_BASE_URL}${ruta}`, { ...init, headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) {
    let mensaje = `No se pudo completar la operación (error ${res.status}).`;
    try { const d = await res.json(); if (typeof d?.detail === 'string') mensaje = d.detail; } catch { /* sin cuerpo */ }
    throw new Error(mensaje);
  }
  return res;
}

const tonoAccion = (a: string) =>
  a === 'error' ? 'text-red-700' : a === 'crear' ? 'text-green-700' : a === 'desactivar' ? 'text-orange-700' : a === 'sin cambios' ? 'text-gray-500' : 'text-[#006BB9]';

/** Carga masiva de accesos de colegio: plantilla → vista previa (no escribe) → aplicar. */
export default function ModalCargaMasiva({ onCerrar, onAplicado }: Props) {
  const [archivo, setArchivo] = useState<File | null>(null);
  const [resultado, setResultado] = useState<Resultado | null>(null);
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState('');

  const descargarPlantilla = async () => {
    setError('');
    try {
      const res = await pedir('/admin/accesos/plantilla', { method: 'GET' });
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = 'plantilla_accesos_colegio.xlsx';
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) { setError((e as Error).message); }
  };

  const enviar = async (aplicar: boolean) => {
    if (!archivo) return;
    setTrabajando(true);
    setError('');
    try {
      const datos = new FormData();
      datos.append('archivo', archivo);
      const res = await pedir(`/admin/accesos/carga-masiva?aplicar=${aplicar}`, { method: 'POST', body: datos });
      const r: Resultado = await res.json();
      setResultado(r);
      if (aplicar) onAplicado();
    } catch (e) { setError((e as Error).message); }
    finally { setTrabajando(false); }
  };

  const r = resultado?.resumen;
  const aplicables = r ? r.crear + r.actualizar + r.desactivar : 0;

  const pie = (
    <>
      <button type="button" onClick={onCerrar} className={CLASE_SECUNDARIO}>{resultado?.aplicado ? 'Cerrar' : 'Cancelar'}</button>
      {resultado && !resultado.aplicado && (
        <button type="button" disabled={trabajando || aplicables === 0} onClick={() => enviar(true)} className={CLASE_PRIMARIO}>
          <CheckCircle2 size={16} aria-hidden="true" /> Aplicar {aplicables} cambio{aplicables === 1 ? '' : 's'}
        </button>
      )}
    </>
  );

  return (
    <ModalBase titulo="Carga masiva de accesos" onCerrar={onCerrar} pie={pie} ancho="max-w-4xl">
      <ol className="text-sm text-gray-700 list-decimal pl-5 space-y-1">
        <li>Descargue la plantilla y complete una fila por persona y establecimiento.</li>
        <li>Suba el archivo y revise la vista previa. <strong>Nada se guarda todavía.</strong></li>
        <li>Presione «Aplicar». Las filas con error no se aplican; corríjalas y vuelva a subir el archivo.</li>
      </ol>

      <div className="flex flex-wrap items-end gap-3">
        <button type="button" onClick={descargarPlantilla} className={CLASE_SECUNDARIO}>
          <Download size={16} aria-hidden="true" /> Descargar plantilla
        </button>
        <div className="flex-1 min-w-[16rem]">
          <label htmlFor="archivo-accesos" className="block text-xs font-bold text-gray-600 mb-1">Planilla (.xlsx o .csv)</label>
          <input
            id="archivo-accesos" type="file" accept=".xlsx,.csv"
            onChange={e => { setArchivo(e.target.files?.[0] ?? null); setResultado(null); setError(''); }}
            className="block w-full text-sm text-gray-700 file:mr-3 file:h-9 file:px-3 file:rounded-md file:border file:border-gray-300 file:bg-white file:text-[#25306B] file:font-semibold"
          />
        </div>
        <button type="button" disabled={!archivo || trabajando} onClick={() => enviar(false)} className={CLASE_PRIMARIO}>
          <Upload size={16} aria-hidden="true" /> {trabajando ? 'Procesando…' : 'Validar archivo'}
        </button>
      </div>

      {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{error}</p>}

      {resultado && r && (
        <div className="space-y-3">
          <div role="status" className={`text-sm rounded-md px-3 py-2 border ${resultado.aplicado ? 'bg-green-50 border-green-200 text-green-800' : 'bg-blue-50 border-blue-200 text-[#25306B]'}`}>
            {resultado.aplicado ? 'Carga aplicada. ' : 'Vista previa (aún no se guarda nada). '}
            {r.total} filas: {r.crear} nuevas, {r.actualizar} a actualizar, {r.desactivar} a desactivar, {r.sin_cambios} sin cambios
            {r.errores > 0 && <span className="text-red-700 font-semibold">, {r.errores} con error</span>}.
          </div>
          <div className="overflow-x-auto border border-gray-200 rounded-md">
            <table className="w-full text-xs">
              <thead className="bg-[#EDF0F5] text-left uppercase tracking-wide text-gray-600">
                <tr>
                  <th scope="col" className="px-2 py-2">Fila</th>
                  <th scope="col" className="px-2 py-2">Correo</th>
                  <th scope="col" className="px-2 py-2">Establecimiento</th>
                  <th scope="col" className="px-2 py-2">Perfil</th>
                  <th scope="col" className="px-2 py-2">Cursos</th>
                  <th scope="col" className="px-2 py-2">Resultado</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {resultado.filas.map(f => (
                  <tr key={f.fila} className={f.accion === 'error' ? 'bg-red-50' : ''}>
                    <td className="px-2 py-1.5">{f.fila}</td>
                    <td className="px-2 py-1.5">{f.correo}</td>
                    <td className="px-2 py-1.5">{f.establecimiento ?? f.rbd}</td>
                    <td className="px-2 py-1.5">{etiquetaRol(f.rol)}</td>
                    <td className="px-2 py-1.5">{f.cursos || '—'}</td>
                    <td className={`px-2 py-1.5 font-semibold ${tonoAccion(f.accion)}`}>
                      {f.accion === 'error' && <AlertTriangle size={12} className="inline mr-1" aria-hidden="true" />}
                      {f.accion === 'error' ? f.error : f.accion}
                      {resultado.aplicado && f.aplicado && ' ✓'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </ModalBase>
  );
}
