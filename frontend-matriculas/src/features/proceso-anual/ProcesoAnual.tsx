import { ClipboardList } from 'lucide-react';
import { esSlep, puedeConfirmarProcesoAnual } from '../../config/roles';
import AsistenteProceso from './AsistenteProceso';
import ChecklistProceso from './ChecklistProceso';
import EstructuraAnual from './EstructuraAnual';
import ProyeccionDirector from './ProyeccionDirector';
import { ANIO_PROCESO, useColegioLayout, useEstadoProceso, useProyeccionColegio } from './hooks/useProcesoAnual';

const rolUsuario = (): string | undefined => {
  try { return JSON.parse(localStorage.getItem('usuario') || 'null')?.rol as string | undefined; } catch { return undefined; }
};

/** Pantalla del Director/a (y TI): checklist, estructura de cursos y cupos del año, proyección y alertas. */
export default function ProcesoAnual() {
  const rol = rolUsuario();
  const colegio = useColegioLayout();
  const puedeConfirmar = puedeConfirmarProcesoAnual(rol);
  const sinColegio = esSlep(rol) && !colegio;
  const { estado, error: errorEstado, recargar: recargarEstado } = useEstadoProceso(colegio, esSlep(rol));
  const datos = useProyeccionColegio(sinColegio ? null : colegio);

  const recargar = () => { recargarEstado(); datos.recargar(); };
  // El asistente guia al Director/a (y TI) mientras el proceso no esta activo; despues se ve la proyeccion y la estructura.
  const asistente = !!estado && puedeConfirmar && (estado.estado === 'no_iniciado' || estado.estado === 'en_configuracion');

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <ClipboardList className="w-7 h-7 text-blue-900" />
        <div>
          <h1 className="text-2xl font-bold text-blue-900">Proceso de matrícula {ANIO_PROCESO}</h1>
          <p className="text-sm text-gray-500">Confirme los cursos y cupos del colegio, siga la demanda proyectada y revise las alertas.</p>
        </div>
      </div>

      {sinColegio && <p className="text-sm text-gray-600">Seleccione un establecimiento en la parte superior para ver su proceso.</p>}
      {errorEstado && !sinColegio && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{errorEstado}</p>}

      {!sinColegio && estado && (
        <>
          {!asistente && <ChecklistProceso colegio={colegio} rol={rol} />}
          {estado.no_disponible && (
            <p className="text-sm text-yellow-800 bg-yellow-50 border border-yellow-200 rounded-lg p-3">
              El módulo del proceso anual aún no está habilitado en el servidor. Consulte al área de Tecnología.
            </p>
          )}
          {asistente && !estado.no_disponible && (
            <AsistenteProceso
              colegio={colegio} estado={estado} propuesta={datos.propuesta} proyeccion={datos.proyeccion}
              cargando={datos.cargando} errorPropuesta={datos.error} onCambio={recargar}
            />
          )}
          {!asistente && puedeConfirmar && datos.propuesta && !datos.cargando && (
            <EstructuraAnual colegio={colegio} estado={estado} propuesta={datos.propuesta} proyeccion={datos.proyeccion} onCambio={recargar} />
          )}
          {!asistente && puedeConfirmar && datos.error && (
            <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{datos.error}</p>
          )}
          {!asistente && (datos.cargando
            ? <p className="text-sm text-gray-500">Cargando…</p>
            : <ProyeccionDirector proyeccion={datos.proyeccion} error={datos.errorProyeccion} colegio={colegio} puedeReasignar={puedeConfirmar} onCambio={recargar} />)}
        </>
      )}
    </div>
  );
}
