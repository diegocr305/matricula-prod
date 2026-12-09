import { useEffect, useState } from 'react';
import { X, FileText, Upload, Loader2, AlertTriangle, Clock, CheckCircle2, Trash2, Phone, Mail, Home, ClipboardCheck } from 'lucide-react';
import { API_BASE_URL } from '../../../config/api';
import { useToast } from '../../../components/Toast';
import SubirArchivo from '../../../components/SubirArchivo';
import type { EstadoArchivo } from '../../../components/SubirArchivo';
import { enviarConProgreso } from '../../../utils/subirArchivo';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  idMatricula: number | null;
  estudiante?: string;
  puedeEditar: boolean;
  onCambio?: () => void;
  pestanaInicial?: 'documentos' | 'ausencia';
  // Observaciones de la matrícula: de ahí se leen los documentos declarados como «No presentó».
  observaciones?: string | null;
  // La matrícula espera la firma del apoderado y el usuario puede registrar la firma manual (papel).
  firmaPendiente?: boolean;
  // Abre el flujo de firma manual existente (el mismo modal de la grilla), en el paso de registro.
  onFirmaManual?: () => void;
}

const TIPO_FIRMA_MANUAL = '__firma_manual__';

// Marcador que escribe el backend: "[Documento pendiente] <Tipo>: <motivo>".
const extraerPendientes = (obs?: string | null): { tipo: string; motivo: string }[] =>
  Array.from((obs || '').matchAll(/\[Documento pendiente\]\s*([^:\n]+):\s*([^\n\[]*)/g)).map(m => ({ tipo: m[1].trim(), motivo: m[2].trim() }));

const TIPOS_GESTION: Record<string, { texto: string; icono: any }> = {
  llamada: { texto: 'i) Llamada telefónica', icono: Phone },
  correo_carta: { texto: 'ii) Correo electrónico o carta certificada', icono: Mail },
  visita: { texto: 'iii) Visita domiciliaria', icono: Home },
  informe_direccion: { texto: 'Informe fundado ratificado por la dirección', icono: ClipboardCheck },
};
const COLOR = { info: 'bg-blue-50 border-blue-200 text-blue-900', warning: 'bg-amber-50 border-amber-300 text-amber-900',
  danger: 'bg-red-50 border-red-300 text-red-900' } as const;
type EstadoSubida = { estado: EstadoArchivo; progreso: number } | null;
const TIPOS_ARCHIVO = '.pdf,.jpg,.jpeg,.png';
const MAX_BYTES = 5 * 1024 * 1024;
const inp = 'w-full border border-gray-300 rounded-lg p-2 text-sm outline-none focus:ring-2 focus:ring-blue-500 bg-white';

// Respaldos de la matrícula (Circular 30 / EDE) y procedimiento de ausencia prolongada (Res. Ex. 0432/2023).
export default function ModalRespaldos({ isOpen, onClose, idMatricula, estudiante, puedeEditar, onCambio, pestanaInicial = 'documentos', observaciones, firmaPendiente = false, onFirmaManual }: Props) {
  const { toast } = useToast();
  const [pestana, setPestana] = useState(pestanaInicial);
  const [docs, setDocs] = useState<any[]>([]);
  const [tipos, setTipos] = useState<Record<string, string>>({});
  const [seg, setSeg] = useState<any>(null);
  const [cargando, setCargando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [nuevoDoc, setNuevoDoc] = useState({ tipo: 'certificado_promocion', fecha: '', obs: '', archivo: null as File | null });
  const [subidaDoc, setSubidaDoc] = useState<EstadoSubida>(null);
  const [subidaGestion, setSubidaGestion] = useState<EstadoSubida>(null);
  const [inicio, setInicio] = useState('');
  const [gestion, setGestion] = useState({ tipo: 'llamada', fecha_hora: '', medio: '', contacto: false, detalle: '', archivo: null as File | null });

  const token = localStorage.getItem('token');
  const base = `${API_BASE_URL}/respaldos/matriculas/${idMatricula}`;
  const llamar = async (url: string, init: RequestInit = {}, onProgreso?: (p: number) => void) => {
    // con archivos se usa XMLHttpRequest para informar el avance (mismo endpoint y mismo token)
    if (init.body instanceof FormData) return enviarConProgreso(url, init.body, { token, metodo: init.method, onProgreso });
    const res = await fetch(url, { ...init, headers: { Authorization: `Bearer ${token}`, ...(init.headers || {}) } });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(d.detail || 'Error');
    return d;
  };

  const cargar = async () => {
    if (!idMatricula) return;
    setCargando(true);
    try {
      const [d, s] = await Promise.all([llamar(`${base}/documentos`), llamar(`${base}/ausencia`)]);
      setDocs(d.documentos); setTipos(d.tipos); setSeg(s.seguimiento);
    } catch (e: any) { toast.error(e.message); } finally { setCargando(false); }
  };
  // Cada apertura (o cambio de alumno) parte con el formulario limpio: no arrastrar el archivo ni los datos
  // del alumno anterior, para evitar adjuntar un documento a la matrícula equivocada.
  useEffect(() => {
    if (!isOpen) return;
    setPestana(pestanaInicial);
    setDocs([]); setSeg(null);
    setNuevoDoc({ tipo: 'certificado_promocion', fecha: '', obs: '', archivo: null });
    setSubidaDoc(null); setSubidaGestion(null); setInicio('');
    setGestion({ tipo: 'llamada', fecha_hora: '', medio: '', contacto: false, detalle: '', archivo: null });
    cargar();
    /* eslint-disable-next-line */
  }, [isOpen, idMatricula]);

  if (!isOpen || !idMatricula) return null;

  const ejecutar = async (fn: () => Promise<any>, ok: string) => {
    setEnviando(true);
    try { await fn(); toast.success(ok); await cargar(); onCambio?.(); }
    catch (e: any) { toast.error(e.message); } finally { setEnviando(false); }
  };

  const subirDoc = () => ejecutar(async () => {
    const f = new FormData();
    if (nuevoDoc.tipo === TIPO_FIRMA_MANUAL) throw new Error('Registre la ficha firmada como firma manual.');
    f.append('tipo', nuevoDoc.tipo); f.append('archivo', nuevoDoc.archivo as File);
    if (nuevoDoc.fecha) f.append('fecha_documento', nuevoDoc.fecha);
    if (nuevoDoc.obs) f.append('observacion', nuevoDoc.obs);
    setSubidaDoc({ estado: 'subiendo', progreso: 0 });
    try { await llamar(`${base}/documentos`, { method: 'POST', body: f }, (p) => setSubidaDoc({ estado: 'subiendo', progreso: p })); }
    catch (e) { setSubidaDoc({ estado: 'error', progreso: 100 }); throw e; }
    // Subido: queda en la lista de documentos de arriba; el formulario vuelve a quedar vacío.
    setSubidaDoc(null);
    setNuevoDoc({ ...nuevoDoc, fecha: '', obs: '', archivo: null });
  }, 'Documento adjuntado.');

  const verDoc = async (id: number) => {
    const res = await fetch(`${API_BASE_URL}/respaldos/documentos/${id}/archivo`, { headers: { Authorization: `Bearer ${token}` } });
    if (!res.ok) return toast.error('No se pudo abrir el documento.');
    window.open(URL.createObjectURL(await res.blob()), '_blank');
  };

  const anularDoc = (id: number) => {
    const motivo = window.prompt('Motivo para anular este documento (queda registrado):');
    if (!motivo) return;
    ejecutar(() => llamar(`${API_BASE_URL}/respaldos/documentos/${id}/anular`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ motivo }) }), 'Documento anulado.');
  };

  const abrirSeg = () => ejecutar(() => llamar(`${base}/ausencia`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ fecha_inicio_ausencia: inicio }) }),
    'Seguimiento iniciado.');

  const registrarGestion = () => ejecutar(async () => {
    const f = new FormData();
    f.append('tipo', gestion.tipo); f.append('fecha_hora', gestion.fecha_hora);
    f.append('contacto_logrado', String(gestion.contacto));
    if (gestion.medio) f.append('medio', gestion.medio);
    if (gestion.detalle) f.append('detalle', gestion.detalle);
    if (gestion.archivo) f.append('archivo', gestion.archivo);
    if (gestion.archivo) setSubidaGestion({ estado: 'subiendo', progreso: 0 });
    try { await llamar(`${base}/ausencia/gestiones`, { method: 'POST', body: f }, (p) => setSubidaGestion({ estado: 'subiendo', progreso: p })); }
    catch (e) { if (gestion.archivo) setSubidaGestion({ estado: 'error', progreso: 100 }); throw e; }
    setSubidaGestion(null);
    setGestion({ tipo: 'llamada', fecha_hora: '', medio: '', contacto: false, detalle: '', archivo: null });
  }, 'Gestión registrada.');

  const cerrarSeg = (resultado: string) => {
    if (!window.confirm('¿Cerrar el seguimiento? Esta acción queda registrada.')) return;
    ejecutar(() => llamar(`${base}/ausencia/cerrar`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ resultado }) }), 'Seguimiento cerrado.');
  };

  const darBaja = () => {
    if (!window.confirm('Se dará de BAJA al estudiante por ausencia prolongada (Res. Ex. 0432/2023). ¿Confirma?')) return;
    ejecutar(() => llamar(`${base}/ausencia/baja`, { method: 'POST' }), 'Baja registrada.');
  };

  const ev = seg?.evaluacion;
  const abierto = seg?.estado === 'abierto';

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-3xl max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between p-5 border-b">
          <div>
            <h3 className="text-lg font-bold text-gray-900">Respaldos de la matrícula</h3>
            {estudiante && <p className="text-sm text-gray-500">{estudiante}</p>}
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X /></button>
        </div>
        <div className="flex border-b px-5 gap-4 text-sm">
          {([['documentos', 'Documentos', FileText], ['ausencia', 'Ausencia prolongada', Clock]] as const).map(([k, t, I]) => (
            <button key={k} onClick={() => setPestana(k)}
              className={`py-3 flex items-center gap-2 font-semibold border-b-2 ${pestana === k ? 'border-blue-600 text-blue-700' : 'border-transparent text-gray-500'}`}>
              <I size={15} /> {t}{k === 'ausencia' && abierto && <span className="w-2 h-2 rounded-full bg-amber-500" />}
            </button>
          ))}
        </div>

        <div className="p-5 overflow-y-auto space-y-5">
          {cargando ? <div className="flex justify-center py-10"><Loader2 className="animate-spin text-blue-600" /></div> : pestana === 'documentos' ? (
            <>
              {firmaPendiente && onFirmaManual && (
                <div role="status" className="flex flex-wrap items-center justify-between gap-3 border border-blue-300 bg-blue-50 p-3 text-sm text-blue-900 rounded-lg">
                  <p className="flex-1 min-w-[16rem]">
                    <span className="font-bold">¿Es la ficha de autorizaciones firmada en papel por el apoderado?</span>{' '}
                    Regístrela como firma manual para que la matrícula quede Firmada.
                  </p>
                  <button type="button" onClick={onFirmaManual}
                    className="bg-[#006BB9] hover:bg-[#25306B] text-white text-sm font-bold px-4 py-2 rounded-lg">Registrar firma manual</button>
                </div>
              )}
              {extraerPendientes(observaciones).map((p, i) => (
                <div key={i} role="status" className="flex items-start gap-2 border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
                  <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
                  <p><span className="font-bold">Documento pendiente: {p.tipo}.</span> {p.motivo && `Motivo: ${p.motivo}`} Adjúntelo aquí cuando el apoderado lo entregue.</p>
                </div>
              ))}
              {docs.length === 0 ? <p className="text-sm text-gray-500 italic">Sin documentos adjuntos.</p> : (
                <ul className="divide-y border rounded-lg">
                  {docs.map(d => (
                    <li key={d.id_documento} className="flex items-center gap-3 p-3 text-sm">
                      <FileText size={18} className="text-gray-400 shrink-0" />
                      <div className="flex-1 min-w-0">
                        <p className="font-semibold text-gray-800">{d.tipo_texto}</p>
                        <p className="text-xs text-gray-500 truncate">{d.nombre_archivo} · {new Date(d.fecha_carga).toLocaleDateString('es-CL')} · {d.subido_por}{d.observacion ? ` · ${d.observacion}` : ''}</p>
                      </div>
                      <button onClick={() => verDoc(d.id_documento)} className="text-blue-600 font-semibold">Ver</button>
                      {puedeEditar && <button onClick={() => anularDoc(d.id_documento)} title="Anular" className="text-gray-400 hover:text-red-600"><Trash2 size={16} /></button>}
                    </li>
                  ))}
                </ul>
              )}
              {puedeEditar && (
                <div className="border rounded-lg p-4 space-y-3 bg-gray-50">
                  <p className="text-sm font-bold text-gray-700">Adjuntar documento (PDF, JPG o PNG, máx. 5 MB)</p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <select className={inp} value={nuevoDoc.tipo} onChange={e => setNuevoDoc({ ...nuevoDoc, tipo: e.target.value })}>
                      {Object.entries(tipos).filter(([k]) => k !== 'informe_ausencia').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      {firmaPendiente && onFirmaManual && <option value={TIPO_FIRMA_MANUAL}>Ficha de firma manual (papel)</option>}
                    </select>
                    {nuevoDoc.tipo === TIPO_FIRMA_MANUAL ? (
                      <div className="sm:col-span-2 border border-blue-300 bg-blue-50 rounded-lg p-3 text-sm text-blue-900 space-y-2">
                        <p>La ficha firmada en papel no se sube como respaldo: se registra como firma manual, transcribiendo las 4 respuestas del papel junto con el escaneo, para que la matrícula quede Firmada.</p>
                        <button type="button" onClick={onFirmaManual}
                          className="bg-[#006BB9] hover:bg-[#25306B] text-white text-sm font-bold px-4 py-2 rounded-lg">Ir a registrar firma manual</button>
                      </div>
                    ) : (<>
                    <input type="date" className={inp} value={nuevoDoc.fecha} onChange={e => setNuevoDoc({ ...nuevoDoc, fecha: e.target.value })} title="Fecha del documento" />
                    <input className={`${inp} sm:col-span-2`} placeholder="Observación (opcional)" value={nuevoDoc.obs} onChange={e => setNuevoDoc({ ...nuevoDoc, obs: e.target.value })} />
                    <SubirArchivo
                      className="sm:col-span-2" etiqueta="Archivo del documento" accept={TIPOS_ARCHIVO} maxBytes={MAX_BYTES} disabled={enviando}
                      ayuda="PDF, JPG o PNG. Máximo 5 MB."
                      archivos={nuevoDoc.archivo ? [{ archivo: nuevoDoc.archivo, estado: subidaDoc?.estado, progreso: subidaDoc?.progreso }] : []}
                      onAgregar={(a) => { setSubidaDoc(null); setNuevoDoc({ ...nuevoDoc, archivo: a[0] }); }}
                      onQuitar={() => { setSubidaDoc(null); setNuevoDoc({ ...nuevoDoc, archivo: null }); }}
                      onReintentar={subirDoc} />
                    </>)}
                  </div>
                  {nuevoDoc.tipo !== TIPO_FIRMA_MANUAL && (
                  <button disabled={!nuevoDoc.archivo || enviando || subidaDoc?.estado === 'completado'} onClick={subirDoc}
                    className="flex items-center gap-2 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 text-white text-sm font-bold px-4 py-2 rounded-lg">
                    {enviando ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />} Adjuntar
                  </button>
                  )}
                </div>
              )}
            </>
          ) : (
            <>
              <p className="text-xs text-gray-500">Procedimiento de la Res. Ex. N° 0432/2023: baja excepcional de un estudiante con 40 o más días hábiles de ausencia continua cuyos tutores no pueden ser ubicados. No es una medida disciplinaria. Use los datos de contacto del Registro de Matrícula.</p>
              {!seg || !abierto ? (
                <>
                  {seg && <p className="text-sm text-gray-600">Último seguimiento: cerrado ({seg.resultado}).</p>}
                  {puedeEditar && (
                    <div className="border rounded-lg p-4 bg-gray-50 space-y-3">
                      <p className="text-sm font-bold text-gray-700">Iniciar seguimiento</p>
                      <label className="block text-xs font-bold text-gray-600">Primer día de ausencia injustificada continua</label>
                      <input type="date" className={inp} value={inicio} onChange={e => setInicio(e.target.value)} />
                      <button disabled={!inicio || enviando} onClick={abrirSeg} className="bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 text-white text-sm font-bold px-4 py-2 rounded-lg">Iniciar</button>
                    </div>
                  )}
                </>
              ) : (
                <>
                  <div className={`border rounded-lg p-4 ${COLOR[ev?.nivel as keyof typeof COLOR] || COLOR.info}`}>
                    <div className="flex items-center gap-2 font-bold mb-1"><AlertTriangle size={16} /> {ev?.dias_habiles} días hábiles de ausencia (desde {new Date(seg.fecha_inicio_ausencia + 'T12:00').toLocaleDateString('es-CL')})</div>
                    <p className="text-sm">{ev?.alerta}</p>
                  </div>
                  <ol className="space-y-2">
                    {seg.gestiones.map((g: any) => {
                      const I = TIPOS_GESTION[g.tipo]?.icono || CheckCircle2;
                      return (
                        <li key={g.id_gestion} className="flex gap-3 text-sm border rounded-lg p-3">
                          <I size={16} className="text-gray-500 mt-0.5" />
                          <div className="flex-1">
                            <p className="font-semibold">{TIPOS_GESTION[g.tipo]?.texto} — {new Date(g.fecha_hora).toLocaleString('es-CL')}</p>
                            <p className="text-xs text-gray-600">{[g.medio, g.detalle].filter(Boolean).join(' · ')}</p>
                            <p className={`text-xs font-semibold ${g.contacto_logrado ? 'text-red-700' : 'text-gray-500'}`}>{g.contacto_logrado ? 'Se logró contacto' : 'Sin contacto'}{g.nombre_archivo ? ` · adjunto: ${g.nombre_archivo}` : ''}</p>
                          </div>
                        </li>
                      );
                    })}
                  </ol>
                  {puedeEditar && (
                    <div className="border rounded-lg p-4 bg-gray-50 space-y-3">
                      <p className="text-sm font-bold text-gray-700">Registrar gestión</p>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <select className={inp} value={gestion.tipo} onChange={e => setGestion({ ...gestion, tipo: e.target.value })}>
                          {Object.entries(TIPOS_GESTION).map(([k, v]) => <option key={k} value={k}>{v.texto}</option>)}
                        </select>
                        <input type="datetime-local" className={inp} value={gestion.fecha_hora} onChange={e => setGestion({ ...gestion, fecha_hora: e.target.value })} />
                        <input className={inp} placeholder="Medio usado (ej. teléfono 9…, correo…, dirección)" value={gestion.medio} onChange={e => setGestion({ ...gestion, medio: e.target.value })} />
                        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={gestion.contacto} onChange={e => setGestion({ ...gestion, contacto: e.target.checked })} /> Se logró contacto con el apoderado</label>
                        <textarea className={`${inp} sm:col-span-2`} rows={2} placeholder="Detalle / resultado" value={gestion.detalle} onChange={e => setGestion({ ...gestion, detalle: e.target.value })} />
                        <div className="sm:col-span-2">
                          <label className="block text-xs font-bold text-gray-600 mb-1">{gestion.tipo === 'informe_direccion' ? 'Informe ratificado por la dirección (obligatorio)' : 'Medio de verificación (opcional)'}</label>
                          <SubirArchivo
                            etiqueta="Medio de verificación" accept={TIPOS_ARCHIVO} maxBytes={MAX_BYTES} disabled={enviando}
                            ayuda="PDF, JPG o PNG. Máximo 5 MB."
                            archivos={gestion.archivo ? [{ archivo: gestion.archivo, estado: subidaGestion?.estado, progreso: subidaGestion?.progreso }] : []}
                            onAgregar={(a) => { setSubidaGestion(null); setGestion({ ...gestion, archivo: a[0] }); }}
                            onQuitar={() => { setSubidaGestion(null); setGestion({ ...gestion, archivo: null }); }}
                            onReintentar={registrarGestion} />
                        </div>
                      </div>
                      <button disabled={!gestion.fecha_hora || enviando || (gestion.tipo === 'informe_direccion' && !gestion.archivo)} onClick={registrarGestion}
                        className="bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 text-white text-sm font-bold px-4 py-2 rounded-lg">Registrar</button>
                    </div>
                  )}
                  {puedeEditar && (
                    <div className="flex flex-wrap gap-2 justify-end">
                      <button onClick={() => cerrarSeg('reintegrado')} className="text-sm border border-gray-300 rounded-lg px-3 py-2">Se reintegró</button>
                      <button onClick={() => cerrarSeg('justificado')} className="text-sm border border-gray-300 rounded-lg px-3 py-2">Ausencia justificada</button>
                      <button onClick={() => cerrarSeg('derivado_tribunal')} className="text-sm border border-gray-300 rounded-lg px-3 py-2">Derivado a Tribunal de Familia</button>
                      <button disabled={!ev?.puede_dar_baja || enviando} onClick={darBaja}
                        className="text-sm font-bold bg-red-600 hover:bg-red-700 disabled:bg-gray-300 text-white rounded-lg px-4 py-2"
                        title={ev?.puede_dar_baja ? '' : 'Se habilita al cumplir el procedimiento completo y 40 días hábiles'}>Dar de baja</button>
                    </div>
                  )}
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
