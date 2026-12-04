import { etiquetaColegio } from '../utils/colegio';
import { Outlet, Link } from 'react-router-dom';
import { LogOut, Menu, Search, Building2 } from 'lucide-react';
import { useLayout, TEXTO_TODOS_COLEGIOS } from './hooks/useLayout';
import { useRiel } from './hooks/useRiel';
import Riel from './Riel';
import Footer from './Footer';
import CampanaAvisos from './CampanaAvisos';
import { usePermisoCargaSige } from '../features/cargaSige/hooks/usePermisoCargaSige';
import { gruposVisibles } from '../config/navegacion';

export default function Layout() {
  const {
    usuario,
    esPerfilGlobal,
    colegioSeleccionado, setColegioSeleccionado,
    busquedaFiltro, setBusquedaFiltro,
    mostrarDropdownFiltro, setMostrarDropdownFiltro,
    establecimientos,
    cerrarSesion,
    rutaActual,
    colegioActual
  } = useLayout();
  const puedeVerCargaSige = usePermisoCargaSige();
  const { contraido, alternarContraido, esMovil, cajonAbierto, abrirCajon, cerrarCajon } = useRiel();

  // La visibilidad por rol/permiso se resuelve en config/navegacion (puedeVerPestana + permiso SIGE)
  const grupos = gruposVisibles(usuario?.rol, puedeVerCargaSige);

  const filtrados = establecimientos.filter(est =>
    est.nombre.toLowerCase().includes(busquedaFiltro.toLowerCase()) ||
    String(est.rbd).includes(busquedaFiltro)
  );

  return (
    <div className="flex flex-col h-screen bg-[#EDF0F5] font-['Museo_Sans',_sans-serif]">

      {/* HEADER PRINCIPAL */}
      <header className="bg-[#25306B] text-white shrink-0 z-20 relative shadow-md">
        {/* Franja superior Gobierno de Chile */}
        <div className="absolute top-0 left-0 w-full h-1 flex">
          <div className="w-1/2 bg-[#006BB9]"></div>
          <div className="w-1/2 bg-[#FF1D3D]"></div>
        </div>

        <div className="px-4 sm:px-6 h-16 flex items-center justify-between mt-1">
          <div className="flex items-center gap-3">
            {esMovil && (
              <button
                type="button"
                onClick={abrirCajon}
                aria-label="Abrir menú"
                aria-haspopup="dialog"
                aria-expanded={cajonAbierto}
                className="p-2 rounded-md text-blue-100 hover:bg-white/10 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
              >
                <Menu size={22} aria-hidden="true" />
              </button>
            )}
            <Link to="/" className="flex items-center gap-3 group cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-white rounded">
              <img
                src="/images/logo_slep.png"
                alt="Logo SLEP Valparaíso"
                className="h-12 w-auto object-contain group-hover:opacity-90 transition-opacity"
              />
            </Link>
          </div>

          {/* Usuario y cierre de sesión */}
          <div className="flex items-center gap-4">
            <div className="text-right hidden sm:block">
              <p className="text-sm font-bold text-white leading-tight font-['gobCL',_sans-serif]">
                {usuario ? usuario.nombre : 'Usuario Activo'}
              </p>
              <p className="text-[10px] text-blue-200 font-medium uppercase tracking-wide mt-0.5">
                Perfil: {usuario ? usuario.rol : 'Cargando...'}
              </p>
            </div>
            <CampanaAvisos />
            <button
              onClick={cerrarSesion}
              className="text-blue-200 hover:text-white bg-[#006BB9] hover:bg-[#FF1D3D] p-2 rounded-full transition-all border border-transparent shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
              title="Cerrar sesión"
              aria-label="Cerrar sesión"
            >
              <LogOut size={18} aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      {/* FILTRO INSTITUCIONAL */}
      <div className="bg-white border-b border-gray-200 h-12 flex items-center px-4 sm:px-6 shrink-0 shadow-sm z-10">
        {esPerfilGlobal ? (
          <div className="flex items-center gap-3 w-full max-w-3xl relative">
            <label htmlFor="filtro-institucional" className="text-xs font-bold text-[#25306B] uppercase font-['gobCL',_sans-serif] whitespace-nowrap">
              Filtro institucional
            </label>
            <div className="relative flex-1">
              <Search size={15} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" aria-hidden="true" />
              <input
                id="filtro-institucional"
                type="text"
                role="combobox"
                aria-expanded={mostrarDropdownFiltro}
                aria-controls="lista-filtro-institucional"
                aria-autocomplete="list"
                autoComplete="off"
                value={busquedaFiltro}
                onChange={(e) => {
                  setBusquedaFiltro(e.target.value);
                  setMostrarDropdownFiltro(true);
                }}
                onFocus={() => {
                  setBusquedaFiltro('');
                  setMostrarDropdownFiltro(true);
                }}
                onKeyDown={(e) => { if (e.key === 'Escape') setMostrarDropdownFiltro(false); }}
                onBlur={() => {
                  setTimeout(() => {
                    setMostrarDropdownFiltro(false);
                    if (colegioSeleccionado === '') {
                      setBusquedaFiltro(TEXTO_TODOS_COLEGIOS);
                    } else {
                      const col = establecimientos.find(e => String(e.id_establecimiento) === String(colegioSeleccionado));
                      if (col) setBusquedaFiltro(etiquetaColegio(col));
                    }
                  }, 200);
                }}
                placeholder="Buscar por RBD o nombre…"
                className="w-full border border-gray-300 rounded-md py-1.5 pl-8 pr-3 bg-[#EDF0F5] focus:outline-none focus:ring-2 focus:ring-[#006BB9] text-sm font-bold text-[#25306B] cursor-text"
              />
              {mostrarDropdownFiltro && (
                <ul
                  id="lista-filtro-institucional"
                  role="listbox"
                  aria-label="Establecimientos"
                  className="absolute z-50 w-full mt-1 bg-white border border-gray-300 rounded-md shadow-xl max-h-72 overflow-y-auto"
                >
                  <li
                    role="option"
                    aria-selected={colegioSeleccionado === ''}
                    className="px-3 py-2 text-sm cursor-pointer hover:bg-blue-50 text-[#25306B] font-bold border-b border-gray-100"
                    onMouseDown={() => {
                      setColegioSeleccionado('');
                      setMostrarDropdownFiltro(false);
                    }}
                  >
                    {TEXTO_TODOS_COLEGIOS}
                  </li>
                  {filtrados.map(est => (
                    <li
                      key={est.id_establecimiento}
                      role="option"
                      aria-selected={String(est.id_establecimiento) === String(colegioSeleccionado)}
                      className="grid grid-cols-[4.5rem_1fr] items-center px-3 py-1.5 text-sm cursor-pointer hover:bg-[#EDF0F5] text-gray-700 border-b border-gray-50"
                      onMouseDown={() => {
                        setColegioSeleccionado(String(est.id_establecimiento));
                        setMostrarDropdownFiltro(false);
                      }}
                    >
                      <span className="font-mono tabular-nums font-bold text-[#25306B]">{est.rbd}</span>
                      <span className="truncate">{etiquetaColegio({ nombre: est.nombre })}</span>
                    </li>
                  ))}
                  {filtrados.length === 0 && (
                    <li role="option" aria-selected="false" aria-disabled="true" className="px-3 py-2 text-sm text-gray-400">Sin resultados</li>
                  )}
                </ul>
              )}
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1 text-[10px] bg-[#25306B] text-white font-['gobCL',_sans-serif] px-2 py-1 rounded shadow-sm uppercase tracking-wider">
              <Building2 size={12} aria-hidden="true" /> Mi establecimiento
            </span>
            <h2 className="text-sm font-bold text-[#25306B] font-['gobCL',_sans-serif] flex items-baseline gap-2">
              {colegioActual ? (
                <>
                  <span className="font-mono tabular-nums">{colegioActual.rbd}</span>
                  <span>{etiquetaColegio({ nombre: colegioActual.nombre })}</span>
                </>
              ) : 'Cargando información...'}
            </h2>
          </div>
        )}
      </div>

      {/* RIEL + CONTENIDO */}
      <div className="flex flex-1 min-h-0">
        <Riel
          grupos={grupos}
          rutaActual={rutaActual}
          contraido={contraido}
          onAlternar={alternarContraido}
          esMovil={esMovil}
          cajonAbierto={cajonAbierto}
          onCerrarCajon={cerrarCajon}
        />
        {/* Footer pegado al fondo: el contenido empuja (flex-1) y el footer va dentro de main */}
        <main className="flex-1 min-w-0 overflow-auto bg-[#EDF0F5] flex flex-col">
          <div className="flex-1 p-4 lg:p-6">
            <Outlet context={{ colegioSeleccionado, setColegioSeleccionado, establecimientos, colegioActual }} />
          </div>
          <Footer />
        </main>
      </div>
    </div>
  );
}
