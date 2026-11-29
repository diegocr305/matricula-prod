import { IdCard, Users } from 'lucide-react';
import {
  type FichaEde, IDENTIDADES_GENERO, NIVELES_EDUCACIONALES, PAISES, type PersonaFamiliar, PUEBLOS_ORIGINARIOS,
  REGIONES_CHILE, SIN_PUEBLO, VIVE_CON,
} from '../config/catalogosEde';

interface Props {
  valor: FichaEde;
  onChange: (f: FichaEde) => void;
  editable: boolean;
  tieneSuplente?: boolean;
}

const inp = 'w-full border border-gray-300 rounded-lg p-2 text-sm outline-none focus:ring-2 focus:ring-blue-500 bg-white';
const lbl = 'block text-xs font-bold text-gray-600 mb-1';

function Campo({ etiqueta, valor, editable, children }: { etiqueta: string; valor?: string | null; editable: boolean; children: React.ReactNode }) {
  return (
    <div>
      <label className={lbl}>{etiqueta}</label>
      {editable ? children : <p className="text-sm text-gray-800 font-medium">{valor || <span className="text-gray-400 italic">Sin registrar</span>}</p>}
    </div>
  );
}

function Lista({ v, set, opciones, vacio = 'Seleccione…' }: { v?: string | null; set: (x: string) => void; opciones: string[]; vacio?: string }) {
  const todas = v && !opciones.includes(v) ? [v, ...opciones] : opciones;
  return (
    <select className={inp} value={v || ''} onChange={e => set(e.target.value)}>
      <option value="">{vacio}</option>
      {todas.map(o => <option key={o} value={o}>{o}</option>)}
    </select>
  );
}

