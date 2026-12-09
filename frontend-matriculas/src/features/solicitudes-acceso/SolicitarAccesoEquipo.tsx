import { useSearchParams } from 'react-router-dom';
import { UserPlus, Trash2, Send, Users } from 'lucide-react';
import Badge from '../../components/Badge';
import { CLASE_INPUT, CLASE_PRIMARIO, CLASE_SECUNDARIO } from '../usuarios/components/ModalBase';
import { formatearFecha } from '../usuarios/api';
import { puedeSolicitarAccesoEquipo, rolActual } from '../../config/roles';
import {
  ETIQUETA_ESTADO, FUNCIONES, MAX_PERSONAS, OBSERVACION_MAX, ROLES_SOLICITABLES, aceptaCursosRol, funcionPorClave,
} from '../../config/solicitudAcceso';
import type { ClaveFuncion, RolSolicitable } from '../../config/solicitudAcceso';
import { ANIO_SOLICITUD, useSolicitudesAcceso } from './hooks/useSolicitudesAcceso';

const TONO_ESTADO = { pendiente: 'aviso', aprobada: 'exito', rechazada: 'peligro', cancelada: 'neutro' } as const;
const etiquetaPerfil = (rol: string) => ROLES_SOLICITABLES.find(r => r.rol === rol)?.etiqueta ?? rol;

