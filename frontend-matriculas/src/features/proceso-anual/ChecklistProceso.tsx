import { useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, ChevronRight, Circle, ClipboardList } from 'lucide-react';
import InfoTip from '../../components/InfoTip';
import { AYUDA_NUEVOS_SAE_POR_MATRICULAR } from '../matriculas/NuevosSaePorMatricular';
import { esSlep, puedeConfirmarProcesoAnual, puedeVerProcesoAnualColegio } from '../../config/roles';
import {
  ANIO_PROCESO, ETIQUETA_ESTADO, useAccionesProceso, useEstadoProceso,
} from './hooks/useProcesoAnual';

const NOMBRE_ITEM: Record<string, string> = {
  estructura: 'Cursos y cupos confirmados por el Director/a',
  sae: 'Lista del SAE cargada (o declarada como no aplica)',
  regimen: 'Régimen del calendario escolar registrado',
  reconocimiento: 'Reconocimiento oficial de los cursos (opcional)',
};

interface Props {
  /** Colegio seleccionado en el Layout. Vacío para el perfil de colegio (el servidor usa el propio). */
  colegio: string;
  rol: string | undefined;
  /** Alumnos nuevos del SAE sin matrícula del año (0 = sin lista SAE o sin acceso: no se muestra el aviso). */
  nuevosSae?: number;
  /** Abre la lista nominal; solo para perfiles que pueden verla. */
  onVerNuevosSae?: () => void;
}

