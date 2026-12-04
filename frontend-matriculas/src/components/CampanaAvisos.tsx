import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell } from 'lucide-react';
import { useAvisos } from './hooks/useAvisos';

/** Campana de avisos internos en el encabezado. */
export default function CampanaAvisos() {
  const { avisos, noLeidos, marcarTodos, marcarUno } = useAvisos();
  const [abierta, setAbierta] = useState(false);
  const navigate = useNavigate();
  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setAbierta((v) => !v)}
        aria-label={noLeidos > 0 ? `Avisos: ${noLeidos} sin leer` : 'Avisos'}
        aria-haspopup="true"
        aria-expanded={abierta}
        className="relative text-blue-200 hover:text-white bg-[#006BB9] p-2 rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        <Bell size={18} aria-hidden="true" />
        {noLeidos > 0 && (
          <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-[#FF1D3D] text-white text-[10px] font-bold flex items-center justify-center">
            {noLeidos > 9 ? '9+' : noLeidos}
          </span>
        )}
      </button>
      {abierta && (
        <div className="absolute right-0 mt-2 w-80 max-h-96 overflow-auto bg-white text-gray-800 rounded-lg shadow-xl border border-gray-200 z-50">
          <div className="flex items-center justify-between px-3 py-2 border-b border-gray-100">
            <p className="text-sm font-bold text-[#25306B]">Avisos</p>
            {noLeidos > 0 && (
              <button type="button" onClick={marcarTodos} className="text-xs text-[#006BB9] hover:underline">Marcar todos como leídos</button>
            )}
          </div>
          {avisos.length === 0 ? (
            <p className="text-sm text-gray-500 p-4">No tienes avisos.</p>
          ) : (
            <ul className="divide-y divide-gray-100">
              {avisos.map((a) => (
                <li key={a.id}>
                  <button
                    type="button"
                    onClick={() => {
                      if (!a.leido) marcarUno(a.id);
                      setAbierta(false);
                      if (a.enlace) navigate(a.enlace);
                    }}
                    className={`w-full text-left px-3 py-2 hover:bg-gray-50 ${a.leido ? '' : 'bg-blue-50/60'}`}
                  >
                    <p className="text-xs font-bold text-gray-900">{a.titulo}</p>
                    <p className="text-xs text-gray-600 mt-0.5">{a.mensaje}</p>
                    {a.creado_en && <p className="text-[10px] text-gray-400 mt-1">{new Date(a.creado_en).toLocaleString('es-CL')}</p>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}