import { useCallback, useEffect, useState } from 'react';
import { FileCheck2, Save } from 'lucide-react';
import { llamarApi } from '../../usuarios/api';

type Props = {
  anio: number;
  colegioSeleccionado: string;
  puedeEditar: boolean;
  ejecutar: (accion: () => Promise<void>, exito: string) => Promise<void>;
};

interface EstadoCertificado {
  variante: 'alumno_regular' | 'matricula_anticipada' | 'bloqueado';
  mensaje: string;
  aviso: string | null;
  fuente: 'configuracion_colegio' | 'calendario' | 'sin_calendario';
  habilitado_desde: string | null;
  inicio_clases_calendario: string | null;
  configurado: boolean;
  fecha_habilitacion_colegio: string | null;
  antes_de_inicio: 'certificado_matricula' | 'bloquear';
  envio_automatico: boolean;
  envio_automatico_por_entorno: boolean;
}

const entradaClase = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white disabled:bg-gray-100 disabled:text-gray-500';
const fechaCorta = (iso: string) => {
  const [a, m, d] = iso.split('-');
  return `${d}-${m}-${a}`;
};
const FUENTES: Record<EstadoCertificado['fuente'], string> = {
  configuracion_colegio: 'fecha fijada por el colegio',
  calendario: 'inicio de clases del calendario',
  sin_calendario: 'sin calendario cargado',
};

/** Regla de emisión del certificado de alumno regular y envío automático al titular (por colegio y año). */
export default function CertificadoAlumnoRegular({ anio, colegioSeleccionado, puedeEditar, ejecutar }: Props) {
  const [estado, setEstado] = useState<EstadoCertificado | null>(null);
  const [error, setError] = useState('');
  const [fecha, setFecha] = useState('');
  const [antes, setAntes] = useState<'certificado_matricula' | 'bloquear'>('certificado_matricula');
  const [auto, setAuto] = useState(false);

  const qs = useCallback(() => {
    const p = new URLSearchParams({ anio: String(anio) });
    if (colegioSeleccionado) p.append('establecimiento_id', colegioSeleccionado);
    return p.toString();
  }, [anio, colegioSeleccionado]);

  const aplicar = (e: EstadoCertificado) => {
    setEstado(e);
    setFecha(e.fecha_habilitacion_colegio ?? '');
    setAntes(e.antes_de_inicio);
    setAuto(e.envio_automatico);
  };

  const cargar = useCallback(async () => {
    setError('');
    try {
      aplicar(await llamarApi<EstadoCertificado>(`/certificado-regular/config?${qs()}`));
    } catch (e: any) {
      setEstado(null);
      setError(e.message);
    }
  }, [qs]);

  useEffect(() => { cargar(); }, [cargar]);

  const guardar = async () => {
    aplicar(await llamarApi<EstadoCertificado>(`/certificado-regular/config?${qs()}`, {
      metodo: 'PUT',
      cuerpo: { anio, fecha_habilitacion: fecha || null, antes_de_inicio: antes, envio_automatico: auto },
    }));
  };

  if (error) {
    return (
      <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5">
        <h2 className="font-bold text-gray-800 mb-1">Certificado de alumno regular {anio}</h2>
        <p className="text-sm text-amber-700">{/establecimiento/i.test(error) && !colegioSeleccionado ? 'Seleccione un establecimiento en el menú superior.' : error}</p>
      </section>
    );
  }
  if (!estado) return null;

  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-4">
      <div className="flex items-center gap-2">
        <FileCheck2 className="w-5 h-5 text-blue-900" />
        <h2 className="font-bold text-gray-800">Certificado de alumno regular {anio}</h2>
      </div>
      <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900">
        {estado.habilitado_desde ? (
          <p>
            Se habilita desde el <strong>{fechaCorta(estado.habilitado_desde)}</strong> ({FUENTES[estado.fuente]}).
          </p>
        ) : (
          <p>No hay fecha de habilitación: no hay calendario cargado para {anio} ni fecha fijada por el colegio.</p>
        )}
        <p className="mt-1">{estado.mensaje}</p>
        {estado.aviso && <p className="mt-1 text-amber-700">{estado.aviso}</p>}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Fecha de habilitación (opcional)
          <input
            type="date" className={entradaClase} disabled={!puedeEditar} value={fecha}
            min={`${anio}-01-01`} max={`${anio}-12-31`} onChange={(e) => setFecha(e.target.value)}
          />
          <span className="text-xs text-gray-400">
            Vacío: se usa el inicio de clases del calendario{estado.inicio_clases_calendario ? ` (${fechaCorta(estado.inicio_clases_calendario)})` : ''}.
          </span>
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Antes de esa fecha
          <select className={entradaClase} disabled={!puedeEditar} value={antes} onChange={(e) => setAntes(e.target.value as typeof antes)}>
            <option value="certificado_matricula">Emitir «Certificado de matrícula» (sin «Alumno Regular»)</option>
            <option value="bloquear">Bloquear la emisión</option>
          </select>
        </label>
        <div className="flex flex-col gap-1 text-sm text-gray-700 justify-end">
          <label className="flex items-center gap-2">
            <input type="checkbox" disabled={!puedeEditar} checked={auto} onChange={(e) => setAuto(e.target.checked)} />
            Enviar automáticamente al apoderado titular al emitir
          </label>
          {estado.envio_automatico_por_entorno && !estado.configurado && (
            <span className="text-xs text-gray-400">Activo por la configuración general del sistema.</span>
          )}
        </div>
      </div>
      {puedeEditar ? (
        <button
          className="inline-flex items-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800"
          onClick={() => ejecutar(guardar, 'Configuración del certificado guardada.')}
        >
          <Save className="w-4 h-4" /> Guardar
        </button>
      ) : (
        <p className="text-xs text-gray-500">Solo Director/a y TI pueden modificar esta configuración.</p>
      )}
    </section>
  );
}
