import { useEffect, useState } from 'react';
import TextoEnriquecido from './components/TextoEnriquecido';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Download, Lock, Pencil, Send, ShieldCheck, Trash2 } from 'lucide-react';
import {
  BASE, abrirPdfDocumento, fechaCorta, formatearFechaHora, llamarApi, mensajeError,
  type DetalleDocumento as Detalle,
} from './api';
import { ChipEstado } from './ListaDocumentos';
import { useDetalleDocumento, usePersonasColegio } from './hooks/useGestionDocumental';
import ModalFirmarDocumento, { type ViaFirma } from './components/ModalFirmarDocumento';

const entrada = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white w-full';
const botonBase = 'px-3 py-2 text-sm rounded-lg border disabled:opacity-50 flex items-center gap-1';
const ROLES_CENTRALES: { valor: string; texto: string }[] = [
  { valor: 'UATP', texto: 'UATP' },
  { valor: 'Planificacion_SLEP', texto: 'Planificación SLEP' },
  { valor: 'Visualizador_SLEP', texto: 'Visualizador SLEP' },
  { valor: 'Admision_SLEP', texto: 'Admisión SLEP' },
  { valor: 'admin_slep', texto: 'TI (admin SLEP)' },
];

type Panel = null | 'enviar' | 'rechazar' | 'anular' | 'adenda' | 'compartir';

const nombreItem = (x: unknown): string => (typeof x === 'string' ? x : (x as any)?.nombre ?? '');

