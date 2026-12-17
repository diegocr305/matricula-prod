import { ShieldCheck } from 'lucide-react';
import type { TextosDeclaracionAdmision } from '../../sae/hooks/useSae';

interface Props {
  textos: TextosDeclaracionAdmision;
  nombre: string;
  run: string;
  opcion: 'anotate_lista' | 'fuera_proceso';
  setOpcion: (o: 'anotate_lista' | 'fuera_proceso') => void;
  motivo: string;
  setMotivo: (m: string) => void;
  aceptada: boolean;
  setAceptada: (a: boolean) => void;
  deshabilitado?: boolean;
}

/** Declaracion de admision del establecimiento (steering 27). El texto y la version los entrega el servidor. */
export default function DeclaracionAdmision({ textos, nombre, run, opcion, setOpcion, motivo, setMotivo, aceptada, setAceptada, deshabilitado }: Props) {
  const textoAnotate = textos.texto_anotate.replace('{nombre}', nombre || 'el/la estudiante').replace('{run}', run || 'sin RUN');
  const largo = motivo.trim().replace(/\s+/g, ' ').length;
  const motivoInvalido = opcion === 'fuera_proceso' && (largo < textos.motivo_min || largo > textos.motivo_max);
  return (
    <fieldset className="space-y-3 border-2 border-[#25306B] bg-white p-4" disabled={deshabilitado}>
      <legend className="flex items-center gap-2 px-2 font-bold text-[#25306B]">
        <ShieldCheck size={18} aria-hidden="true" /> Declaración de admisión del establecimiento
      </legend>
      <p className="text-xs text-gray-600">
        Este establecimiento no tiene lista del Sistema de Admisión Escolar cargada. Antes de matricular a un estudiante nuevo, el establecimiento debe declarar cómo ingresó.
      </p>
      <label className={`flex cursor-pointer items-start gap-3 border p-3 ${opcion === 'anotate_lista' ? 'border-[#006BB9] bg-blue-50/50' : 'border-gray-200'}`}>
        <input type="radio" name="declaracion_opcion" className="mt-1 h-4 w-4" checked={opcion === 'anotate_lista'} onChange={() => setOpcion('anotate_lista')} />
        <span className="text-sm leading-relaxed text-gray-800">{textoAnotate}</span>
      </label>
      <label className={`flex cursor-pointer items-start gap-3 border p-3 ${opcion === 'fuera_proceso' ? 'border-[#006BB9] bg-blue-50/50' : 'border-gray-200'}`}>
        <input type="radio" name="declaracion_opcion" className="mt-1 h-4 w-4" checked={opcion === 'fuera_proceso'} onChange={() => setOpcion('fuera_proceso')} />
        <span className="text-sm font-semibold text-gray-800">{textos.texto_fuera_proceso}</span>
      </label>
      {opcion === 'fuera_proceso' && (
        <div>
          <label htmlFor="declaracion-motivo" className="mb-1 block text-sm font-semibold text-gray-700">
            Motivo del ingreso fuera del proceso <span className="text-red-600">*</span>
          </label>
          <textarea
            id="declaracion-motivo" rows={3} maxLength={textos.motivo_max} value={motivo} onChange={e => setMotivo(e.target.value)}
            aria-invalid={motivoInvalido} aria-describedby="declaracion-motivo-ayuda"
            className="w-full border border-gray-300 p-2 text-sm focus:border-[#006BB9] focus:outline-none focus:ring-2 focus:ring-[#006BB9]/30"
          />
          <p id="declaracion-motivo-ayuda" className={`mt-1 text-xs ${motivoInvalido ? 'text-red-700' : 'text-gray-500'}`}>
            Entre {textos.motivo_min} y {textos.motivo_max} caracteres ({largo} escritos).
          </p>
        </div>
      )}
      <label className="flex cursor-pointer items-start gap-3 border-t border-gray-200 pt-3">
        <input type="checkbox" className="mt-1 h-5 w-5" checked={aceptada} onChange={e => setAceptada(e.target.checked)} />
        <span className="text-sm font-bold text-gray-900">Declaro y acepto</span>
      </label>
      <p className="text-xs text-gray-500">Queda registrado con su usuario, fecha y hora.</p>
    </fieldset>
  );
}
