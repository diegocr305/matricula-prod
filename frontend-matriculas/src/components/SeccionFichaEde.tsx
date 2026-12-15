import { useEffect, useState } from 'react';
import { IdCard, Users, Search, Loader2, ChevronDown, ChevronUp, CheckCircle2 } from 'lucide-react';
import { API_BASE_URL } from '../config/api';
import {
  type FichaEde, IDENTIDADES_GENERO, NIVELES_EDUCACIONALES, PAISES, type PersonaFamiliar, PUEBLOS_ORIGINARIOS,
  REGIONES_CHILE, SIN_PUEBLO, VIVE_CON, sugerirVinculos, type ApoderadoRef, type VinculoFamiliar, vinculoActual,
  parentescoContradiceRol,
} from '../config/catalogosEde';

interface Props {
  valor: FichaEde;
  onChange: (f: FichaEde) => void;
  editable: boolean;
  titular?: ApoderadoRef | null;   // apoderado titular actual (para "es el mismo")
  suplente?: ApoderadoRef | null;
  /** Solo padre y madre (sin identidad, origen ni otros datos). Se usa al registrar un estudiante nuevo. */
  soloFamilia?: boolean;
}

const inp = 'w-full border border-gray-300 rounded-lg p-2 text-sm outline-none focus:ring-2 focus:ring-blue-500 bg-white';
const lbl = 'block text-xs font-bold text-gray-600 mb-1';

function Lista({ v, set, opciones, vacio = 'Seleccione…' }: { v?: string | null; set: (x: string) => void; opciones: string[]; vacio?: string }) {
  const todas = v && !opciones.includes(v) ? [v, ...opciones] : opciones;
  return (
    <select className={inp} value={v || ''} onChange={e => set(e.target.value)}>
      <option value="">{vacio}</option>
      {todas.map(o => <option key={o} value={o}>{o}</option>)}
    </select>
  );
}

function Dato({ etiqueta, valor }: { etiqueta: string; valor?: string | null }) {
  return (
    <div>
      <p className="text-[11px] font-bold text-gray-500 uppercase tracking-wide">{etiqueta}</p>
      <p className="text-sm text-gray-800 font-medium">{valor || <span className="text-gray-400 italic font-normal">Sin registrar</span>}</p>
    </div>
  );
}

