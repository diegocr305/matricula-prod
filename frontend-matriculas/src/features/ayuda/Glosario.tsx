import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, BookText, Search } from 'lucide-react';
import { buscarGlosario } from '../../config/glosario';

/** Glosario de términos del sistema, con búsqueda sin tildes. Ruta /ayuda/glosario. */
export default function Glosario() {
  const [consulta, setConsulta] = useState('');
  const resultados = useMemo(() => buscarGlosario(consulta), [consulta]);

  return (
    <div className="space-y-5 max-w-4xl mx-auto pb-10">
      <div className="bg-white px-5 py-4 rounded-lg shadow-sm border border-gray-200 border-l-4 border-l-[#FF1D3D]">
        <Link to="/ayuda" className="inline-flex items-center gap-1 text-sm font-semibold text-[#006BB9] hover:underline">
          <ArrowLeft size={14} aria-hidden="true" /> Ayuda y manuales
        </Link>
        <h1 className="text-2xl font-bold text-[#25306B] flex items-center gap-2 mt-1"><BookText size={24} aria-hidden="true" /> Glosario</h1>
        <p className="text-sm text-gray-600 mt-1">Qué significa cada término que aparece en el sistema. En las pantallas, el ícono «?» muestra la misma definición.</p>
      </div>

      <div className="relative">
        <label htmlFor="busca-glosario" className="sr-only">Buscar en el glosario</label>
        <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" aria-hidden="true" />
        <input
          id="busca-glosario"
          type="search"
          value={consulta}
          onChange={(e) => setConsulta(e.target.value)}
          placeholder="Buscar un término, por ejemplo: cupos, SAE, firma"
          className="w-full h-10 pl-9 pr-3 rounded-md border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-[#006BB9]"
        />
      </div>
      <p className="text-xs text-gray-500" role="status" aria-live="polite">
        {resultados.length === 0 ? 'Ningún término coincide con la búsqueda.' : `${resultados.length} término(s)`}
      </p>

      <dl className="space-y-3">
        {resultados.map(e => (
          <div key={e.clave} id={`glosario-${e.clave}`} className="bg-white rounded-lg border border-gray-200 shadow-sm p-4">
            <dt className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-bold text-[#25306B]">{e.termino}</span>
              <span className="text-[11px] font-semibold text-gray-500 bg-gray-100 rounded-full px-2 py-0.5">{e.categoria}</span>
            </dt>
            <dd className="text-sm text-gray-700 mt-1">{e.definicion}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
