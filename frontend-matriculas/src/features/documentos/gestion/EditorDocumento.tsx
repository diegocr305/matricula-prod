import AyudaTermino from '../../../components/AyudaTermino';
import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { FilePlus2, Lock, Plus, Trash2 } from 'lucide-react';
import { BASE, llamarApi, mensajeError, type DetalleDocumento, type Destinatario, type TipoDocumento } from './api';
import { usePersonasColegio } from './hooks/useGestionDocumental';
import EditorTexto from './components/EditorTexto';
import { htmlParaGuardar, planoAHtml } from './textoRico';
import { PLANTILLA_MEMORANDUM, plantillaDe } from './plantillasActa';

const entrada = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white w-full';
const etiqueta = 'text-sm text-gray-600 flex flex-col gap-1';
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

interface Asistente { nombre: string; cargo: string; rut: string }
interface Tema { uid: number; titulo: string; desarrollo: string; ayuda?: string }
let contadorTema = 0;
const nuevoTema = (t: { titulo: string; desarrollo: string; ayuda?: string } = { titulo: '', desarrollo: '' }): Tema => ({ uid: ++contadorTema, ...t });
const aHtml = (valor: unknown, esHtml: boolean): string => (esHtml ? String(valor ?? '') : planoAHtml(typeof valor === 'string' ? valor : ''));
interface AcuerdoEd { descripcion: string; responsable: string; plazo: string; id_usuario_responsable: number | null }

const hoy = () => new Date().toISOString().slice(0, 10);
const nombreSesion = (): string => {
  try { return JSON.parse(localStorage.getItem('usuario') ?? '{}')?.nombre ?? ''; } catch { return ''; }
};
const nombreTexto = (x: unknown): string => (typeof x === 'string' ? x : (x as any)?.nombre ?? '');