// Antecedentes de la Circular 0030 / EDE. Padre y madre: en la mayoría de los casos son el mismo
// apoderado titular o suplente, así que se eligen con un clic; solo "Otra persona" abre el formulario
// (con búsqueda por RUT para reutilizar a alguien ya registrado).
export default function SeccionFichaEde({ valor, onChange, editable, titular, suplente, soloFamilia = false }: Props) {
  const [verMas, setVerMas] = useState(true);  // desplegado por defecto
  const set = (campo: keyof FichaEde, v: any) => onChange({ ...valor, [campo]: v });

  // Sugerencia automática: si el titular/suplente es "Madre"/"Padre", se propone el vínculo.
  useEffect(() => {
    if (!editable) return;
    const s = sugerirVinculos(valor, titular, suplente);
    if (s !== valor) onChange(s);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editable, titular?.relacion, suplente?.relacion]);

  return (
    <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-200 space-y-5">
      <div className="flex items-center gap-3 pb-3 border-b border-gray-100">
        <div className="p-2 bg-indigo-50 rounded-lg text-indigo-600"><IdCard size={24} /></div>
        <div>
          <h2 className="text-lg font-bold text-gray-800">{soloFamilia ? 'Padre y madre' : 'Padre, madre y antecedentes'}</h2>
          <p className="text-xs text-gray-500">Registro de Matrícula — Circular N° 30 (Superintendencia de Educación) y estándar EDE</p>
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex items-center gap-2 text-sm font-bold text-gray-700"><Users size={16} /> Padre y madre</div>
        <Familiar rol="madre" valor={valor} onChange={onChange} editable={editable} titular={titular} suplente={suplente} />
        <Familiar rol="padre" valor={valor} onChange={onChange} editable={editable} titular={titular} suplente={suplente} />
      </div>

      {!soloFamilia && <div className="border-t border-gray-100 pt-4">
        <button type="button" onClick={() => setVerMas(!verMas)}
          className="w-full flex items-center justify-between text-sm font-bold text-gray-700">
          <span>Identidad, origen y otros datos</span>
          <span className="flex items-center gap-2 text-xs font-normal text-gray-500">
            {[valor.nacionalidad, valor.pueblo_originario && valor.pueblo_originario !== SIN_PUEBLO ? valor.pueblo_originario : null, valor.vive_con && `Vive con: ${valor.vive_con}`].filter(Boolean).join(' · ')}
            {verMas ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
          </span>
        </button>
        {verMas && (
          editable ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4">
              <div><label className={lbl}>Persona con quien vive</label><Lista v={valor.vive_con} set={v => set('vive_con', v)} opciones={VIVE_CON} /></div>
              <div><label className={lbl}>Nacionalidad</label><Lista v={valor.nacionalidad} set={v => set('nacionalidad', v)} opciones={PAISES} /></div>
              <div><label className={lbl}>Pueblo originario</label><Lista v={valor.pueblo_originario} set={v => set('pueblo_originario', v)} opciones={[SIN_PUEBLO, ...PUEBLOS_ORIGINARIOS]} /></div>
              <div><label className={lbl}>Región de nacimiento</label><Lista v={valor.region_nacimiento} set={v => set('region_nacimiento', v)} opciones={REGIONES_CHILE} /></div>
              <div><label className={lbl}>Ciudad de nacimiento</label><input className={inp} value={valor.ciudad_nacimiento || ''} onChange={e => set('ciudad_nacimiento', e.target.value)} /></div>
              <div><label className={lbl}>Nivel educacional apoderado titular</label><Lista v={valor.nivel_educacional_apoderado} set={v => set('nivel_educacional_apoderado', v)} opciones={NIVELES_EDUCACIONALES} /></div>
              {suplente && <div><label className={lbl}>Nivel educacional apoderado suplente</label><Lista v={valor.nivel_educacional_suplente} set={v => set('nivel_educacional_suplente', v)} opciones={NIVELES_EDUCACIONALES} /></div>}
              <div><label className={lbl}>Identidad de género</label><Lista v={valor.identidad_genero} set={v => set('identidad_genero', v)} opciones={IDENTIDADES_GENERO} vacio="No informada" /></div>
              <div><label className={lbl}>Nombre social (Ley 21.120)</label><input className={inp} value={valor.nombre_social || ''} onChange={e => set('nombre_social', e.target.value)} placeholder="Solo si el/la estudiante lo solicita" /></div>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-3 mt-4">
              <Dato etiqueta="Vive con" valor={valor.vive_con} />
              <Dato etiqueta="Nacionalidad" valor={valor.nacionalidad} />
              <Dato etiqueta="Pueblo originario" valor={valor.pueblo_originario} />
              <Dato etiqueta="Lugar de nacimiento" valor={[valor.ciudad_nacimiento, valor.region_nacimiento].filter(Boolean).join(', ')} />
              <Dato etiqueta="Nivel educ. apoderado" valor={valor.nivel_educacional_apoderado} />
              <Dato etiqueta="Identidad de género" valor={valor.identidad_genero} />
              {valor.nombre_social && <Dato etiqueta="Nombre social" valor={valor.nombre_social} />}
            </div>
          )
        )}
      </div>}
    </div>
  );
}