/** Banner y checklist de activación del proceso anual al inicio de Admisión Escolar. Quien no confirma solo ve el estado. */
export default function ChecklistProceso({ colegio, rol, nuevosSae = 0, onVerNuevosSae }: Props) {
  const puedeConfirmar = puedeConfirmarProcesoAnual(rol);
  const veDetalle = puedeVerProcesoAnualColegio(rol);
  // Matriculador (solo lectura) ve los pendientes y a quien pedirlos, sin enlaces ni la vista de proyeccion (403).
  const veResumen = veDetalle || (rol ?? '').toLowerCase() === 'matriculador';
  const { estado, cargando, error, recargar } = useEstadoProceso(colegio, esSlep(rol));
  const acciones = useAccionesProceso(colegio);
  const [motivo, setMotivo] = useState('');
  const [mostrarSae, setMostrarSae] = useState(false);

  if (cargando && !estado) return null;
  if (error && !estado) return null; // el banner es informativo: un error no debe bloquear la pantalla
  if (!estado) return null;
  if (estado.no_disponible) return null;
  if (estado.estado === 'cerrado') return null;

  const e = ETIQUETA_ESTADO[estado.estado];
  const activo = estado.estado === 'activo';
  const obligatorios = estado.checklist.filter((i) => i.obligatorio);
  const pendientesObligatorios = obligatorios.filter((i) => !i.ok);
  const pasoSiguiente = estado.paso_siguiente ?? 'cursos';
  const motivos = estado.motivos_no_activar ?? estado.faltantes;

  const ejecutar = async (f: () => Promise<unknown>) => {
    const r = await f();
    if (r) recargar();
  };

  return (
    <section
      aria-label={`Proceso de matrícula ${ANIO_PROCESO}`}
      className={`rounded-xl border p-4 space-y-3 ${activo ? 'bg-green-50 border-green-200' : 'bg-yellow-50 border-yellow-200'}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ClipboardList className="w-5 h-5 text-[#25306B]" />
          <h2 className="font-bold text-[#25306B]">Proceso de matrícula {ANIO_PROCESO}</h2>
          <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${e.clase}`}>{e.texto}</span>
        </div>
        {veDetalle && (
          <Link to="/proceso-anual" className="text-sm font-semibold text-blue-900 underline">
            {activo ? 'Ver proyección y cupos' : 'Configurar cursos y cupos'}
          </Link>
        )}
      </div>

      {nuevosSae > 0 && (
        <p role="status" className="flex flex-wrap items-center gap-2 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-900" data-testid="aviso-nuevos-sae">
          <span>
            {nuevosSae === 1
              ? 'Tiene 1 alumno nuevo asignado por el SAE sin matricular.'
              : `Tiene ${nuevosSae} alumnos nuevos asignados por el SAE sin matricular.`}
          </span>
          <InfoTip titulo="Nuevos SAE por matricular" texto={AYUDA_NUEVOS_SAE_POR_MATRICULAR} />
          {onVerNuevosSae && (
            <button type="button" onClick={onVerNuevosSae} className="font-semibold underline focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-900">
              Ver lista
            </button>
          )}
        </p>
      )}

      {!activo && (
        <p className="text-sm text-gray-700">
          {puedeConfirmar
            ? `Antes de matricular para ${ANIO_PROCESO}, confirme los cursos y cupos del colegio y complete los pasos pendientes.`
            : `El Director/a del colegio aún no activa el proceso ${ANIO_PROCESO}.`}
        </p>
      )}

      {veResumen && !activo && (
        <p className={`text-sm font-semibold ${pendientesObligatorios.length > 0 ? 'text-amber-900' : 'text-green-800'}`}>
          {pendientesObligatorios.length > 0
            ? `Faltan ${pendientesObligatorios.length} de ${obligatorios.length} pasos obligatorios.`
            : 'Los pasos obligatorios están completos.'}
        </p>
      )}
      {veResumen && !activo && (
        <ul className="space-y-1.5">
          {estado.checklist.map((i) => {
            const pendiente = !i.ok;
            const destacado = pendiente && i.obligatorio;
            const contenido = (
              <>
                {i.ok
                  ? <CheckCircle2 className="w-4 h-4 mt-0.5 text-green-700 shrink-0" aria-label="Completo" />
                  : destacado
                    ? <AlertTriangle className="w-4 h-4 mt-0.5 text-amber-700 shrink-0" aria-label="Pendiente" />
                    : <Circle className="w-4 h-4 mt-0.5 text-gray-400 shrink-0" aria-label="Pendiente (opcional)" />}
                <span className={`flex-1 ${i.ok ? 'text-gray-700' : 'text-gray-900 font-medium'}`}>
                  {NOMBRE_ITEM[i.codigo] ?? i.codigo}
                  {!i.obligatorio && <span className="text-gray-500 font-normal"> (opcional)</span>}
                  {i.detalle && <span className="block text-xs text-gray-600 font-normal">{i.detalle}</span>}
                </span>
                {pendiente && i.cantidad > 0 && (
                  <span className={`text-xs font-bold rounded-full px-2 py-0.5 whitespace-nowrap ${destacado ? 'bg-red-600 text-white' : 'bg-gray-200 text-gray-700'}`}>
                    {i.cantidad === 1 ? '1 pendiente' : `${i.cantidad} pendientes`}
                  </span>
                )}
                {puedeConfirmar && <ChevronRight className="w-4 h-4 mt-0.5 text-gray-500 shrink-0" aria-hidden="true" />}
              </>
            );
            const clase = `flex items-start gap-2 text-sm rounded-lg px-3 py-2 border ${destacado ? 'bg-amber-50 border-amber-300' : 'bg-white/60 border-transparent'}`;
            return (
              <li key={i.codigo}>
                {puedeConfirmar
                  ? <Link to={`/proceso-anual?paso=${i.paso}`} className={`${clase} hover:bg-amber-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-900`}>{contenido}</Link>
                  : <div className={clase}>{contenido}</div>}
              </li>
            );
          })}
        </ul>
      )}
      {!puedeConfirmar && veResumen && !activo && pendientesObligatorios.length > 0 && (
        <p className="text-sm text-gray-800 bg-white border border-gray-200 rounded-lg p-3">
          Pida a su Director/a que complete: {pendientesObligatorios.map((i) => NOMBRE_ITEM[i.codigo] ?? i.codigo).join('; ')}.
        </p>
      )}

      {puedeConfirmar && !activo && (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-2">
            {estado.estado === 'no_iniciado' && (
              <button
                className="bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800 disabled:opacity-50"
                disabled={acciones.trabajando} onClick={() => ejecutar(acciones.iniciar)}
              >
                Iniciar proceso
              </button>
            )}
            {estado.estado !== 'no_iniciado' && (
              <Link to={`/proceso-anual?paso=${pasoSiguiente}`} className="bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800">
                Continuar configuración
              </Link>
            )}
            <button
              className="bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-green-800 disabled:opacity-50"
              disabled={acciones.trabajando || !estado.puede_activar} onClick={() => ejecutar(acciones.activar)}
              aria-describedby="porque-no-activar"
            >
              Activar proceso {ANIO_PROCESO}
            </button>
            {estado.sae_estado === 'pendiente' && (
              <button
                className="border border-gray-300 bg-white px-4 py-2 rounded-lg text-sm font-semibold text-gray-700 hover:bg-gray-50"
                onClick={() => setMostrarSae((v) => !v)}
              >
                El SAE no aplica a este colegio
              </button>
            )}
          </div>
          {!estado.puede_activar && motivos.length > 0 && (
            <p id="porque-no-activar" className="text-sm text-amber-900">
              No se puede activar todavía. Falta: {motivos.join(' ')}
            </p>
          )}
          {mostrarSae && (
            <div className="bg-white border border-gray-200 rounded-lg p-3 space-y-2">
              <label className="text-sm text-gray-700 flex flex-col gap-1">
                Motivo (entre 10 y 500 caracteres)
                <textarea
                  className="border border-gray-300 rounded-lg px-3 py-2 text-sm" rows={2} maxLength={500}
                  value={motivo} onChange={(ev) => setMotivo(ev.target.value)}
                />
              </label>
              <button
                className="bg-blue-900 text-white px-3 py-1.5 rounded-lg text-sm font-semibold disabled:opacity-50"
                disabled={acciones.trabajando || motivo.trim().length < 10}
                onClick={async () => { const r = await acciones.saeNoAplica(motivo.trim()); if (r) { setMostrarSae(false); setMotivo(''); recargar(); } }}
              >
                Declarar que no aplica
              </button>
            </div>
          )}
        </div>
      )}

      {acciones.error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-2">{acciones.error}</p>}
      {acciones.mensaje && <p role="status" className="text-sm text-green-800">{acciones.mensaje}</p>}
    </section>
  );
}
