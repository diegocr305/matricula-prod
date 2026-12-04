import { Link } from 'react-router-dom';
import { ListChecks } from 'lucide-react';
import { fechaCorta } from './api';
import { useAcuerdos } from './hooks/useGestionDocumental';

export default function AcuerdosPendientes() {
  const { acuerdos, cargando, error, cumplir } = useAcuerdos();
  const hoy = new Date().toISOString().slice(0, 10);
  return (
    <div className="space-y-5 max-w-4xl">
      <div className="flex items-center gap-3">
        <ListChecks className="w-7 h-7 text-blue-900" />
        <div>
          <h1 className="text-2xl font-bold text-blue-900">Acuerdos pendientes</h1>
          <p className="text-sm text-gray-500">Acuerdos de actas firmadas. El responsable o la Dirección los marcan como cumplidos.</p>
        </div>
      </div>
      {error && <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-3 py-2">{error}</div>}
      <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-gray-500 border-b bg-gray-50">
            <tr>
              <th className="py-2 px-3 font-medium">Acuerdo</th>
              <th className="py-2 px-3 font-medium">Responsable</th>
              <th className="py-2 px-3 font-medium">Plazo</th>
              <th className="py-2 px-3 font-medium">Acta</th>
              <th className="py-2 px-3" />
            </tr>
          </thead>
          <tbody>
            {cargando && <tr><td colSpan={5} className="py-6 text-center text-gray-400">Cargando…</td></tr>}
            {!cargando && acuerdos.length === 0 && !error && <tr><td colSpan={5} className="py-6 text-center text-gray-400">No hay acuerdos pendientes.</td></tr>}
            {acuerdos.map((a) => {
              const vencido = !!a.plazo && a.plazo.slice(0, 10) < hoy;
              return (
                <tr key={a.id} className="border-b last:border-0 align-top">
                  <td className="py-2 px-3">{a.descripcion}</td>
                  <td className="py-2 px-3">{a.responsable_texto ?? ''}</td>
                  <td className={`py-2 px-3 ${vencido ? 'text-red-700 font-medium' : ''}`}>{fechaCorta(a.plazo)}{vencido && ' (vencido)'}</td>
                  <td className="py-2 px-3"><Link to={`/documentos/${a.id_documento}`} className="text-blue-900 hover:underline">{a.folio_texto ?? a.titulo ?? 'Ver acta'}</Link></td>
                  <td className="py-2 px-3 text-right">
                    <button onClick={() => cumplir(a.id)} className="px-2 py-1 text-xs rounded-lg border border-emerald-600 text-emerald-700 hover:bg-emerald-50">Marcar cumplido</button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