/** Editor de acta (segun tipo) o memorandum. Con :id edita un borrador existente. */
export default function EditorDocumento({ familia }: { familia: 'acta' | 'memorandum' }) {
  const { id } = useParams();
  const idDoc = id ? Number(id) : null;
  const navegar = useNavigate();
  const { internos } = usePersonasColegio();
  const [tipos, setTipos] = useState<TipoDocumento[]>([]);
  const [tipo, setTipo] = useState(familia === 'memorandum' ? 'memorandum' : '');
  const [sensible, setSensible] = useState(false);
  const [error, setError] = useState('');
  const [guardando, setGuardando] = useState(false);
  const [cargando, setCargando] = useState(!!idDoc);

  // Acta
  const [fecha, setFecha] = useState(hoy());
  const [horaInicio, setHoraInicio] = useState('');
  const [horaTermino, setHoraTermino] = useState('');
  const [lugar, setLugar] = useState('');
  const [asistentes, setAsistentes] = useState<Asistente[]>([{ nombre: '', cargo: '', rut: '' }]);
  const [temas, setTemas] = useState<Tema[]>([nuevoTema()]);
  const [acuerdos, setAcuerdos] = useState<AcuerdoEd[]>([]);
  const [observaciones, setObservaciones] = useState('');
  const [adendaMotivo, setAdendaMotivo] = useState('');
  // Memorandum
  const [remitente, setRemitente] = useState(nombreSesion());
  const [materia, setMateria] = useState('');
  const [cuerpo, setCuerpo] = useState(idDoc ? '' : PLANTILLA_MEMORANDUM);
  const [destinatarios, setDestinatarios] = useState<Destinatario[]>([]);
  const [internoSel, setInternoSel] = useState('');
  const [correoExt, setCorreoExt] = useState('');
  const [tipoDest, setTipoDest] = useState<'para' | 'copia'>('para');

  useEffect(() => {
    if (familia !== 'acta') return;
    llamarApi<TipoDocumento[]>(`${BASE}/tipos`).then((t) => {
      const actas = t.filter((x) => x.tipo.startsWith('acta'));
      setTipos(actas);
      setTipo((prev) => prev || actas[0]?.tipo || '');
    }).catch(() => setTipos([]));
  }, [familia]);

  // Plantilla inicial por tipo de acta (solo documento nuevo y mientras los temas no se hayan tocado).
  useEffect(() => {
    if (idDoc || familia !== 'acta' || !tipo) return;
    setTemas((prev) => {
      const intactos = prev.every((x) => !x.desarrollo.trim() && (!x.titulo.trim() || x.ayuda !== undefined));
      return intactos ? plantillaDe(tipo).map((x) => nuevoTema(x)) : prev;
    });
  }, [tipo, idDoc, familia]);
  useEffect(() => {
    if (!idDoc) return;
    llamarApi<DetalleDocumento>(`${BASE}/${idDoc}`).then((d) => {
      if (!d.permisos.editar) { setError('Este documento ya no se puede editar.'); return; }
      const c = d.contenido ?? {};
      setAdendaMotivo(c.adenda_motivo ?? '');
      setTipo(d.tipo);
      setSensible(d.sensible);
      setDestinatarios(d.destinatarios ?? []);
      if (familia === 'memorandum') {
        setRemitente(c.remitente ?? ''); setMateria(c.materia ?? ''); setCuerpo(aHtml(c.cuerpo, c.formato_texto === 'html'));
      } else {
        setFecha(c.fecha ?? hoy()); setHoraInicio(c.hora_inicio ?? ''); setHoraTermino(c.hora_termino ?? '');
        setLugar(c.lugar ?? ''); setObservaciones(aHtml(c.observaciones, c.formato_texto === 'html'));
        const a = (c.asistentes ?? []).map((x: any) => ({ nombre: nombreTexto(x), cargo: x?.cargo ?? '', rut: x?.rut ?? '' }));
        setAsistentes(a.length ? a : [{ nombre: '', cargo: '', rut: '' }]);
        const esHtml = c.formato_texto === 'html';
        const t = (c.temas ?? []).map((x: any) => nuevoTema(typeof x === 'string' ? { titulo: x, desarrollo: '' } : { titulo: x?.titulo ?? '', desarrollo: aHtml(x?.desarrollo, esHtml) }));
        setTemas(t.length ? t : [nuevoTema()]);
        setAcuerdos((c.acuerdos ?? []).map((x: any) => ({
          descripcion: x?.descripcion ?? '', responsable: x?.responsable ?? '', plazo: x?.plazo ?? '', id_usuario_responsable: x?.id_usuario_responsable ?? null,
        })));
      }
    }).catch((e) => setError(mensajeError(e))).finally(() => setCargando(false));
  }, [idDoc, familia]);

  const agregarInterno = () => {
    const u = internos.find((p) => String(p.id_usuario) === internoSel);
    if (!u || destinatarios.some((d) => d.id_usuario === u.id_usuario)) return;
    setDestinatarios([...destinatarios, { id_usuario: u.id_usuario, nombre: u.nombre, correo: u.correo, tipo: tipoDest }]);
    setInternoSel('');
  };
  const agregarExterno = () => {
    const c = correoExt.trim().toLowerCase();
    if (!EMAIL.test(c)) { setError('El correo externo no tiene un formato válido.'); return; }
    if (destinatarios.some((d) => d.correo?.toLowerCase() === c)) return;
    setError('');
    setDestinatarios([...destinatarios, { correo: c, nombre: c, tipo: tipoDest }]);
    setCorreoExt('');
  };

  const armarContenido = () => {
    if (familia === 'memorandum') return { remitente: remitente.trim(), materia: materia.trim(), cuerpo: htmlParaGuardar(cuerpo), formato_texto: 'html', fecha: hoy(), adenda_motivo: adendaMotivo || undefined };
    const limpio = <T extends Record<string, any>>(arr: T[], clave: keyof T) => arr.filter((x) => String(x[clave]).trim());
    return {
      fecha, hora_inicio: horaInicio || undefined, hora_termino: horaTermino || undefined, lugar: lugar.trim(),
      asistentes: limpio(asistentes, 'nombre').map((a) => ({ nombre: a.nombre.trim(), cargo: a.cargo.trim() || undefined, rut: a.rut.trim() || undefined })),
      temas: limpio(temas, 'titulo').map((t) => ({ titulo: t.titulo.trim(), desarrollo: htmlParaGuardar(t.desarrollo) })),
      acuerdos: limpio(acuerdos, 'descripcion').map((a) => ({
        descripcion: a.descripcion.trim(), responsable: a.responsable.trim() || undefined, plazo: a.plazo || undefined,
        id_usuario_responsable: a.id_usuario_responsable ?? undefined,
      })),
      observaciones: htmlParaGuardar(observaciones) || undefined,
      formato_texto: 'html',
      adenda_motivo: adendaMotivo || undefined,
    };
  };

  const guardar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (guardando) return;
    if (!tipo) { setError('Elija el tipo de documento.'); return; }
    if (familia === 'memorandum' && destinatarios.length === 0) { setError('Agregue al menos un destinatario.'); return; }
    if (familia === 'memorandum' && sensible && destinatarios.some((d) => !d.id_usuario)) {
      setError('Un memorándum sensible solo puede dirigirse a funcionarios internos. Quite los correos externos.');
      return;
    }
    setGuardando(true);
    setError('');
    try {
      const cuerpoApi = {
        contenido: armarContenido(),
        sensible,
        destinatarios: familia === 'memorandum'
          ? destinatarios.map((d) => (d.id_usuario ? { id_usuario: d.id_usuario, tipo: d.tipo } : { correo: d.correo, nombre: d.nombre, tipo: d.tipo }))
          : [],
      };
      const r = idDoc
        ? await llamarApi<DetalleDocumento>(`${BASE}/${idDoc}`, { metodo: 'PUT', cuerpo: cuerpoApi })
        : await llamarApi<DetalleDocumento>(BASE, { metodo: 'POST', cuerpo: { tipo, ...cuerpoApi } });
      navegar(`/documentos/${r.id}`);
    } catch (err) {
      setError(mensajeError(err));
    } finally {
      setGuardando(false);
    }
  };

  const actualizar = <T,>(lista: T[], set: (v: T[]) => void, i: number, parche: Partial<T>) =>
    set(lista.map((x, k) => (k === i ? { ...x, ...parche } : x)));

  if (cargando) return <p className="text-sm text-gray-400">Cargando…</p>;

  return (
    <form onSubmit={guardar} className="space-y-5 max-w-4xl">
      <div className="flex items-center gap-3">
        <FilePlus2 className="w-7 h-7 text-blue-900" />
        <div>
          <h1 className="text-2xl font-bold text-blue-900">
            {idDoc ? 'Editar borrador' : familia === 'memorandum' ? 'Nuevo memorándum' : 'Nueva acta'}
          </h1>
          <p className="text-sm text-gray-500">Se guarda como borrador. Después lo envía a firma desde el detalle.</p>
        </div>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-3 py-2">{error}</div>}

      <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-4">
        {familia === 'acta' && (
          <label className={etiqueta}>
            Tipo de acta
            <select value={tipo} onChange={(e) => setTipo(e.target.value)} disabled={!!idDoc} className={entrada}>
              {tipos.map((t) => <option key={t.tipo} value={t.tipo}>{t.etiqueta}</option>)}
            </select>
          </label>
        )}

        {familia === 'acta' ? (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <label className={etiqueta}>Fecha<input type="date" value={fecha} onChange={(e) => setFecha(e.target.value)} className={entrada} required /></label>
              <label className={etiqueta}>Hora de inicio<input type="time" value={horaInicio} onChange={(e) => setHoraInicio(e.target.value)} className={entrada} /></label>
              <label className={etiqueta}>Hora de término<input type="time" value={horaTermino} onChange={(e) => setHoraTermino(e.target.value)} className={entrada} /></label>
              <label className={etiqueta}>Lugar<input value={lugar} onChange={(e) => setLugar(e.target.value)} maxLength={200} className={entrada} required /></label>
            </div>

            <fieldset className="space-y-2">
              <legend className="text-sm font-semibold text-gray-700">Asistentes</legend>
              <p className="text-xs text-gray-500">Los asistentes externos (apoderados, etc.) constan como lista; no firman en el sistema.</p>
              {asistentes.map((a, i) => (
                <div key={i} className="grid grid-cols-1 sm:grid-cols-[2fr_1.5fr_1fr_auto] gap-2">
                  <input aria-label="Nombre del asistente" placeholder="Nombre" value={a.nombre} onChange={(e) => actualizar(asistentes, setAsistentes, i, { nombre: e.target.value })} className={entrada} />
                  <input aria-label="Cargo del asistente" placeholder="Cargo o calidad" value={a.cargo} onChange={(e) => actualizar(asistentes, setAsistentes, i, { cargo: e.target.value })} className={entrada} />
                  <input aria-label="RUN del asistente" placeholder="RUN (opcional)" value={a.rut} onChange={(e) => actualizar(asistentes, setAsistentes, i, { rut: e.target.value })} className={entrada} />
                  <button type="button" aria-label="Quitar asistente" onClick={() => setAsistentes(asistentes.filter((_, k) => k !== i))} className="text-gray-400 hover:text-red-600"><Trash2 className="w-4 h-4" /></button>
                </div>
              ))}
              <button type="button" onClick={() => setAsistentes([...asistentes, { nombre: '', cargo: '', rut: '' }])} className="text-sm text-blue-900 flex items-center gap-1"><Plus className="w-4 h-4" /> Agregar asistente</button>
            </fieldset>

            <fieldset className="space-y-2">
              <legend className="text-sm font-semibold text-gray-700">Temas tratados</legend>
              {temas.map((t, i) => (
                <div key={t.uid} className="space-y-1 border border-gray-100 rounded-lg p-2">
                  <div className="flex gap-2">
                    <input aria-label="Título del tema" placeholder="Tema" value={t.titulo} onChange={(e) => actualizar(temas, setTemas, i, { titulo: e.target.value })} className={entrada} />
                    <button type="button" aria-label="Quitar tema" onClick={() => setTemas(temas.filter((_, k) => k !== i))} className="text-gray-400 hover:text-red-600"><Trash2 className="w-4 h-4" /></button>
                  </div>
                  <EditorTexto etiqueta="Desarrollo del tema" placeholder={t.ayuda ?? 'Desarrollo'} valor={t.desarrollo} onChange={(h) => actualizar(temas, setTemas, i, { desarrollo: h })} minAlto="6rem" />
                </div>
              ))}
              <button type="button" onClick={() => setTemas([...temas, nuevoTema()])} className="text-sm text-blue-900 flex items-center gap-1"><Plus className="w-4 h-4" /> Agregar tema</button>
            </fieldset>

            <fieldset className="space-y-2">
              <legend className="text-sm font-semibold text-gray-700">Acuerdos</legend>
              <p className="text-xs text-gray-500">Al firmarse el acta, cada acuerdo queda en «Acuerdos pendientes» de su responsable.</p>
              {acuerdos.map((a, i) => (
                <div key={i} className="grid grid-cols-1 sm:grid-cols-[2fr_1.5fr_1fr_auto] gap-2">
                  <input aria-label="Acuerdo" placeholder="Acuerdo" value={a.descripcion} onChange={(e) => actualizar(acuerdos, setAcuerdos, i, { descripcion: e.target.value })} className={entrada} />
                  <select aria-label="Responsable" value={a.id_usuario_responsable ?? ''} className={entrada}
                    onChange={(e) => {
                      const u = internos.find((p) => String(p.id_usuario) === e.target.value);
                      actualizar(acuerdos, setAcuerdos, i, { id_usuario_responsable: u ? u.id_usuario : null, responsable: u ? u.nombre : a.responsable });
                    }}>
                    <option value="">Responsable (texto libre abajo)</option>
                    {internos.map((p) => <option key={p.id_usuario} value={p.id_usuario}>{p.nombre}</option>)}
                  </select>
                  <input aria-label="Plazo" type="date" value={a.plazo} onChange={(e) => actualizar(acuerdos, setAcuerdos, i, { plazo: e.target.value })} className={entrada} />
                  <button type="button" aria-label="Quitar acuerdo" onClick={() => setAcuerdos(acuerdos.filter((_, k) => k !== i))} className="text-gray-400 hover:text-red-600"><Trash2 className="w-4 h-4" /></button>
                  {!a.id_usuario_responsable && (
                    <input aria-label="Responsable en texto" placeholder="Responsable (nombre o cargo)" value={a.responsable} onChange={(e) => actualizar(acuerdos, setAcuerdos, i, { responsable: e.target.value })} className={`${entrada} sm:col-span-4`} />
                  )}
                </div>
              ))}
              <button type="button" onClick={() => setAcuerdos([...acuerdos, { descripcion: '', responsable: '', plazo: '', id_usuario_responsable: null }])} className="text-sm text-blue-900 flex items-center gap-1"><Plus className="w-4 h-4" /> Agregar acuerdo</button>
            </fieldset>

            <div className={etiqueta}>Observaciones (opcional)
              <EditorTexto etiqueta="Observaciones" valor={observaciones} onChange={setObservaciones} minAlto="5rem" />
            </div>
          </>
        ) : (
          <>
            <label className={etiqueta}>Remitente<input value={remitente} onChange={(e) => setRemitente(e.target.value)} maxLength={200} className={entrada} required /></label>

            <fieldset className="space-y-2">
              <legend className="text-sm font-semibold text-gray-700">Destinatarios</legend>
              <div className="flex flex-wrap items-end gap-2">
                <label className={etiqueta}>Como
                  <select value={tipoDest} onChange={(e) => setTipoDest(e.target.value as 'para' | 'copia')} className={entrada}>
                    <option value="para">Para</option>
                    <option value="copia">Con copia</option>
                  </select>
                </label>
                <label className={`${etiqueta} flex-1 min-w-[12rem]`}>Funcionario del colegio
                  <select value={internoSel} onChange={(e) => setInternoSel(e.target.value)} className={entrada}>
                    <option value="">Elegir…</option>
                    {internos.map((p) => <option key={p.id_usuario} value={p.id_usuario}>{p.nombre} ({p.correo})</option>)}
                  </select>
                </label>
                <button type="button" onClick={agregarInterno} disabled={!internoSel} className="px-3 py-2 text-sm rounded-lg border border-blue-900 text-blue-900 disabled:opacity-50">Agregar</button>
              </div>
              <div className="flex flex-wrap items-end gap-2">
                <label className={`${etiqueta} flex-1 min-w-[12rem]`}>Correo externo
                  <input type="email" value={correoExt} onChange={(e) => setCorreoExt(e.target.value)} placeholder="nombre@dominio.cl" className={entrada} />
                </label>
                <button type="button" onClick={agregarExterno} disabled={!correoExt.trim()} className="px-3 py-2 text-sm rounded-lg border border-blue-900 text-blue-900 disabled:opacity-50">Agregar</button>
              </div>
              {destinatarios.length > 0 && (
                <ul className="divide-y divide-gray-100 border border-gray-100 rounded-lg">
                  {destinatarios.map((d, i) => (
                    <li key={i} className="flex items-center justify-between px-3 py-1.5 text-sm">
                      <span><span className="text-xs text-gray-500 mr-2">{d.tipo === 'copia' ? 'Cc' : 'Para'}</span>{d.nombre || d.correo}
                        {!d.id_usuario && <span className="ml-2 text-xs text-amber-700">externo</span>}</span>
                      <button type="button" aria-label="Quitar destinatario" onClick={() => setDestinatarios(destinatarios.filter((_, k) => k !== i))} className="text-gray-400 hover:text-red-600"><Trash2 className="w-4 h-4" /></button>
                    </li>
                  ))}
                </ul>
              )}
            </fieldset>

            <label className={etiqueta}>Materia<input value={materia} onChange={(e) => setMateria(e.target.value)} maxLength={300} className={entrada} required /></label>
            <div className={etiqueta}>Cuerpo
              <EditorTexto etiqueta="Cuerpo del memorándum" valor={cuerpo} onChange={setCuerpo} minAlto="14rem" />
            </div>
          </>
        )}

        <label className="flex items-start gap-2 text-sm rounded-lg border border-red-100 bg-red-50/50 p-3">
          <input type="checkbox" checked={sensible} onChange={(e) => setSensible(e.target.checked)} className="mt-1" />
          <span>
            <span className="font-medium flex items-center gap-1"><Lock className="w-4 h-4 text-red-700" /> Documento sensible <AyudaTermino termino="documento_sensible" /></span>
            <span className="text-gray-600">
              Solo lo ven quien lo redacta, quienes lo firman, los destinatarios internos, la Dirección del colegio y quienes usted autorice.
              {familia === 'memorandum' && ' Un memorándum sensible solo se envía a funcionarios internos y sin adjunto: el correo pide ingresar al sistema.'}
            </span>
          </span>
        </label>
      </div>

      <div className="flex justify-end gap-2">
        <button type="button" onClick={() => navegar(idDoc ? `/documentos/${idDoc}` : '/documentos')} className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50">Cancelar</button>
        <button type="submit" disabled={guardando} className="px-4 py-2 text-sm rounded-lg bg-blue-900 text-white hover:bg-blue-800 disabled:opacity-50">
          {guardando ? 'Guardando…' : 'Guardar borrador'}
        </button>
      </div>
    </form>
  );
}

/** Ruta /documentos/:id/editar: averigua el tipo del borrador y abre el editor que corresponde. */
export function EditarDocumento() {
  const { id } = useParams();
  const [familia, setFamilia] = useState<'acta' | 'memorandum' | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    llamarApi<DetalleDocumento>(`${BASE}/${id}`)
      .then((d) => setFamilia(d.tipo === 'memorandum' ? 'memorandum' : 'acta'))
      .catch((e) => setError(mensajeError(e)));
  }, [id]);
  if (error) return <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-3 py-2">{error}</div>;
  if (!familia) return <p className="text-sm text-gray-400">Cargando…</p>;
  return <EditorDocumento familia={familia} />;
}