function Familiar({ rol, valor, onChange, editable, titular, suplente }: { rol: 'padre' | 'madre' } & Props) {
  const etiqueta = rol === 'padre' ? 'Padre' : 'Madre';
  const vinculo = vinculoActual(valor, rol);
  const p: PersonaFamiliar = valor[rol] || {};
  const [rutBuscar, setRutBuscar] = useState(p.rut || '');
  const [buscando, setBuscando] = useState(false);
  const [aviso, setAviso] = useState('');

  const elegir = (v: VinculoFamiliar) => onChange({
    ...valor,
    [`${rol}_es`]: v === 'sin_datos' ? null : v,
    [`sin_datos_${rol}`]: v === 'sin_datos',
  });
  const setP = (campo: keyof PersonaFamiliar, v: string) => onChange({ ...valor, [rol]: { ...p, [campo]: v } });

  const buscar = async () => {
    if (!rutBuscar.trim()) return;
    setBuscando(true); setAviso('');
    try {
      const res = await fetch(`${API_BASE_URL}/estudiante/apoderado/buscar/${encodeURIComponent(rutBuscar.trim())}`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
      });
      const d = await res.json();
      if (d.existe) {
        onChange({ ...valor, [rol]: {
          ...p, rut: d.rut_apoderado, nombres: d.nombres_apoderado, apellido_paterno: d.apellido_paterno_apoderado,
          apellido_materno: d.apellido_materno_apoderado, telefono: d.telefono_apoderado, correo: d.correo_apoderado,
          domicilio: d.domicilio_apoderado,
        } });
        setAviso('Persona encontrada: datos precargados.');
      } else {
        onChange({ ...valor, [rol]: { ...p, rut: rutBuscar.trim() } });
        setAviso('No está registrada: complete sus datos.');
      }
    } catch { setAviso('No se pudo buscar. Complete los datos a mano.'); }
    finally { setBuscando(false); }
  };

  const nombreRef = (a?: ApoderadoRef | null) => a?.nombre?.trim() || '';
  // El padre y la madre son personas distintas: un apoderado ya elegido para el otro rol, o cuyo
  // parentesco lo contradice (una Madre como padre), no se ofrece.
  const otro = rol === 'padre' ? 'madre' : 'padre';
  const usadoPorOtro = (v: 'titular' | 'suplente') => vinculoActual(valor, otro) === v;
  const motivo = (v: 'titular' | 'suplente', a?: ApoderadoRef | null) =>
    !nombreRef(a) ? 'no registrado'
      : usadoPorOtro(v) ? `ya es ${otro === 'madre' ? 'la madre' : 'el padre'}`
      : parentescoContradiceRol(rol, a) ? `figura como ${a?.relacion}` : '';
  const opciones: { v: VinculoFamiliar; texto: string; sub?: string; ok: boolean; motivo?: string }[] = [
    { v: 'titular', texto: 'Es el apoderado titular', sub: nombreRef(titular), ok: !motivo('titular', titular), motivo: motivo('titular', titular) },
    { v: 'suplente', texto: 'Es el apoderado suplente', sub: nombreRef(suplente), ok: !motivo('suplente', suplente), motivo: motivo('suplente', suplente) },
    { v: 'otra', texto: 'Otra persona', ok: true },
    { v: 'sin_datos', texto: 'No se cuenta con datos', ok: true },
  ];

  if (!editable) {
    const nombre = vinculo === 'titular' ? nombreRef(titular) : vinculo === 'suplente' ? nombreRef(suplente)
      : [p.nombres, p.apellido_paterno, p.apellido_materno].filter(Boolean).join(' ');
    return (
      <div className="flex items-start justify-between gap-3 border border-gray-200 rounded-lg px-4 py-3">
        <span className="text-xs font-black text-gray-500 uppercase w-14 pt-0.5">{etiqueta}</span>
        <div className="flex-1 text-sm">
          {vinculo === 'sin_datos' ? <span className="text-amber-700">No se cuenta con datos</span>
            : nombre ? <>
                <span className="font-medium text-gray-800">{nombre}</span>
                {(vinculo === 'titular' || vinculo === 'suplente') && <span className="ml-2 text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-1.5 py-0.5">apoderado {vinculo}</span>}
                {vinculo === 'otra' && (p.telefono || p.correo) && <p className="text-gray-500 text-xs">{[p.telefono, p.correo].filter(Boolean).join(' · ')}</p>}
              </>
            : <span className="text-gray-400 italic">Sin registrar</span>}
        </div>
      </div>
    );
  }

  return (
    <div className="border border-gray-200 rounded-lg p-4 space-y-3">
      <div className="flex items-center gap-2">
        <span className="text-sm font-black text-gray-800">{etiqueta}</span>
        {!vinculo && <span className="text-xs text-red-600 font-semibold">* Seleccione una opción</span>}
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
        {opciones.map(o => (
          <button key={o.v} type="button" disabled={!o.ok} onClick={() => elegir(o.v)}
            className={`text-left rounded-lg border px-3 py-2 text-xs transition-colors ${vinculo === o.v
              ? 'border-blue-600 bg-blue-50 text-blue-900 ring-1 ring-blue-600' : 'border-gray-300 bg-white text-gray-700 hover:border-blue-400'}
              disabled:opacity-40 disabled:cursor-not-allowed`}>
            <span className="flex items-center gap-1 font-bold">{vinculo === o.v && <CheckCircle2 size={13} />}{o.texto}</span>
            {o.sub && <span className="block truncate text-gray-500 mt-0.5">{o.sub}</span>}
            {!o.ok && <span className="block text-gray-400 mt-0.5">{o.motivo || 'no registrado'}</span>}
          </button>
        ))}
      </div>

      {vinculo === 'otra' && (
        <div className="space-y-3 pt-1">
          <div className="flex gap-2 items-end">
            <div className="flex-1">
              <label className={lbl}>RUT (opcional)</label>
              <input className={inp} value={rutBuscar} placeholder="12345678-9"
                onChange={e => { setRutBuscar(e.target.value); setP('rut', e.target.value); }}
                onKeyDown={e => e.key === 'Enter' && (e.preventDefault(), buscar())} />
            </div>
            <button type="button" onClick={buscar} disabled={buscando || !rutBuscar.trim()}
              className="flex items-center gap-1 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 text-white text-sm font-bold px-4 py-2 rounded-lg">
              {buscando ? <Loader2 size={15} className="animate-spin" /> : <Search size={15} />} Buscar
            </button>
          </div>
          {aviso && <p className="text-xs text-blue-800 bg-blue-50 border border-blue-100 rounded px-2 py-1">{aviso}</p>}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div><label className={lbl}>Nombres *</label><input className={inp} value={p.nombres || ''} onChange={e => setP('nombres', e.target.value)} /></div>
            <div><label className={lbl}>Apellido paterno *</label><input className={inp} value={p.apellido_paterno || ''} onChange={e => setP('apellido_paterno', e.target.value)} /></div>
            <div><label className={lbl}>Apellido materno</label><input className={inp} value={p.apellido_materno || ''} onChange={e => setP('apellido_materno', e.target.value)} /></div>
            <div><label className={lbl}>Teléfono</label><input className={inp} value={p.telefono || ''} onChange={e => setP('telefono', e.target.value)} placeholder="+569…" /></div>
            <div><label className={lbl}>Correo</label><input className={inp} type="email" value={p.correo || ''} onChange={e => setP('correo', e.target.value)} /></div>
            <div><label className={lbl}>Nivel educacional</label><Lista v={p.nivel_educacional} set={v => setP('nivel_educacional', v)} opciones={NIVELES_EDUCACIONALES} /></div>
            <div className="sm:col-span-3"><label className={lbl}>Domicilio</label><input className={inp} value={p.domicilio || ''} onChange={e => setP('domicilio', e.target.value)} /></div>
          </div>
          <p className="text-xs text-gray-500">Nombre, apellido y al menos un contacto (teléfono, correo o domicilio).</p>
        </div>
      )}
    </div>
  );
}
