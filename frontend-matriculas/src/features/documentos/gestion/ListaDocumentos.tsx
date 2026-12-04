import { Link, useNavigate } from 'react-router-dom';
import { FileText, Lock, Search } from 'lucide-react';
import { ESTADOS, fechaCorta, type EstadoDocumento } from './api';
import { useListaDocumentos } from './hooks/useGestionDocumental';
import { puedeCrearDocumento, rolActual } from '../../../config/roles';

const entrada = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';

export function ChipEstado({ estado }: { estado: EstadoDocumento }) {
  const e = ESTADOS[estado] ?? ESTADOS.borrador;
  return <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${e.clase}`}>{e.texto}</span>;
}

export default function ListaDocumentos() {
  const { tipo, setTipo, estado, setEstado, texto, setTexto, tipos, filas, cargando, error, cargar } = useListaDocumentos();
  const navegar = useNavigate();
  const crea = puedeCrearDocumento(rolActual());

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <FileText className="w-7 h-7 text-blue-900" />
          <div>
            <h1 className="text-2xl font-bold text-blue-900">Mis documentos</h1>
            <p className="text-sm text-gray-500">Actas y memorándums de su establecimiento, con firma electrónica simple.</p>
          </div>
        </div>
        {crea && (
          <div className="flex gap-2">
            <Link to="/documentos/nueva-acta" className="px-3 py-2 text-sm rounded-lg bg-blue-900 text-white hover:bg-blue-800">Nueva acta</Link>
            <Link to="/documentos/nuevo-memorandum" className="px-3 py-2 text-sm rounded-lg border border-blue-900 text-blue-900 hover:bg-blue-50">Nuevo memorándum</Link>
          </div>
        )}
      </div>

      <form onSubmit={(e) => { e.preventDefault(); void cargar(); }} className="flex flex-wrap items-end gap-3 bg-white rounded-xl border border-gray-200 p-4">
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Tipo
          <select value={tipo} onChange={(e) => setTipo(e.target.value)} className={entrada}>
            <option value="">Todos</option>
            {tipos.map((t) => <option key={t.tipo} value={t.tipo}>{t.etiqueta}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Estado
          <select value={estado} onChange={(e) => setEstado(e.target.value)} className={entrada}>
            <option value="">Todos</option>
            {(Object.keys(ESTADOS) as EstadoDocumento[]).map((k) => <option key={k} value={k}>{ESTADOS[k].texto}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1 flex-1 min-w-[12rem]">
          Buscar por folio o título
          <input value={texto} onChange={(e) => setTexto(e.target.value)} className={entrada} />
        </label>
        <button type="submit" className="px-3 py-2 text-sm rounded-lg bg-blue-900 text-white hover:bg-blue-800 flex items-center gap-1">
          <Search className="w-4 h-4" /> Buscar
        </button>
      </form>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-3 py-2">{error}</div>}

      <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-gray-500 border-b bg-gray-50">
            <tr>
              <th className="py-2 px-3 font-medium">Folio</th>
              <th className="py-2 px-3 font-medium">Tipo</th>
              <th className="py-2 px-3 font-medium">Título</th>
              <th className="py-2 px-3 font-medium">Redactor</th>
              <th className="py-2 px-3 font-medium">Estado</th>
              <th className="py-2 px-3 font-medium">Actualizado</th>
            </tr>
          </thead>
          <tbody>
            {cargando && <tr><td colSpan={6} className="py-6 text-center text-gray-400">Cargando…</td></tr>}
            {!cargando && filas.length === 0 && !error && (
              <tr><td colSpan={6} className="py-6 text-center text-gray-400">No hay documentos para mostrar.</td></tr>
            )}
            {filas.map((d) => (
              <tr key={d.id} onClick={() => navegar(`/documentos/${d.id}`)} className="border-b last:border-0 hover:bg-blue-50/40 cursor-pointer">
                <td className="py-2 px-3 font-mono text-xs">{d.folio_texto ?? 'Sin folio'}</td>
                <td className="py-2 px-3">{d.etiqueta_tipo}{d.es_adenda && <span className="ml-1 text-xs text-gray-500">(adenda)</span>}</td>
                <td className="py-2 px-3">
                  <Link to={`/documentos/${d.id}`} className="text-blue-900 hover:underline" onClick={(e) => e.stopPropagation()}>{d.titulo || 'Sin título'}</Link>
                  {d.sensible && <span title="Documento sensible" className="ml-2 inline-flex items-center gap-1 text-xs text-red-700"><Lock className="w-3 h-3" /> Sensible</span>}
                </td>
                <td className="py-2 px-3">{d.nombre_redactor ?? ''}</td>
                <td className="py-2 px-3"><ChipEstado estado={d.estado} /></td>
                <td className="py-2 px-3 text-gray-500">{fechaCorta(d.actualizado_en)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