/** Pantalla del Director/a: pide a UATP que agregue personas a su equipo (funcion, perfil y cursos). */
export default function SolicitarAccesoEquipo() {
  const [params] = useSearchParams();
  const permitido = puedeSolicitarAccesoEquipo(rolActual());
  const h = useSolicitudesAcceso(params.get('funcion'));

  if (!permitido) {
    return (
      <div className="max-w-3xl mx-auto bg-white rounded-lg border border-gray-200 p-6">
        <h1 className="text-xl font-bold text-[#25306B]">Solicitar acceso para mi equipo</h1>
        <p role="alert" className="mt-3 text-sm text-gray-700">
          Esta opción es solo para el Director/a del establecimiento. Si necesita otro perfil o acceso, pídalo a su Director/a.
        </p>
      </div>
    );
  }

  const hayPendienteSae = h.personas.some(p => p.funcion === 'encargado_sae');
  const incompleta = h.personas.some(p => !p.nombre.trim() || !p.correo.trim() || (funcionPorClave(p.funcion)?.exigeCursos && p.cursos.length === 0));

  return (
    <div className="space-y-5 max-w-5xl mx-auto pb-10">
      <div className="flex items-center gap-3">
        <Users className="w-7 h-7 text-[#25306B]" aria-hidden="true" />
        <div>
          <h1 className="text-2xl font-bold text-[#25306B]">Solicitar acceso para mi equipo</h1>
          <p className="text-sm text-gray-500">Indique a quién quiere agregar y con qué función. UATP revisa la solicitud y le avisa el resultado.</p>
        </div>
      </div>

      <section className="bg-white rounded-lg border border-gray-200 p-4 grid grid-cols-1 md:grid-cols-3 gap-3" aria-label="Datos de quien solicita">
        <div>
          <p className="text-xs font-bold text-gray-600">Establecimiento</p>
          <p className="text-sm text-gray-800">{h.perfil?.establecimiento ? `${h.perfil.establecimiento.rbd} · ${h.perfil.establecimiento.nombre}` : 'Cargando…'}</p>
        </div>
        <div>
          <p className="text-xs font-bold text-gray-600">Solicitante</p>
          <p className="text-sm text-gray-800">{h.perfil?.nombre || '—'}</p>
        </div>
        <div>
          <p className="text-xs font-bold text-gray-600">Correo</p>
          <p className="text-sm text-gray-800">{h.perfil?.correo || '—'}</p>
        </div>
      </section>

      {h.noDisponible && (
        <p role="alert" className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-3 py-2">
          Las solicitudes de acceso aún no están habilitadas en el sistema. Avise al Área de Tecnología e Informática.
        </p>
      )}

      <section className="space-y-3" aria-label="Personas a agregar">
        {h.personas.map((p, i) => {
          const funcion = funcionPorClave(p.funcion)!;
          const acepta = aceptaCursosRol(p.rol);
          const exige = p.rol === 'Docente_Jefe';
          return (
            <fieldset key={p.uid} className="bg-white rounded-lg border border-gray-200 p-4 space-y-3">
              <legend className="px-1 text-sm font-bold text-[#25306B]">Persona {i + 1}</legend>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`nombre-${p.uid}`} className="block text-xs font-bold text-gray-600 mb-1">Nombre completo</label>
                  <input id={`nombre-${p.uid}`} className={CLASE_INPUT} value={p.nombre} maxLength={160} onChange={e => h.cambiarPersona(p.uid, { nombre: e.target.value })} />
                </div>
                <div>
                  <label htmlFor={`correo-${p.uid}`} className="block text-xs font-bold text-gray-600 mb-1">Correo institucional (@slepvalparaiso.cl)</label>
                  <input id={`correo-${p.uid}`} type="email" className={CLASE_INPUT} value={p.correo} maxLength={200} placeholder="nombre.apellido@slepvalparaiso.cl" onChange={e => h.cambiarPersona(p.uid, { correo: e.target.value })} />
                </div>
                <div>
                  <label htmlFor={`funcion-${p.uid}`} className="block text-xs font-bold text-gray-600 mb-1">Función</label>
                  <select id={`funcion-${p.uid}`} className={CLASE_INPUT} value={p.funcion} onChange={e => h.cambiarFuncion(p.uid, e.target.value as ClaveFuncion)}>
                    {FUNCIONES.map(f => <option key={f.clave} value={f.clave}>{f.etiqueta}</option>)}
                  </select>
                </div>
                <div>
                  <label htmlFor={`perfil-${p.uid}`} className="block text-xs font-bold text-gray-600 mb-1">Perfil que se pide</label>
                  <select id={`perfil-${p.uid}`} className={CLASE_INPUT} value={p.rol} onChange={e => h.cambiarPersona(p.uid, { rol: e.target.value as RolSolicitable, cursos: [] })}>
                    {ROLES_SOLICITABLES.map(r => <option key={r.rol} value={r.rol}>{r.etiqueta}</option>)}
                  </select>
                </div>
              </div>
              <p className="text-xs text-gray-600 bg-blue-50 border border-blue-100 rounded px-3 py-2">{funcion.ayuda}</p>

              {acepta && (
                <div>
                  <p className="block text-xs font-bold text-gray-600 mb-1">
                    Cursos {ANIO_SOLICITUD} {exige ? '(obligatorio, al menos uno)' : '(opcional: sin marcar, ve todo el colegio)'}
                  </p>
                  {h.cursos.length === 0 && <p className="text-xs text-gray-500">Aún no hay cursos {ANIO_SOLICITUD} en su establecimiento (se crean al confirmar la estructura en «Proceso de matrícula» o al matricular).{exige ? ' Para un Profesor/a jefe necesita al menos un curso; mientras tanto puede solicitar los demás perfiles.' : ' Puede enviar la solicitud igual.'}</p>}
                  <div className="flex flex-wrap gap-2">
                    {h.cursos.map(c => {
                      const marcado = p.cursos.includes(c.etiqueta);
                      return (
                        <label key={c.clave} className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs cursor-pointer ${marcado ? 'bg-[#006BB9] text-white border-[#006BB9]' : 'bg-white text-gray-700 border-gray-300'}`}>
                          <input
                            type="checkbox" className="sr-only" checked={marcado}
                            onChange={() => h.cambiarPersona(p.uid, { cursos: marcado ? p.cursos.filter(x => x !== c.etiqueta) : [...p.cursos, c.etiqueta] })}
                          />
                          {c.etiqueta}
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}

              <div>
                <label htmlFor={`obs-${p.uid}`} className="block text-xs font-bold text-gray-600 mb-1">Observación (opcional)</label>
                <input id={`obs-${p.uid}`} className={CLASE_INPUT} value={p.observacion} maxLength={OBSERVACION_MAX} onChange={e => h.cambiarPersona(p.uid, { observacion: e.target.value })} />
              </div>
              {h.personas.length > 1 && (
                <button type="button" onClick={() => h.quitarPersona(p.uid)} className="inline-flex items-center gap-1 text-xs font-semibold text-red-700 hover:underline">
                  <Trash2 size={14} aria-hidden="true" /> Quitar esta persona
                </button>
              )}
            </fieldset>
          );
        })}
      </section>

      <div className="flex flex-wrap gap-2">
        <button type="button" className={CLASE_SECUNDARIO} disabled={h.personas.length >= MAX_PERSONAS} onClick={() => h.agregarPersona()}>
          <UserPlus size={16} aria-hidden="true" /> Agregar otra persona
        </button>
        <button type="button" className={CLASE_SECUNDARIO} disabled={hayPendienteSae || h.personas.length >= MAX_PERSONAS} onClick={() => h.agregarPersona('encargado_sae')}>
          Preseleccionar Encargado/a SAE
        </button>
      </div>

      {h.error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{h.error}</p>}
      {h.exito && <p role="status" className="text-sm text-green-800 bg-green-50 border border-green-200 rounded-md px-3 py-2">{h.exito}</p>}

      <div>
        <button type="button" className={CLASE_PRIMARIO} disabled={h.enviando || incompleta || h.noDisponible} onClick={h.enviar}>
          <Send size={16} aria-hidden="true" /> {h.enviando ? 'Enviando…' : 'Enviar solicitud a UATP'}
        </button>
        {incompleta && <p className="mt-1 text-xs text-gray-500">Complete el nombre y el correo de cada persona (y los cursos del profesor/a jefe) para enviar.</p>}
      </div>

      <section className="space-y-2" aria-label="Mis solicitudes">
        <h2 className="text-lg font-bold text-[#25306B]">Mis solicitudes</h2>
        <div className="bg-white rounded-lg border border-gray-200 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-[#EDF0F5] text-left text-xs uppercase tracking-wide text-gray-600">
              <tr>
                <th scope="col" className="px-4 py-2.5">Persona</th>
                <th scope="col" className="px-4 py-2.5">Función y perfil</th>
                <th scope="col" className="px-4 py-2.5">Estado</th>
                <th scope="col" className="px-4 py-2.5">Fecha</th>
                <th scope="col" className="px-4 py-2.5"><span className="sr-only">Acciones</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {h.mias.length === 0 && <tr><td colSpan={5} className="px-4 py-5 text-center text-gray-500">Aún no ha enviado solicitudes.</td></tr>}
              {h.mias.map(s => (
                <tr key={s.id}>
                  <td className="px-4 py-2.5"><p className="font-medium">{s.nombre}</p><p className="text-xs text-gray-500">{s.correo}</p></td>
                  <td className="px-4 py-2.5">
                    <p>{funcionPorClave(s.funcion)?.etiqueta ?? s.funcion}</p>
                    <p className="text-xs text-gray-500">{etiquetaPerfil(s.rol_aprobado ?? s.rol_solicitado)}{s.cursos.length > 0 ? ` · ${s.cursos.map(c => c.curso).join(', ')}` : ''}</p>
                  </td>
                  <td className="px-4 py-2.5">
                    <Badge tono={TONO_ESTADO[s.estado]}>{ETIQUETA_ESTADO[s.estado]}</Badge>
                    {s.estado === 'rechazada' && s.motivo_resolucion && <p className="mt-1 text-xs text-red-700">Motivo: {s.motivo_resolucion}</p>}
                  </td>
                  <td className="px-4 py-2.5 whitespace-nowrap">{formatearFecha(s.creado_en)}</td>
                  <td className="px-4 py-2.5 text-right">
                    {s.estado === 'pendiente' && (
                      <button type="button" onClick={() => h.cancelar(s.id)} className="text-xs font-semibold text-red-700 hover:underline">Cancelar</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
