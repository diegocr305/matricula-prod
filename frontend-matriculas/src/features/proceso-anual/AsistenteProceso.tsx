import Stepper from '../../components/Stepper';
import { PASOS, itemDelPaso, useAsistentePaso } from './hooks/useAsistentePaso';
import type { EstadoProcesoColegio, Propuesta, Proyeccion } from './hooks/useProcesoAnual';
import PasoCursos from './pasos/PasoCursos';
import PasoRegimen from './pasos/PasoRegimen';
import PasoReconocimiento from './pasos/PasoReconocimiento';
import PasoRevision from './pasos/PasoRevision';
import PasoSae from './pasos/PasoSae';

interface Props {
  colegio: string;
  estado: EstadoProcesoColegio;
  propuesta: Propuesta | null;
  proyeccion: Proyeccion | null;
  cargando: boolean;
  errorPropuesta: string;
  onCambio: () => void;
}

/**
 * Asistente guiado del proceso anual para el Director/a (y TI): cinco pasos con navegacion libre. Recuerda el paso actual y
 * acepta ?paso= (enlaces de la campana y del banner). Solo la activacion (paso 5) exige tener completos los pasos obligatorios.
 */
export default function AsistenteProceso({ colegio, estado, propuesta, proyeccion, cargando, errorPropuesta, onCambio }: Props) {
  const { paso, indice, irA, anterior, siguiente } = useAsistentePaso(estado);
  const completados = PASOS.map((p) => (p.clave === 'revision' ? estado.estado === 'activo' : !!itemDelPaso(estado, p.clave)?.ok));
  const pendientes = PASOS.map((p) => {
    const item = itemDelPaso(estado, p.clave);
    return p.clave === 'revision' ? false : !!item && !item.ok && item.obligatorio;
  });
  const comunes = { colegio, estado, onCambio, irA, anterior, siguiente };
  const faltan = estado.checklist.filter((i) => i.obligatorio && !i.ok).length;
  const obligatorios = estado.checklist.filter((i) => i.obligatorio).length;
  return (
    <section aria-label="Asistente del proceso de matrícula" className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-bold text-blue-900">Asistente de configuración</h2>
        <p className="text-sm text-gray-600">
          {faltan > 0 ? `Faltan ${faltan} de ${obligatorios} pasos obligatorios.` : 'Los pasos obligatorios están completos.'}
        </p>
      </div>
      <Stepper
        pasos={PASOS.map((p) => ({ titulo: p.titulo, descripcion: p.descripcion }))}
        pasoActual={indice + 1}
        completados={completados}
        pendientes={pendientes}
        onPasoClick={(n) => irA(PASOS[n - 1].clave)}
      />
      <div>
        {paso === 'cursos' && <PasoCursos {...comunes} propuesta={propuesta} proyeccion={proyeccion} cargando={cargando} error={errorPropuesta} />}
        {paso === 'sae' && <PasoSae {...comunes} />}
        {paso === 'regimen' && <PasoRegimen {...comunes} />}
        {paso === 'reconocimiento' && <PasoReconocimiento {...comunes} />}
        {paso === 'revision' && <PasoRevision {...comunes} proyeccion={proyeccion} />}
      </div>
    </section>
  );
}
