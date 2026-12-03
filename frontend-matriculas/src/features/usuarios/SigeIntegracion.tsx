import { useState } from 'react';
import { RefreshCw, PlugZap, Send, AlertTriangle } from 'lucide-react';
import Badge from '../../components/Badge';
import ModalConfirmar from './components/ModalConfirmar';
import { CLASE_INPUT, CLASE_PRIMARIO, CLASE_SECUNDARIO } from './components/ModalBase';
import { formatearFecha } from './api';
import { useSigeIntegracion } from './hooks/useSigeIntegracion';

interface SigeIntegracionProps {
  colegios: { id_establecimiento: number; rbd: string; nombre: string }[];
}

const hoyISO = () => {
  const d = new Date();
  const mes = String(d.getMonth() + 1).padStart(2, '0');
  const dia = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${mes}-${dia}`;
};

/** Integración con el web service SIGE (Mineduc): estado, prueba de conexión, envío de asistencia y bitácora. Solo TI. */
export default function SigeIntegracion({ colegios }: SigeIntegracionProps) {
  const h = useSigeIntegracion();
  const [colegio, setColegio] = useState('');
  const [curso, setCurso] = useState('');
  const [fecha, setFecha] = useState(hoyISO());
  const [confirmar, setConfirmar] = useState(false);
  const e = h.estado;
  const nombreColegio = colegios.find(c => String(c.id_establecimiento) === colegio);

  const cambiarColegio = (valor: string) => {
    setColegio(valor);
    setCurso('');
    h.cargarCursos(valor);
  };

  const ejecutarEnvio = () => {
    setConfirmar(false);
    h.enviarAsistencia(fecha, colegio, curso);
  };

  const filas: { etiqueta: string; valor: React.ReactNode }[] = e ? [
    { etiqueta: 'Ambiente', valor: <Badge tono={e.ambiente === 'produccion' ? 'aviso' : 'info'}>{e.ambiente === 'produccion' ? 'Producción' : 'Certificación (pruebas)'}</Badge> },
    {
      etiqueta: 'Credenciales del convenio',
      valor: e.configurado ? <Badge tono="exito">Configuradas</Badge> : <Badge tono="peligro">Sin configurar</Badge>,
    },
    {
      etiqueta: 'Bitácora de envíos',
      valor: e.bitacora_disponible ? <Badge tono="exito">Disponible</Badge> : <Badge tono="peligro">Falta aplicar {e.migracion_pendiente ?? 'la migración'}</Badge>,
    },
  ] : [];

  return (
    <div className="space-y-5 max-w-5xl">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-[#25306B]">Integración con SIGE (Mineduc)</h2>
        <button type="button" onClick={() => { h.cargarEstado(); h.cargarBitacora(); }} className={CLASE_SECUNDARIO}>
          <RefreshCw size={14} aria-hidden="true" /> Actualizar
        </button>
      </div>

      {h.errorEstado && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{h.errorEstado}</p>}
      {!e && !h.errorEstado && <p className="text-sm text-gray-500" role="status">Cargando estado de la integración…</p>}

      {e && (
        <>
          {!e.configurado && (
            <p role="alert" className="flex items-start gap-2 text-sm text-amber-800 bg-amber-50 border border-amber-300 rounded-md px-3 py-2">
              <AlertTriangle size={16} className="shrink-0 mt-0.5" aria-hidden="true" />
              <span>Integración SIGE no configurada. Faltan estas variables de entorno del servidor: {e.faltantes.join(', ')}.</span>
            </p>
          )}
          <dl className="bg-white rounded-lg border border-gray-200 shadow-sm divide-y divide-gray-100">
            {filas.map(f => (
              <div key={f.etiqueta} className="px-4 py-2.5 flex flex-wrap items-center justify-between gap-2">
                <dt className="text-sm text-gray-600">{f.etiqueta}</dt>
                <dd className="text-sm text-gray-800">{f.valor}</dd>
              </div>
            ))}
          </dl>

          <div className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 space-y-2">
            <h3 className="text-sm font-bold text-[#25306B]">Probar conexión</h3>
            <p className="text-xs text-gray-500">Pide una semilla a SIGE para comprobar las credenciales. No se muestra la semilla.</p>
            <button type="button" disabled={h.probando || !e.configurado} onClick={h.probarConexion} className={CLASE_PRIMARIO}>
              <PlugZap size={14} aria-hidden="true" /> {h.probando ? 'Probando…' : 'Probar conexión'}
            </button>
            {h.mensajeProbar && (
              <p role="status" className={`text-sm ${h.mensajeProbar.ok ? 'text-emerald-700' : 'text-red-700'}`}>{h.mensajeProbar.texto}</p>
            )}
          </div>

          <div className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 space-y-3">
            <h3 className="text-sm font-bold text-[#25306B]">Enviar asistencia de un día</h3>
            <p className="text-xs text-gray-500">
              SIGE solo acepta el mes en curso. Se envían los días lectivos con asistencia tomada. Los alumnos con IPE (sin RUN) se omiten y se informan.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label htmlFor="sige-colegio" className="block text-xs font-bold text-gray-600 mb-1">Establecimiento</label>
                <select id="sige-colegio" value={colegio} onChange={ev => cambiarColegio(ev.target.value)} className={CLASE_INPUT}>
                  <option value="">Seleccione…</option>
                  {colegios.map(c => <option key={c.id_establecimiento} value={c.id_establecimiento}>{c.rbd} · {c.nombre}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="sige-curso" className="block text-xs font-bold text-gray-600 mb-1">Curso (opcional)</label>
                <select id="sige-curso" value={curso} onChange={ev => setCurso(ev.target.value)} disabled={!colegio} className={CLASE_INPUT}>
                  <option value="">Todos los cursos del colegio</option>
                  {h.cursos.map(c => <option key={c.id_curso} value={c.id_curso}>{c.curso_etiqueta}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="sige-fecha" className="block text-xs font-bold text-gray-600 mb-1">Fecha</label>
                <input id="sige-fecha" type="date" value={fecha} onChange={ev => setFecha(ev.target.value)} className={CLASE_INPUT} />
              </div>
            </div>
            <button type="button" disabled={h.enviando || !e.configurado || !colegio || !fecha} onClick={() => setConfirmar(true)} className={CLASE_PRIMARIO}>
              <Send size={14} aria-hidden="true" /> {h.enviando ? 'Enviando…' : 'Enviar asistencia del día'}
            </button>
            {h.errorEnvio && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{h.errorEnvio}</p>}
            {h.resultado && (
              <div role="status" className="space-y-2 text-sm">
                {h.resultado.envios.map(v => (
                  <div key={v.id_envio} className="border border-gray-200 rounded-md px-3 py-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tono={v.exito ? 'exito' : 'peligro'}>{v.glosa}</Badge>
                      <span>Grado {v.cod_grado} · letras {v.letras.join(', ')} · {v.presentes} presentes, {v.ausentes} ausentes</span>
                    </div>
                    {v.omitidos_sin_run > 0 && <p className="text-xs text-amber-800 mt-1">{v.omitidos_sin_run} alumno(s) sin RUN (IPE) no se enviaron.</p>}
                    {v.mensajes.map(m => <p key={m} className="text-xs text-gray-600 mt-1">{m}</p>)}
                  </div>
                ))}
                {h.resultado.rechazados.map(r => (
                  <p key={r.id_curso} className="text-xs text-amber-800 bg-amber-50 border border-amber-300 rounded-md px-3 py-1.5">{r.motivo}</p>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      <div className="space-y-2">
        <h3 className="text-sm font-bold text-[#25306B]">Bitácora de envíos</h3>
        {h.errorBitacora && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{h.errorBitacora}</p>}
        <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-[#EDF0F5] text-left text-xs uppercase tracking-wide text-gray-600">
              <tr>
                <th scope="col" className="px-4 py-2.5">Fecha de envío</th>
                <th scope="col" className="px-4 py-2.5">Operación</th>
                <th scope="col" className="px-4 py-2.5">Colegio</th>
                <th scope="col" className="px-4 py-2.5">Día</th>
                <th scope="col" className="px-4 py-2.5">Respuesta</th>
                <th scope="col" className="px-4 py-2.5">Reporte</th>
                <th scope="col" className="px-4 py-2.5"><span className="sr-only">Acciones</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {h.bitacora.length === 0 && (
                <tr><td colSpan={7} className="px-4 py-6 text-center text-gray-500">Aún no hay envíos registrados.</td></tr>
              )}
              {h.bitacora.map(b => (
                <tr key={b.id}>
                  <td className="px-4 py-2.5 whitespace-nowrap">{formatearFecha(b.creado_en)}</td>
                  <td className="px-4 py-2.5">{b.operacion}</td>
                  <td className="px-4 py-2.5">{b.rbd} · {b.establecimiento}</td>
                  <td className="px-4 py-2.5 whitespace-nowrap">{b.fecha ?? '—'}</td>
                  <td className="px-4 py-2.5">
                    {b.codigo_respuesta === null
                      ? <Badge tono="peligro" titulo={b.mensaje ?? undefined}>Sin respuesta</Badge>
                      : <Badge tono={b.codigo_respuesta === 1 ? 'exito' : 'peligro'} titulo={b.mensaje ?? undefined}>{b.glosa_respuesta}</Badge>}
                  </td>
                  <td className="px-4 py-2.5 text-xs">{b.glosa_reporte ?? '—'}</td>
                  <td className="px-4 py-2.5 text-right">
                    {b.operacion === 'asistencia' && b.codigo_envio && (
                      <button type="button" disabled={h.consultando === b.id} onClick={() => h.consultarReporte(b.id)} className={CLASE_SECUNDARIO}>
                        {h.consultando === b.id ? 'Consultando…' : 'Consultar reporte'}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {confirmar && (
        <ModalConfirmar
          titulo="Enviar asistencia a SIGE"
          mensaje={`¿Enviar a SIGE la asistencia del ${fecha} de ${curso ? 'un curso' : 'todos los cursos'} de ${nombreColegio ? `${nombreColegio.rbd} · ${nombreColegio.nombre}` : 'este establecimiento'}? El envío queda registrado en la bitácora.`}
          textoConfirmar="Enviar"
          onConfirmar={ejecutarEnvio}
          onCancelar={() => setConfirmar(false)}
        />
      )}
    </div>
  );
}