function Contenido({ doc }: { doc: Detalle }) {
  const c = doc.contenido ?? {};
  if (doc.tipo === 'memorandum') {
    return (
      <div className="space-y-2 text-sm">
        <p><span className="font-semibold">De:</span> {c.remitente}</p>
        {c.fecha && <p><span className="font-semibold">Fecha:</span> {fechaCorta(c.fecha)}</p>}
        <p><span className="font-semibold">Materia:</span> {c.materia}</p>
        <TextoEnriquecido valor={c.cuerpo} html={c.formato_texto === 'html'} className="border-t pt-2" />
      </div>
    );
  }
  return (
    <div className="space-y-3 text-sm">
      {c.adenda_motivo && <p className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2"><span className="font-semibold">Motivo de la adenda:</span> {c.adenda_motivo}</p>}
      <p>
        <span className="font-semibold">Fecha:</span> {fechaCorta(c.fecha)}
        {c.hora_inicio && <> · <span className="font-semibold">Inicio:</span> {c.hora_inicio}</>}
        {c.hora_termino && <> · <span className="font-semibold">Término:</span> {c.hora_termino}</>}
        {c.lugar && <> · <span className="font-semibold">Lugar:</span> {c.lugar}</>}
      </p>
      {(c.asistentes ?? []).length > 0 && (
        <div><p className="font-semibold">Asistentes</p>
          <ul className="list-disc pl-5">{c.asistentes.map((a: any, i: number) => <li key={i}>{nombreItem(a)}{a?.cargo ? `, ${a.cargo}` : ''}</li>)}</ul></div>
      )}
      {(c.temas ?? []).length > 0 && (
        <div><p className="font-semibold">Temas tratados</p>
          <ol className="list-decimal pl-5 space-y-1">{c.temas.map((t: any, i: number) => (
            <li key={i}>{typeof t === 'string' ? t : <><span className="font-medium">{t.titulo}</span>{t.desarrollo && <TextoEnriquecido valor={t.desarrollo} html={c.formato_texto === 'html'} className="text-gray-700" />}</>}</li>
          ))}</ol></div>
      )}
      {(c.acuerdos ?? []).length > 0 && (
        <div><p className="font-semibold">Acuerdos</p>
          <ul className="list-disc pl-5">{c.acuerdos.map((a: any, i: number) => (
            <li key={i}>{a.descripcion}{a.responsable ? ` · Responsable: ${a.responsable}` : ''}{a.plazo ? ` · Plazo: ${fechaCorta(a.plazo)}` : ''}</li>
          ))}</ul></div>
      )}
      {c.observaciones && <div><p className="font-semibold">Observaciones:</p><TextoEnriquecido valor={c.observaciones} html={c.formato_texto === 'html'} /></div>}
    </div>
  );
}

export default function DetalleDocumento() {
  const { id } = useParams();
  const idDoc = Number(id);
  const navegar = useNavigate();
  const { doc, cargando, trabajando, error, setError, aviso, setAviso, eventos, cargar, ejecutar, accion, setDoc } = useDetalleDocumento(idDoc);
  const { firmantes, internos } = usePersonasColegio();

  const [panel, setPanel] = useState<Panel>(null);
  const [motivo, setMotivo] = useState('');
  const [extras, setExtras] = useState<number[]>([]);
  const [objetivo, setObjetivo] = useState('');
  const [motivoAcceso, setMotivoAcceso] = useState('');
  const [firmaAbierta, setFirmaAbierta] = useState(false);
  const [firmando, setFirmando] = useState(false);
  const [errorFirma, setErrorFirma] = useState('');
  const [bloqueado, setBloqueado] = useState(false);
  const [mineducCaido, setMineducCaido] = useState<{ respaldoDisponible: boolean } | null>(null);
  const [tieneRun, setTieneRun] = useState(true);

  useEffect(() => {
    llamarApi<{ tiene_run: boolean }>('/firma/estado').then((e) => setTieneRun(!!e.tiene_run)).catch(() => setTieneRun(true));
  }, []);

  const cerrarPanel = () => { setPanel(null); setMotivo(''); setObjetivo(''); setMotivoAcceso(''); };

  if (cargando) return <p className="text-sm text-gray-400">Cargando…</p>;
  if (!doc) {
    return (
      <div className="space-y-3">
        <Link to="/documentos" className="text-sm text-blue-900 flex items-center gap-1"><ArrowLeft className="w-4 h-4" /> Volver a Mis documentos</Link>
        <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-3 py-2">{error || 'Documento no encontrado.'}</div>
      </div>
    );
  }
  const p = doc.permisos;

  const abrirPdf = async () => {
    setError('');
    try { await abrirPdfDocumento(doc.id); } catch (e) { setError(mensajeError(e)); }
  };

  const enviarAFirma = async () => {
    setError('');
    try {
      await ejecutar(`/enviar-a-firma`, 'POST', { firmantes_extra: extras }, 'Documento enviado a firma.');
      cerrarPanel();
      await cargar();
    } catch (e) {
      const det = (e as any)?.detalle;
      if (det && typeof det === 'object' && Array.isArray(det.sin_run) && det.sin_run.length) {
        setError(`${det.mensaje ?? 'Faltan datos de firma.'} Sin RUN registrado en «Mi firma»: ${det.sin_run.map((x: any) => nombreItem(x) || x).join(', ')}.`);
      } else {
        setError(mensajeError(e));
      }
    }
  };

  const firmar = async (via: ViaFirma, codigo: string) => {
    setFirmando(true);
    setErrorFirma('');
    setBloqueado(false);
    try {
      const r = await llamarApi<Detalle>(`${BASE}/${doc.id}/firmar`, { metodo: 'POST', cuerpo: { via, codigo } });
      setDoc(r);
      setFirmaAbierta(false);
      setMineducCaido(null);
      setAviso(r.resultado_firma?.cerrado ? 'Documento firmado por todos los firmantes y cerrado.' : 'Su firma quedó registrada. Faltan otros firmantes.');
      await cargar();
    } catch (e) {
      const err = e as Error & { status?: number; detalle?: any };
      if (err.status === 429) setBloqueado(true);
      if (err.status === 503 && err.detalle?.codigo === 'MINEDUC_NO_DISPONIBLE') {
        // Los documentos se firman solo con Mineduc: el respaldo TOTP no se ofrece aqui.
        setMineducCaido({ respaldoDisponible: false });
      }
      // Un 422 (codigo incorrecto) deja el modal abierto para reintentar. Nunca es 401, asi que no cierra la sesion.
      setErrorFirma(err.message || 'No se pudo firmar.');
    } finally {
      setFirmando(false);
    }
  };

  const crearAdenda = async () => {
    if (!motivo.trim()) { setError('Indique el motivo de la adenda.'); return; }
    try {
      const r = await ejecutar<Detalle>('/adenda', 'POST', { motivo: motivo.trim() });
      cerrarPanel();
      navegar(`/documentos/${r.id}/editar`);
    } catch (e) { setError(mensajeError(e)); }
  };

  const compartir = async () => {
    if (!objetivo) { setError('Elija con quién compartir.'); return; }
    const [tipo, valor] = objetivo.split(':');
    const cuerpo = tipo === 'rol' ? { rol: valor, motivo: motivoAcceso.trim() || undefined } : { id_usuario: Number(valor), motivo: motivoAcceso.trim() || undefined };
    if (await accion('/acceso', 'POST', cuerpo, 'Acceso concedido. Queda registrado en la bitácora.')) cerrarPanel();
  };

  const distribuir = async () => {
    try {
      const r = await ejecutar<{ encolados: number; adjunto: boolean }>('/distribuir', 'POST', {}, undefined);
      setAviso(`Memorándum en cola de envío: ${r.encolados} correo(s)${r.adjunto ? ' con PDF adjunto' : ' sin adjunto (documento sensible)'}.`);
      await cargar();
    } catch (e) { setError(mensajeError(e)); }
  };

  const eliminar = async () => {
    if (!window.confirm('¿Eliminar este borrador? Esta acción no se puede deshacer.')) return;
    try { await ejecutar('', 'DELETE'); navegar('/documentos'); } catch (e) { setError(mensajeError(e)); }
  };

  const revocar = async (idAcceso: number) => {
    await accion(`/acceso/${idAcceso}`, 'DELETE', undefined, 'Acceso revocado.');
  };

  const pendienteMio = p.firmar;

  return (
    <div className="space-y-5 max-w-4xl">
      <Link to="/documentos" className="text-sm text-blue-900 flex items-center gap-1"><ArrowLeft className="w-4 h-4" /> Volver a Mis documentos</Link>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-sm text-gray-500">{doc.etiqueta_tipo}{doc.es_adenda && ' · Adenda'}</p>
          <h1 className="text-2xl font-bold text-blue-900">{doc.titulo || 'Sin título'}</h1>
          <p className="text-sm text-gray-600 mt-1">
            <span className="font-mono">{doc.folio_texto ?? 'Sin folio (se asigna al enviar a firma)'}</span>
            {doc.nombre_establecimiento && <> · {doc.nombre_establecimiento}</>} · Redactor: {doc.nombre_redactor}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {doc.sensible && <span className="inline-flex items-center gap-1 text-xs font-semibold text-red-700 border border-red-200 bg-red-50 rounded-full px-2 py-0.5"><Lock className="w-3 h-3" /> Sensible</span>}
          <ChipEstado estado={doc.estado} />
        </div>
      </div>

      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-3 py-2">{error}</div>}
      {aviso && <div className="rounded-lg border border-emerald-200 bg-emerald-50 text-emerald-800 text-sm px-3 py-2">{aviso}</div>}
      {doc.estado === 'rechazado' && doc.motivo_rechazo && <div className="rounded-lg border border-red-200 bg-red-50 text-sm px-3 py-2"><span className="font-semibold">Rechazado:</span> {doc.motivo_rechazo}. Un documento rechazado no se reabre: cree uno nuevo.</div>}
      {doc.estado === 'anulado' && doc.motivo_anulacion && <div className="rounded-lg border border-red-300 bg-red-100 text-sm px-3 py-2"><span className="font-semibold">Anulado:</span> {doc.motivo_anulacion}</div>}

      <div className="flex flex-wrap gap-2">
        <button onClick={abrirPdf} className={`${botonBase} border-gray-300 hover:bg-gray-50`}><Download className="w-4 h-4" /> {doc.estado === 'firmado' ? 'Descargar PDF' : 'Vista previa PDF'}</button>
        {p.editar && <Link to={`/documentos/${doc.id}/editar`} className={`${botonBase} border-gray-300 hover:bg-gray-50`}><Pencil className="w-4 h-4" /> Editar</Link>}
        {p.enviar_a_firma && <button onClick={() => setPanel('enviar')} className={`${botonBase} bg-blue-900 text-white border-blue-900 hover:bg-blue-800`}><Send className="w-4 h-4" /> Enviar a firma</button>}
        {p.retirar_de_firma && <button disabled={trabajando} onClick={() => accion('/retirar-de-firma', 'POST', {}, 'Documento devuelto a borrador.')} className={`${botonBase} border-gray-300 hover:bg-gray-50`}>Retirar de firma</button>}
        {pendienteMio && <button onClick={() => { setErrorFirma(''); setFirmaAbierta(true); }} className={`${botonBase} bg-emerald-700 text-white border-emerald-700 hover:bg-emerald-600`}><ShieldCheck className="w-4 h-4" /> Firmar</button>}
        {p.rechazar && <button onClick={() => setPanel('rechazar')} className={`${botonBase} border-red-300 text-red-700 hover:bg-red-50`}>Rechazar</button>}
        {p.adenda && <button onClick={() => setPanel('adenda')} className={`${botonBase} border-gray-300 hover:bg-gray-50`}>Crear adenda</button>}
        {p.compartir && <button onClick={() => setPanel('compartir')} className={`${botonBase} border-gray-300 hover:bg-gray-50`}>Compartir con nivel central</button>}
        {p.distribuir && <button disabled={trabajando} onClick={distribuir} className={`${botonBase} border-blue-900 text-blue-900 hover:bg-blue-50`}>Distribuir por correo</button>}
        {p.anular && <button onClick={() => setPanel('anular')} className={`${botonBase} border-red-300 text-red-700 hover:bg-red-50`}>Anular</button>}
        {p.eliminar && <button disabled={trabajando} onClick={eliminar} className={`${botonBase} border-red-300 text-red-700 hover:bg-red-50`}><Trash2 className="w-4 h-4" /> Eliminar borrador</button>}
      </div>

      {panel && (
        <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
          {panel === 'enviar' && (
            <>
              <h2 className="font-semibold text-gray-800">Enviar a firma</h2>
              <p className="text-sm text-gray-600">Firman por defecto usted y el Director/a del colegio. Todos los firmantes deben tener su RUN registrado en «Mi firma». Al enviar se asigna el folio y el contenido queda bloqueado.</p>
              {firmantes.length > 0 && (
                <fieldset className="space-y-1">
                  <legend className="text-sm text-gray-600">Firmantes adicionales</legend>
                  {firmantes.map((f) => (
                    <label key={f.id_usuario} className="flex items-center gap-2 text-sm">
                      <input type="checkbox" checked={extras.includes(f.id_usuario)}
                        onChange={(e) => setExtras(e.target.checked ? [...extras, f.id_usuario] : extras.filter((x) => x !== f.id_usuario))} />
                      {f.nombre} <span className="text-gray-500">({f.rol})</span>
                      {f.tiene_run === false && <span className="text-xs text-amber-700">sin RUN registrado</span>}
                    </label>
                  ))}
                </fieldset>
              )}
              <div className="flex gap-2 justify-end">
                <button onClick={cerrarPanel} className={`${botonBase} border-gray-300`}>Cancelar</button>
                <button disabled={trabajando} onClick={enviarAFirma} className={`${botonBase} bg-blue-900 text-white border-blue-900`}>Enviar a firma</button>
              </div>
            </>
          )}
          {(panel === 'rechazar' || panel === 'anular') && (
            <>
              <h2 className="font-semibold text-gray-800">{panel === 'rechazar' ? 'Rechazar documento' : 'Anular documento'}</h2>
              <p className="text-sm text-gray-600">
                {panel === 'rechazar' ? 'El documento queda rechazado y no se reabre. Indique el motivo.' : 'Solo la Dirección puede anular. El documento y su PDF se conservan y el verificador lo mostrará como anulado.'}
              </p>
              <label className="text-sm text-gray-600 flex flex-col gap-1">Motivo
                <textarea rows={3} maxLength={1000} value={motivo} onChange={(e) => setMotivo(e.target.value)} className={entrada} />
              </label>
              <div className="flex gap-2 justify-end">
                <button onClick={cerrarPanel} className={`${botonBase} border-gray-300`}>Cancelar</button>
                <button disabled={trabajando || !motivo.trim()} className={`${botonBase} bg-red-700 text-white border-red-700`}
                  onClick={async () => { if (await accion(panel === 'rechazar' ? '/rechazar' : '/anular', 'POST', { motivo: motivo.trim() }, panel === 'rechazar' ? 'Documento rechazado.' : 'Documento anulado.')) cerrarPanel(); }}>
                  {panel === 'rechazar' ? 'Rechazar' : 'Anular'}
                </button>
              </div>
            </>
          )}
          {panel === 'adenda' && (
            <>
              <h2 className="font-semibold text-gray-800">Crear adenda</h2>
              <p className="text-sm text-gray-600">El documento firmado no se modifica. La adenda es un documento nuevo que cita el folio y la huella del original y sigue el mismo flujo de firma. Se crea como borrador y se abre para que escriba el texto corregido.</p>
              <label className="text-sm text-gray-600 flex flex-col gap-1">Motivo de la adenda
                <input value={motivo} maxLength={500} onChange={(e) => setMotivo(e.target.value)} className={entrada} />
              </label>
              <div className="flex gap-2 justify-end">
                <button onClick={cerrarPanel} className={`${botonBase} border-gray-300`}>Cancelar</button>
                <button disabled={trabajando} onClick={crearAdenda} className={`${botonBase} bg-blue-900 text-white border-blue-900`}>Crear borrador de adenda</button>
              </div>
            </>
          )}
          {panel === 'compartir' && (
            <>
              <h2 className="font-semibold text-gray-800">Compartir con nivel central</h2>
              <p className="text-sm text-gray-600">UATP, Planificación SLEP y los demás perfiles centrales no ven los documentos del colegio salvo que usted los comparta. Cada acceso queda registrado.</p>
              <label className="text-sm text-gray-600 flex flex-col gap-1">Compartir con
                <select value={objetivo} onChange={(e) => setObjetivo(e.target.value)} className={entrada}>
                  <option value="">Elegir…</option>
                  <optgroup label="Perfil central (todas sus personas)">
                    {ROLES_CENTRALES.map((r) => <option key={r.valor} value={`rol:${r.valor}`}>{r.texto}</option>)}
                  </optgroup>
                  <optgroup label="Funcionario del colegio">
                    {internos.map((u) => <option key={u.id_usuario} value={`usuario:${u.id_usuario}`}>{u.nombre}</option>)}
                  </optgroup>
                </select>
              </label>
              <label className="text-sm text-gray-600 flex flex-col gap-1">Motivo (opcional)
                <input value={motivoAcceso} maxLength={300} onChange={(e) => setMotivoAcceso(e.target.value)} className={entrada} />
              </label>
              <div className="flex gap-2 justify-end">
                <button onClick={cerrarPanel} className={`${botonBase} border-gray-300`}>Cancelar</button>
                <button disabled={trabajando || !objetivo} onClick={compartir} className={`${botonBase} bg-blue-900 text-white border-blue-900`}>Compartir</button>
              </div>
            </>
          )}
        </div>
      )}

      <section className="bg-white rounded-xl border border-gray-200 p-4">
        <h2 className="font-semibold text-gray-800 mb-2">Contenido</h2>
        <Contenido doc={doc} />
      </section>

      <section className="bg-white rounded-xl border border-gray-200 p-4">
        <h2 className="font-semibold text-gray-800 mb-2">Firmantes</h2>
        {doc.firmantes.length === 0 ? <p className="text-sm text-gray-400">Aún no se envía a firma.</p> : (
          <ul className="divide-y divide-gray-100 text-sm">
            {doc.firmantes.map((f) => (
              <li key={f.id_usuario} className="py-1.5 flex flex-wrap items-center justify-between gap-2">
                <span>{f.nombre} <span className="text-gray-500">({f.rol_firma})</span></span>
                <span className={f.estado === 'firmado' ? 'text-emerald-700' : f.estado === 'rechazado' ? 'text-red-700' : 'text-amber-700'}>
                  {f.estado === 'firmado' ? `Firmó ${formatearFechaHora(f.firmado_en)}${f.via === 'totp_rgm' ? ' (respaldo, provisoria)' : ''}` : f.estado === 'rechazado' ? `Rechazó${f.motivo_rechazo ? `: ${f.motivo_rechazo}` : ''}` : 'Pendiente'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {doc.tipo === 'memorandum' && doc.destinatarios.length > 0 && (
        <section className="bg-white rounded-xl border border-gray-200 p-4">
          <h2 className="font-semibold text-gray-800 mb-2">Distribución</h2>
          <ul className="divide-y divide-gray-100 text-sm">
            {doc.destinatarios.map((d, i) => (
              <li key={d.id ?? i} className="py-1.5 flex flex-wrap items-center justify-between gap-2">
                <span><span className="text-xs text-gray-500 mr-2">{d.tipo === 'copia' ? 'Cc' : 'Para'}</span>{d.nombre || d.correo}{!d.id_usuario && <span className="ml-2 text-xs text-amber-700">externo</span>}</span>
                <span className={d.error ? 'text-red-700' : d.enviado_en ? 'text-emerald-700' : 'text-gray-400'}>
                  {d.error ? `Error de envío` : d.enviado_en ? `Enviado ${formatearFechaHora(d.enviado_en)}` : 'Sin enviar'}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {p.compartir && (
        <section className="bg-white rounded-xl border border-gray-200 p-4">
          <h2 className="font-semibold text-gray-800 mb-2">Accesos concedidos</h2>
          {(doc.accesos ?? []).length === 0 ? <p className="text-sm text-gray-400">Nadie más tiene acceso explícito.</p> : (
            <ul className="divide-y divide-gray-100 text-sm">
              {(doc.accesos ?? []).map((a) => (
                <li key={a.id} className="py-1.5 flex items-center justify-between gap-2">
                  <span>{a.rol ? `Perfil ${a.rol}` : a.nombre ?? `Usuario ${a.id_usuario}`}{a.motivo ? ` · ${a.motivo}` : ''}</span>
                  <button disabled={trabajando} onClick={() => revocar(a.id)} className="text-xs text-red-700 hover:underline">Revocar</button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {doc.codigo_verificacion && (
        <section className="bg-white rounded-xl border border-gray-200 p-4 text-sm space-y-1">
          <h2 className="font-semibold text-gray-800">Verificación</h2>
          <p>Código: <span className="font-mono">{doc.codigo_verificacion}</span> · <Link to={`/verificar?c=${encodeURIComponent(doc.codigo_verificacion)}`} className="text-blue-900 hover:underline">Abrir verificador</Link></p>
          {doc.huella_pdf && <p className="break-all text-gray-600">Huella SHA-256 del PDF: <span className="font-mono text-xs">{doc.huella_pdf}</span></p>}
          {doc.huella_contenido && <p className="break-all text-gray-600">Huella SHA-256 del contenido: <span className="font-mono text-xs">{doc.huella_contenido}</span></p>}
        </section>
      )}

      {p.ver_bitacora && eventos.length > 0 && (
        <section className="bg-white rounded-xl border border-gray-200 p-4">
          <h2 className="font-semibold text-gray-800 mb-2">Bitácora</h2>
          <ul className="divide-y divide-gray-100 text-sm">
            {eventos.map((ev, i) => (
              <li key={ev.id ?? i} className="py-1.5 flex flex-wrap justify-between gap-2">
                <span>{ev.accion ?? ev.evento}{(ev.nombre_usuario ?? ev.usuario) ? ` · ${ev.nombre_usuario ?? ev.usuario}` : ''}</span>
                <span className="text-gray-500">{formatearFechaHora(ev.creado_en ?? ev.fecha)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <ModalFirmarDocumento abierto={firmaAbierta} firmando={firmando} folio={doc.folio_texto} error={errorFirma} bloqueado={bloqueado}
        mineducCaido={mineducCaido} tieneRun={tieneRun} onCerrar={() => { setFirmaAbierta(false); setErrorFirma(''); setMineducCaido(null); }} onFirmar={firmar} />
    </div>
  );
}
