import { useState } from 'react';
import { Plus } from 'lucide-react';
import type { NuevaModificacion, useConfiguracionCalendario } from '../hooks/useConfiguracionCalendario';
import SelectorAlcance from './SelectorAlcance';
import {
  errorFechaDocumento, errorFechaEnAnio, validarAlcance, type ModoAlcance,
} from '../../../config/alcanceCalendario';

type Props = {
  h: ReturnType<typeof useConfiguracionCalendario>;
  ejecutar: (accion: () => Promise<void>, exito: string) => Promise<void>;
};

export const MODIFICACION_VACIA: NuevaModificacion = {
  fecha: '', trabajado: false, cod_tipo_ensenanza: null, cod_grado: null, letra: '', motivo: '', rex_numero: '', rex_fecha: '',
};
const entradaClase = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';
const etiquetaClase = 'text-xs text-gray-500 flex flex-col gap-1';

/** Valida la modificación antes de enviarla. Lista vacía = correcta. */
export const erroresModificacion = (m: NuevaModificacion, modo: ModoAlcance, anio: number): string[] => {
  const errores: string[] = [];
  const errFecha = errorFechaEnAnio(m.fecha, anio, 'El día');
  if (errFecha) errores.push(errFecha);
  if (!m.rex_numero.trim()) errores.push('Indique el N° de REX u oficio que autoriza el cambio.');
  const errDoc = errorFechaDocumento(m.rex_fecha, 'La fecha de la REX');
  if (errDoc) errores.push(errDoc);
  errores.push(...validarAlcance(modo, m));
  return errores;
};

export default function FormularioModificacion({ h, ejecutar }: Props) {
  const [nueva, setNueva] = useState<NuevaModificacion>(MODIFICACION_VACIA);
  const [modo, setModo] = useState<ModoAlcance>('colegio');
  const [errores, setErrores] = useState<string[]>([]);

  const agregar = async () => {
    const encontrados = erroresModificacion(nueva, modo, h.anio);
    setErrores(encontrados);
    if (encontrados.length > 0) return;
    await ejecutar(async () => {
      try {
        await h.agregarModificacion(modo === 'colegio' ? { ...nueva, cod_tipo_ensenanza: null, cod_grado: null, letra: '' } : nueva);
      } catch (e: any) {
        setErrores([e.message]);
        throw e;
      }
      setNueva(MODIFICACION_VACIA);
      setModo('colegio');
      setErrores([]);
    }, 'Modificación registrada.');
  };

  return (
    <div className="border-t pt-4 space-y-3">
      <h3 className="text-sm font-semibold text-gray-700">Agregar una modificación</h3>
      <div className="text-xs text-gray-600 bg-blue-50 border border-blue-100 rounded-lg px-3 py-2 space-y-1">
        <p><strong>Día NO trabajado:</strong> el colegio no hizo clases ese día aunque el calendario regional diga que sí. Ejemplo: la REX autoriza suspender el 15 de junio por un corte de agua.</p>
        <p><strong>Día trabajado:</strong> el colegio hizo clases un día que el calendario marca sin clases. Ejemplo: un sábado de recuperación autorizado por REX.</p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
        <label className={etiquetaClase}>
          Día
          <input type="date" className={entradaClase} value={nueva.fecha} min={`${h.anio}-01-01`} max={`${h.anio}-12-31`} onChange={(e) => setNueva({ ...nueva, fecha: e.target.value })} />
        </label>
        <label className={etiquetaClase}>
          Tipo de modificación
          <select className={entradaClase} value={nueva.trabajado ? 'si' : 'no'} onChange={(e) => setNueva({ ...nueva, trabajado: e.target.value === 'si' })}>
            <option value="no">Día NO trabajado</option>
            <option value="si">Día trabajado</option>
          </select>
        </label>
        <label className={etiquetaClase}>
          N° de REX u oficio (obligatorio)
          <input className={entradaClase} maxLength={40} value={nueva.rex_numero} onChange={(e) => setNueva({ ...nueva, rex_numero: e.target.value })} />
        </label>
        <label className={etiquetaClase}>
          Fecha de la REX u oficio
          <input type="date" className={entradaClase} value={nueva.rex_fecha} onChange={(e) => setNueva({ ...nueva, rex_fecha: e.target.value })} />
        </label>
        <SelectorAlcance
          idBase="mod" modo={modo} valor={nueva} cursos={h.cursos} anio={h.anio}
          onModo={setModo} onValor={(a) => setNueva({ ...nueva, ...a })}
        />
        <label className={`${etiquetaClase} md:col-span-2`}>
          Motivo (opcional)
          <input className={entradaClase} maxLength={500} value={nueva.motivo} onChange={(e) => setNueva({ ...nueva, motivo: e.target.value })} />
        </label>
      </div>
      {errores.length > 0 && (
        <ul role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-4 py-2 list-disc list-inside">
          {errores.map((e) => <li key={e}>{e}</li>)}
        </ul>
      )}
      <button
        className="inline-flex items-center justify-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800"
        onClick={agregar}
      >
        <Plus className="w-4 h-4" /> Agregar modificación
      </button>
    </div>
  );
}
