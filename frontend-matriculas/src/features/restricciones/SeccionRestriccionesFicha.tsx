import { useState } from 'react';
import { ShieldAlert } from 'lucide-react';
import { useToast } from '../../components/Toast';
import BannerRestricciones, { textoVigencia } from './BannerRestricciones';
import { adjuntarDocumento, crearRestriccion, editarVigencia, revocarRestriccion, TIPOS_RESTRICCION } from './api';
import type { Restriccion, TipoRestriccion } from './api';
import { useRestriccionesEstudiante } from './hooks/useRestricciones';

const MIN = 10;
const MAX = 500;
const CAMPO = 'w-full rounded-md border border-gray-300 p-2 text-sm';
const MAX_BYTES = 5 * 1024 * 1024;

const formVacio = { run_persona: '', nombre_persona: '', tipo: 'no_retirar' as TipoRestriccion, descripcion: '', vigente_desde: '', vigente_hasta: '' };

/** Ficha del estudiante: banner rojo con las restricciones vigentes y, para quien puede gestionarlas, registrar, ajustar la vigencia y revocar. */
export default function SeccionRestriccionesFicha({ rut }: { rut: string }) {
  const { restricciones, puedeGestionar, recargar } = useRestriccionesEstudiante(rut);
  const { toast } = useToast();
  const [registrando, setRegistrando] = useState(false);
  const [form, setForm] = useState(formVacio);
  const [archivo, setArchivo] = useState<File | null>(null);
  const [error, setError] = useState('');
  const [guardando, setGuardando] = useState(false);
  const [accion, setAccion] = useState<{ id: number; tipo: 'vigencia' | 'revocar' } | null>(null);
  const [hasta, setHasta] = useState('');
  const [motivo, setMotivo] = useState('');

  if (restricciones.length === 0 && !puedeGestionar) return null;

  const cambiar = (campo: keyof typeof formVacio, valor: string) => setForm((f) => ({ ...f, [campo]: valor }));

  const elegirArchivo = (f: File | null) => {
    if (f && f.size > MAX_BYTES) { setError('El documento supera el máximo de 5 MB.'); return; }
    setError('');
    setArchivo(f);
  };

  const registrar = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    const d = form.descripcion.trim();
    if (!form.run_persona.trim() || form.nombre_persona.trim().length < 3) { setError('Indique el RUN y el nombre de la persona.'); return; }
    if (d.length < MIN || d.length > MAX) { setError(`La descripción debe tener entre ${MIN} y ${MAX} caracteres.`); return; }
    setGuardando(true);
    try {
      await crearRestriccion({ rut_estudiante: rut, ...form, descripcion: d, archivo });
      toast.success('Restricción registrada.');
      setForm(formVacio); setArchivo(null); setRegistrando(false);
      recargar();
    } catch (err: any) {
      setError(err?.message ?? 'No se pudo registrar la restricción.');
    } finally { setGuardando(false); }
  };

  const abrirAccion = (r: Restriccion, tipo: 'vigencia' | 'revocar') => {
    setAccion({ id: r.id, tipo }); setHasta(r.vigente_hasta ?? ''); setMotivo(''); setError('');
  };

  const confirmarAccion = async (r: Restriccion) => {
    setError('');
    setGuardando(true);
    try {
      if (accion?.tipo === 'revocar') {
        if (motivo.trim().length < MIN) { setError(`El motivo debe tener al menos ${MIN} caracteres.`); setGuardando(false); return; }
        await revocarRestriccion(r.id, motivo.trim());
        toast.success('Restricción revocada.');
      } else {
        await editarVigencia(r.id, r.vigente_desde, hasta || null);
        toast.success('Vigencia actualizada.');
      }
      setAccion(null);
      recargar();
    } catch (err: any) {
      setError(err?.message ?? 'No se pudo completar la operación.');
    } finally { setGuardando(false); }
  };

  const subirRespaldo = async (r: Restriccion, f: File | null) => {
    if (!f) return;
    if (f.size > MAX_BYTES) { setError('El documento supera el máximo de 5 MB.'); return; }
    try { await adjuntarDocumento(r.id, f); toast.success('Documento adjuntado.'); recargar(); }
    catch (err: any) { setError(err?.message ?? 'No se pudo adjuntar el documento.'); }
  };

  return (
    <div className="space-y-3 lg:col-span-3" data-testid="seccion-restricciones">
      <BannerRestricciones restricciones={restricciones} onError={(m) => toast.error(m)} />
      {puedeGestionar && (
        <div className="rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-bold text-gray-800"><ShieldAlert size={18} className="text-red-600" aria-hidden="true" /> Restricciones de personas (orden judicial o medida de protección)</h2>
            {!registrando && (
              <button type="button" onClick={() => { setRegistrando(true); setError(''); }}
                className="h-9 rounded-md bg-red-600 px-3 text-sm font-semibold text-white hover:bg-red-700">Registrar restricción</button>
            )}
          </div>
          {restricciones.length === 0 && !registrando && <p className="mt-2 text-sm text-gray-500">No hay restricciones vigentes. Registre una si existe una orden judicial o medida de protección que involucre a una persona.</p>}
          {restricciones.length > 0 && (
            <ul className="mt-3 divide-y divide-gray-100">
              {restricciones.map((r) => (
                <li key={r.id} className="py-2 text-sm">
                  <p className="font-semibold text-gray-800">{r.nombre_persona} · {r.tipo_etiqueta}</p>
                  <p className="text-xs text-gray-500">{textoVigencia(r)}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-3 text-xs font-bold">
                    <button type="button" onClick={() => abrirAccion(r, 'vigencia')} className="text-[#006BB9] underline">Editar vigencia</button>
                    <button type="button" onClick={() => abrirAccion(r, 'revocar')} className="text-red-700 underline">Revocar</button>
                    <label className="cursor-pointer text-[#006BB9] underline">
                      {r.tiene_documento ? 'Reemplazar documento' : 'Adjuntar documento'}
                      <input type="file" accept=".pdf,.jpg,.jpeg,.png" className="sr-only" onChange={(e) => { subirRespaldo(r, e.target.files?.[0] ?? null); e.target.value = ''; }} />
                    </label>
                  </div>
                  {accion?.id === r.id && (
                    <div className="mt-2 space-y-2 rounded-md bg-gray-50 p-3">
                      {accion.tipo === 'vigencia' ? (
                        <label className="block text-xs font-bold text-gray-700">Vigente hasta (vacío = indefinida)
                          <input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} className={`${CAMPO} mt-1 max-w-[220px]`} />
                        </label>
                      ) : (
                        <label className="block text-xs font-bold text-gray-700">Motivo de la revocación ({MIN} a {MAX} caracteres)
                          <textarea value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={MAX} rows={2} className={`${CAMPO} mt-1`} />
                        </label>
                      )}
                      <div className="flex gap-2">
                        <button type="button" disabled={guardando} onClick={() => confirmarAccion(r)} className="h-8 rounded-md bg-[#006BB9] px-3 text-xs font-semibold text-white disabled:opacity-50">
                          {accion.tipo === 'revocar' ? 'Confirmar revocación' : 'Guardar vigencia'}
                        </button>
                        <button type="button" onClick={() => setAccion(null)} className="h-8 rounded-md border border-gray-300 px-3 text-xs font-semibold text-gray-700">Cancelar</button>
                      </div>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
          {registrando && (
            <form onSubmit={registrar} className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2" aria-label="Registrar restricción">
              <label className="text-xs font-bold text-gray-700">RUN o documento de la persona
                <input value={form.run_persona} onChange={(e) => cambiar('run_persona', e.target.value)} className={`${CAMPO} mt-1`} required />
              </label>
              <label className="text-xs font-bold text-gray-700">Nombre de la persona
                <input value={form.nombre_persona} onChange={(e) => cambiar('nombre_persona', e.target.value)} className={`${CAMPO} mt-1`} required maxLength={200} />
              </label>
              <label className="text-xs font-bold text-gray-700">Tipo de restricción
                <select value={form.tipo} onChange={(e) => cambiar('tipo', e.target.value)} className={`${CAMPO} mt-1`}>
                  {TIPOS_RESTRICCION.map((t) => <option key={t.valor} value={t.valor}>{t.etiqueta}</option>)}
                </select>
              </label>
              <div className="grid grid-cols-2 gap-2">
                <label className="text-xs font-bold text-gray-700">Vigente desde
                  <input type="date" value={form.vigente_desde} onChange={(e) => cambiar('vigente_desde', e.target.value)} className={`${CAMPO} mt-1`} />
                </label>
                <label className="text-xs font-bold text-gray-700">Hasta (vacío = indefinida)
                  <input type="date" value={form.vigente_hasta} onChange={(e) => cambiar('vigente_hasta', e.target.value)} className={`${CAMPO} mt-1`} />
                </label>
              </div>
              <label className="text-xs font-bold text-gray-700 sm:col-span-2">Descripción ({MIN} a {MAX} caracteres)
                <textarea value={form.descripcion} onChange={(e) => cambiar('descripcion', e.target.value)} maxLength={MAX} rows={3} className={`${CAMPO} mt-1`} required />
              </label>
              <label className="text-xs font-bold text-gray-700 sm:col-span-2">Documento de respaldo (PDF, JPG o PNG; recomendado)
                <input type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={(e) => elegirArchivo(e.target.files?.[0] ?? null)} className="mt-1 block text-sm" />
              </label>
              <div className="flex gap-2 sm:col-span-2">
                <button type="submit" disabled={guardando} className="h-9 rounded-md bg-red-600 px-4 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50">{guardando ? 'Guardando...' : 'Guardar restricción'}</button>
                <button type="button" onClick={() => { setRegistrando(false); setError(''); }} className="h-9 rounded-md border border-gray-300 px-4 text-sm font-semibold text-gray-700">Cancelar</button>
              </div>
            </form>
          )}
          {error && <p role="alert" className="mt-2 text-sm font-medium text-red-700">{error}</p>}
        </div>
      )}
    </div>
  );
}
