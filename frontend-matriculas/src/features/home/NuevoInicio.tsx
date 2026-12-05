import { Link } from 'react-router-dom';
import { FolderOpen, Users, Activity, PieChart, CalendarCheck, UserPlus, ClipboardCheck, UserCog, BookOpen, CalendarX, School, Gauge, LifeBuoy } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { useInicio } from './hooks/useInicio';
import { etiquetaColegio } from '../../utils/colegio';
import { esSlep, puedeConfirmarProcesoAnual } from '../../config/roles';
import TarjetaProyeccion from '../proceso-anual/TarjetaProyeccion';

interface Acceso {
  ruta: string;
  texto: string;
  icono: LucideIcon;
  primario?: boolean;
}

export default function Inicio() {
  const {
    usuario, colegioSeleccionado, colegioActual, anio, indicadores,
    puedeMatricular, puedeVerPanel, puedeVerAsistencia, puedeVerAuditoria, puedeVerUsuarios, puedeVerSeguimiento,
    puedeVerOfertaColegio, puedeVerOfertaCentral,
  } = useInicio();

  // Accesos rápidos: mismas reglas de visibilidad que las tarjetas anteriores
  const accesos: Acceso[] = [
    ...(puedeMatricular && colegioSeleccionado
      ? [{ ruta: '/matriculas/nueva', texto: 'Matricular estudiante', icono: UserPlus, primario: true }]
      : []),
    { ruta: '/matriculas', texto: 'Admisión Escolar', icono: FolderOpen },
    { ruta: '/estudiantes', texto: 'Buscar estudiante', icono: Users },
    ...(puedeVerPanel ? [{ ruta: '/inicio', texto: 'Panel de Control', icono: PieChart }] : []),
    ...(puedeVerAsistencia ? [{ ruta: '/asistencia', texto: 'Asistencia', icono: CalendarCheck }] : []),
    ...(puedeVerSeguimiento ? [{ ruta: '/seguimiento-suspensiones', texto: 'Seguimiento de suspensiones', icono: CalendarX }] : []),
    ...(puedeVerOfertaColegio ? [{ ruta: '/oferta', texto: 'Oferta educativa', icono: School }] : []),
    ...(puedeVerOfertaCentral ? [{ ruta: '/oferta/monitoreo', texto: 'Monitoreo de oferta educativa', icono: Gauge }] : []),
    ...(puedeVerAuditoria ? [{ ruta: '/auditoria', texto: 'Trazabilidad y Auditoría', icono: Activity }] : []),
    ...(puedeVerUsuarios ? [{ ruta: '/usuarios', texto: 'Usuarios y perfiles', icono: UserCog }] : []),
    { ruta: '/presentacion', texto: 'Presentación del sistema', icono: BookOpen },
    { ruta: '/ayuda', texto: 'Ayuda y manuales', icono: LifeBuoy },
  ];

  return (
    <div className="max-w-5xl mx-auto space-y-4">
      {/* Saludo */}
      <div className="bg-white px-5 py-3 rounded-lg shadow-sm border border-gray-200 border-l-4 border-l-[#FF1D3D]">
        <h1 className="text-lg font-bold text-[#25306B] font-['gobCL',_sans-serif]">
          Hola, {usuario ? usuario.nombre : 'Funcionario'}
        </h1>
        <p className="text-sm text-gray-500">
          {colegioActual ? etiquetaColegio(colegioActual) : 'Nivel central'} · Registro General de Matrículas
        </p>
      </div>

      {/* Proyección del proceso anual: Director/a y TI (TI necesita un colegio seleccionado) */}
      {puedeConfirmarProcesoAnual(usuario?.rol) && (!esSlep(usuario?.rol) || colegioSeleccionado) && (
        <TarjetaProyeccion colegio={colegioSeleccionado} />
      )}
      {/* Indicadores (solo con un establecimiento seleccionado) */}
      {indicadores.length > 0 && (
        <section aria-label="Indicadores del establecimiento">
          <p className="text-xs font-bold uppercase tracking-wider text-gray-500 mb-2">
            Resumen {anio ? `año ${anio}` : ''}
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {indicadores.map(ind => (
              <div key={ind.clave} className="bg-white rounded-lg border border-gray-200 shadow-sm px-4 py-3">
                <p className="text-xs text-gray-500 font-medium">{ind.titulo}</p>
                {ind.valor === null ? (
                  <div className="h-7 w-16 mt-1 rounded bg-gray-200 animate-pulse" aria-label="Cargando" role="status"></div>
                ) : (
                  <p className="text-2xl font-bold text-[#25306B] tabular-nums">
                    {ind.valor === undefined ? '—' : ind.valor.toLocaleString('es-CL')}
                  </p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Accesos rápidos */}
      <section aria-label="Accesos rápidos">
        <p className="text-xs font-bold uppercase tracking-wider text-gray-500 mb-2">Accesos rápidos</p>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
          {accesos.map(a => {
            const Icono = a.icono;
            return (
              <Link
                key={a.ruta}
                to={a.ruta}
                className={`flex items-center gap-3 h-14 px-4 rounded-lg border shadow-sm text-sm font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9] ${
                  a.primario
                    ? 'bg-[#006BB9] border-[#006BB9] text-white hover:bg-[#25306B]'
                    : 'bg-white border-gray-200 text-[#25306B] hover:border-[#006BB9] hover:bg-[#EDF0F5]'
                }`}
              >
                <Icono size={20} className="shrink-0" aria-hidden="true" />
                <span className="leading-tight">{a.texto}</span>
              </Link>
            );
          })}
        </div>
      </section>

      {!colegioSeleccionado && (
        <p className="flex items-center gap-2 text-xs text-gray-500">
          <ClipboardCheck size={14} aria-hidden="true" />
          Seleccione un establecimiento en el filtro institucional para ver los indicadores y matricular.
        </p>
      )}
    </div>
  );
}