// Campos de la Circular 0030 / EDE: identidad, origen, con quién vive, padre y madre.
export default function SeccionFichaEde({ valor, onChange, editable, tieneSuplente }: Props) {
  const set = (campo: keyof FichaEde, v: any) => onChange({ ...valor, [campo]: v });

  const persona = (rol: 'padre' | 'madre', titulo: string) => {
    const p: PersonaFamiliar = valor[rol] || {};
    const sinDatos = valor[`sin_datos_${rol}`];
    const setP = (campo: keyof PersonaFamiliar, v: string) => onChange({ ...valor, [rol]: { ...p, [campo]: v } });
    const nombre = [p.nombres, p.apellido_paterno, p.apellido_materno].filter(Boolean).join(' ');
    return (
      <div className="border border-gray-200 rounded-lg p-4 space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <h4 className="text-sm font-black text-gray-700">{titulo}{editable && !sinDatos && <span className="text-red-500"> *</span>}</h4>
          {editable ? (
            <label className="flex items-center gap-2 text-xs text-gray-700 cursor-pointer">
              <input type="checkbox" checked={sinDatos} onChange={e => set(`sin_datos_${rol}`, e.target.checked)} />
              No se cuenta con datos {rol === 'padre' ? 'del padre' : 'de la madre'}
            </label>
          ) : sinDatos && <span className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-2 py-0.5">Sin datos declarados</span>}
        </div>
        {!sinDatos && (editable ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div><label className={lbl}>RUT (opcional)</label><input className={inp} value={p.rut || ''} onChange={e => setP('rut', e.target.value)} placeholder="12345678-9" /></div>
            <div><label className={lbl}>Nombres *</label><input className={inp} value={p.nombres || ''} onChange={e => setP('nombres', e.target.value)} /></div>
            <div><label className={lbl}>Apellido paterno *</label><input className={inp} value={p.apellido_paterno || ''} onChange={e => setP('apellido_paterno', e.target.value)} /></div>
            <div><label className={lbl}>Apellido materno</label><input className={inp} value={p.apellido_materno || ''} onChange={e => setP('apellido_materno', e.target.value)} /></div>
            <div><label className={lbl}>Teléfono</label><input className={inp} value={p.telefono || ''} onChange={e => setP('telefono', e.target.value)} placeholder="+569…" /></div>
            <div><label className={lbl}>Correo</label><input className={inp} type="email" value={p.correo || ''} onChange={e => setP('correo', e.target.value)} /></div>
            <div className="sm:col-span-2"><label className={lbl}>Domicilio</label><input className={inp} value={p.domicilio || ''} onChange={e => setP('domicilio', e.target.value)} /></div>
            <div><label className={lbl}>Nivel educacional</label><Lista v={p.nivel_educacional} set={v => setP('nivel_educacional', v)} opciones={NIVELES_EDUCACIONALES} /></div>
            <p className="text-xs text-gray-500 sm:col-span-2">Indique al menos un dato de contacto (teléfono, correo o domicilio).</p>
          </div>
        ) : (
          <div className="text-sm text-gray-800 space-y-0.5">
            <p className="font-medium">{nombre || <span className="text-gray-400 italic">Sin registrar</span>}</p>
            {(p.telefono || p.correo) && <p className="text-gray-600">{[p.telefono, p.correo].filter(Boolean).join(' · ')}</p>}
            {p.domicilio && p.domicilio !== 'Sin registro' && <p className="text-gray-600">{p.domicilio}</p>}
            {p.nivel_educacional && <p className="text-gray-500 text-xs">Nivel educacional: {p.nivel_educacional}</p>}
          </div>
        ))}
      </div>
    );
  };

  return (
    <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-200 space-y-6">
      <div className="flex items-center gap-3 pb-3 border-b border-gray-100">
        <div className="p-2 bg-indigo-50 rounded-lg text-indigo-600"><IdCard size={24} /></div>
        <div>
          <h2 className="text-lg font-bold text-gray-800">Antecedentes del Registro de Matrícula</h2>
          <p className="text-xs text-gray-500">Datos exigidos por la Circular N° 30 (Superintendencia de Educación) y el estándar EDE</p>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Campo etiqueta="Nombre social (Ley 21.120)" valor={valor.nombre_social} editable={editable}>
          <input className={inp} value={valor.nombre_social || ''} onChange={e => set('nombre_social', e.target.value)} placeholder="Solo si el/la estudiante lo solicita" />
        </Campo>
        <Campo etiqueta="Identidad de género" valor={valor.identidad_genero} editable={editable}>
          <Lista v={valor.identidad_genero} set={v => set('identidad_genero', v)} opciones={IDENTIDADES_GENERO} vacio="No informada" />
        </Campo>
        <Campo etiqueta="Nacionalidad" valor={valor.nacionalidad} editable={editable}>
          <Lista v={valor.nacionalidad} set={v => set('nacionalidad', v)} opciones={PAISES} />
        </Campo>
        <Campo etiqueta="Pueblo originario" valor={valor.pueblo_originario} editable={editable}>
          <Lista v={valor.pueblo_originario} set={v => set('pueblo_originario', v)} opciones={[SIN_PUEBLO, ...PUEBLOS_ORIGINARIOS]} />
        </Campo>
        <Campo etiqueta="Región de nacimiento" valor={valor.region_nacimiento} editable={editable}>
          <Lista v={valor.region_nacimiento} set={v => set('region_nacimiento', v)} opciones={REGIONES_CHILE} />
        </Campo>
        <Campo etiqueta="Ciudad de nacimiento" valor={valor.ciudad_nacimiento} editable={editable}>
          <input className={inp} value={valor.ciudad_nacimiento || ''} onChange={e => set('ciudad_nacimiento', e.target.value)} />
        </Campo>
        <Campo etiqueta="Persona con quien vive" valor={valor.vive_con} editable={editable}>
          <Lista v={valor.vive_con} set={v => set('vive_con', v)} opciones={VIVE_CON} />
        </Campo>
        <Campo etiqueta="Nivel educacional apoderado titular" valor={valor.nivel_educacional_apoderado} editable={editable}>
          <Lista v={valor.nivel_educacional_apoderado} set={v => set('nivel_educacional_apoderado', v)} opciones={NIVELES_EDUCACIONALES} />
        </Campo>
        {tieneSuplente && (
          <Campo etiqueta="Nivel educacional apoderado suplente" valor={valor.nivel_educacional_suplente} editable={editable}>
            <Lista v={valor.nivel_educacional_suplente} set={v => set('nivel_educacional_suplente', v)} opciones={NIVELES_EDUCACIONALES} />
          </Campo>
        )}
      </div>

      <div className="space-y-3">
        <div className="flex items-center gap-2 text-sm font-bold text-gray-700"><Users size={16} /> Padre y madre</div>
        {persona('padre', 'Padre')}
        {persona('madre', 'Madre')}
      </div>
    </div>
  );
}
