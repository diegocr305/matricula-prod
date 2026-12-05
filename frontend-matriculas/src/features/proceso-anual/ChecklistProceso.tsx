import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Circle, ClipboardList } from 'lucide-react';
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
}

/** Banner y checklist de activación del proceso anual al inicio de Admisión Escolar. Quien no confirma solo ve el estado. */
export default function ChecklistProceso({ colegio, rol }: Props) {
  const puedeConfirmar = puedeConfirmarProcesoAnual(rol);
  const veDetalle = puedeVerProcesoAnualColegio(rol);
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

      {!activo && (
        <p className="text-sm text-gray-700">
          {puedeConfirmar
            ? `Antes de matricular para ${ANIO_PROCESO}, confirme los cursos y cupos del colegio y complete los pasos pendientes.`
            : `El Director/a del colegio aún no activa el proceso ${ANIO_PROCESO}.`}
        </p>
      )}

      {veDetalle && !activo && (
        <ul className="space-y-1">
          {estado.checklist.map((i) => (
            <li key={i.codigo} className="flex items-start gap-2 text-sm">
              {i.ok
                ? <CheckCircle2 className="w-4 h-4 mt-0.5 text-green-700 shrink-0" aria-label="Completo" />
                : <Circle className="w-4 h-4 mt-0.5 text-gray-400 shrink-0" aria-label="Pendiente" />}
              <span className={i.ok ? 'text-gray-700' : 'text-gray-900 font-medium'}>
                {NOMBRE_ITEM[i.codigo] ?? i.codigo}
                {!i.obligatorio && <span className="text-gray-500 font-normal"> (opcional)</span>}
                {i.detalle && <span className="block text-xs text-gray-500 font-normal">{i.detalle}</span>}
              </span>
            </li>
          ))}
        </ul>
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
            <button
              className="bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-green-800 disabled:opacity-50"
              disabled={acciones.trabajando || !estado.puede_activar} onClick={() => ejecutar(acciones.activar)}
              title={estado.puede_activar ? '' : 'Complete los pasos obligatorios para activar.'}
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
