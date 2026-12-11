import { useCallback, useEffect, useState } from 'react';
import { ChevronDown, ChevronUp, Loader2 } from 'lucide-react';
import { llamarApi } from '../usuarios/api';
import { puedeMarcarNoRenueva } from '../../config/roles';

interface FilaOcupacion {
  cod_tipo_ensenanza: number;
  cod_grado: number;
  letra: string;
  curso_etiqueta: string;
  cupos: number | null;
  matriculados: number;
  por_confirmar: number;
  vacantes_hoy: number | null;
  vacantes_si_confirman: number | null;
  ocupacion: 'sin_vacantes' | 'no_alcanza' | 'ok' | 'sin_datos';
}

interface Props {
  anio: number;
  idEstablecimiento: number | string | null;
  rol?: string | null;
  /** Filtra la grilla por el curso y deja ver sus pre-matrículas por confirmar (donde se marca «No renueva»). */
  onVerPorConfirmar: (curso: string) => void;
}

const COLOR: Record<FilaOcupacion['ocupacion'], string> = {
  sin_vacantes: 'bg-red-50 text-red-800',
  no_alcanza: 'bg-yellow-50 text-yellow-900',
  ok: '',
  sin_datos: 'text-gray-500',
};

/** Tabla «Ocupación por curso» (steering 23): cupos, matriculados, por confirmar y vacantes de todos los cursos del colegio y año. Solo conteos. */
export default function OcupacionPorCurso({ anio, idEstablecimiento, rol, onVerPorConfirmar }: Props) {
  const [abierta, setAbierta] = useState(false);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [filas, setFilas] = useState<FilaOcupacion[]>([]);
  const [noDisponible, setNoDisponible] = useState(false);

  const cargar = useCallback(async () => {
    if (!idEstablecimiento) return;
    setCargando(true);
    setError('');
    try {
      const d = await llamarApi<{ cursos: FilaOcupacion[]; no_disponible: boolean }>(`/oferta/ocupacion?anio=${anio}&establecimiento_id=${idEstablecimiento}`);
      setFilas(d.cursos || []);
      setNoDisponible(Boolean(d.no_disponible));
    } catch (e: any) {
      setError(e.message || 'No se pudo cargar la ocupación por curso.');
    } finally {
      setCargando(false);
    }
  }, [anio, idEstablecimiento]);

  useEffect(() => { if (abierta) cargar(); }, [abierta, cargar]);

  if (!idEstablecimiento) return null;
  return (
    <section className="mb-4 border border-gray-200 bg-white" data-testid="ocupacion-por-curso">
      <button type="button" onClick={() => setAbierta((v) => !v)} aria-expanded={abierta}
        className="flex w-full items-center justify-between px-4 py-2 text-left text-sm font-bold text-[#25306B] hover:bg-[#EDF0F5] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]">
        <span>Ocupación por curso {anio}</span>
        {abierta ? <ChevronUp size={16} aria-hidden="true" /> : <ChevronDown size={16} aria-hidden="true" />}
      </button>
      {abierta && (
        <div className="border-t border-gray-200 p-3">
          <p className="mb-2 text-xs text-gray-600">
            Los «por confirmar» son pre-matrículas «Por renovar» o «Pendiente firma»: no descuentan vacantes hoy. Si un alumno no volverá,
            {puedeMarcarNoRenueva(rol) ? ' márquelo «No renueva» desde la lista del curso para liberar el cupo.' : ' pídale al Director/a que lo marque «No renueva».'}
          </p>
          {cargando && <p className="flex items-center gap-2 text-sm text-gray-600"><Loader2 size={14} className="animate-spin" aria-hidden="true" /> Cargando…</p>}
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          {!cargando && !error && noDisponible && <p className="text-sm text-gray-600">La ocupación por curso aún no está disponible.</p>}
          {!cargando && !error && !noDisponible && filas.length === 0 && <p className="text-sm text-gray-600">No hay cursos para mostrar.</p>}
          {!cargando && filas.length > 0 && (
            <div className="overflow-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-gray-200 bg-gray-50 text-[11px] uppercase tracking-wider text-gray-500">
                    <th scope="col" className="px-3 py-2">Curso</th>
                    <th scope="col" className="px-3 py-2 text-right">Cupos</th>
                    <th scope="col" className="px-3 py-2 text-right">Matriculados</th>
                    <th scope="col" className="px-3 py-2 text-right">Por confirmar</th>
                    <th scope="col" className="px-3 py-2 text-right">Vacantes hoy</th>
                    <th scope="col" className="px-3 py-2 text-right">Vacantes si todos confirman</th>
                    <th scope="col" className="px-3 py-2"><span className="sr-only">Acciones</span></th>
                  </tr>
                </thead>
                <tbody>
                  {filas.map((f) => (
                    <tr key={`${f.cod_tipo_ensenanza}-${f.cod_grado}-${f.letra}`} className={`border-b border-gray-100 ${COLOR[f.ocupacion]}`}>
                      <th scope="row" className="px-3 py-2 font-semibold">{f.curso_etiqueta}</th>
                      <td className="px-3 py-2 text-right">{f.cupos ?? '—'}</td>
                      <td className="px-3 py-2 text-right">{f.matriculados}</td>
                      <td className="px-3 py-2 text-right">{f.por_confirmar}</td>
                      <td className="px-3 py-2 text-right font-bold">{f.vacantes_hoy ?? '—'}</td>
                      <td className="px-3 py-2 text-right">{f.vacantes_si_confirman ?? '—'}</td>
                      <td className="px-3 py-2 text-right">
                        {f.por_confirmar > 0 && (
                          <button type="button" onClick={() => onVerPorConfirmar(f.curso_etiqueta)}
                            className="text-xs font-semibold text-[#006BB9] underline hover:text-[#25306B] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#006BB9]">
                            Ver por confirmar
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
}