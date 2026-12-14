import { Loader2 } from 'lucide-react';
import { ContadorNuevosSae } from './NuevosSaePorMatricular';
import { COLOR_OCUPACION } from './OcupacionPorCurso';
import { buscarFilaCurso, type OcupacionPorCursoDatos } from './hooks/useOcupacionPorCurso';

interface Props {
  /** Curso elegido en el filtro de la grilla. */
  curso: string;
  anio: number;
  ocupacion: OcupacionPorCursoDatos;
  /** Nuevos SAE por matricular del grado del curso (null = sin lista SAE o sin acceso: no se muestra). */
  nuevosSae?: number | null;
  /** Abre la lista nominal; solo para perfiles que pueden verla. */
  onVerNuevosSae?: () => void;
}

const dato = (v: number | null) => (v === null || v === undefined ? '—' : v);

/**
 * Barra con la ocupación SOLO del curso filtrado (misma fuente y colores que la tabla «Ocupación por curso»):
 * capacidad, matriculados, por confirmar y vacantes. No depende de haber elegido el plan de estudio.
 */
export default function BarraCursoFiltrado({ curso, anio, ocupacion, nuevosSae = null, onVerNuevosSae }: Props) {
  const { filas, cargando, error, noDisponible } = ocupacion;
  const fila = buscarFilaCurso(filas, curso);
  if (cargando && !fila) {
    return <p className="mb-3 flex items-center gap-2 text-xs text-gray-600"><Loader2 size={12} className="animate-spin" aria-hidden="true" /> Cargando ocupación del curso…</p>;
  }
  if (error || noDisponible) return null;
  if (!fila) {
    return (
      <p className="mb-3 border border-gray-200 bg-gray-50 px-4 py-2 text-xs text-gray-600" data-testid="barra-curso-sin-datos">
        {curso} · Este curso no está en la oferta educativa {anio}: sin capacidad registrada.
      </p>
    );
  }
  return (
    <div role="status" data-testid="barra-curso-filtrado"
      className={`mb-3 flex flex-wrap items-center gap-x-5 gap-y-1 border border-gray-200 px-4 py-2 text-sm ${COLOR_OCUPACION[fila.ocupacion] || 'bg-white'}`}>
      <strong className="text-[#25306B]">{fila.curso_etiqueta}</strong>
      <span>Capacidad <strong>{dato(fila.cupos)}</strong></span>
      <span>Matriculados <strong>{fila.matriculados}</strong></span>
      <span>Por confirmar <strong>{fila.por_confirmar}</strong></span>
      <span title="Capacidad menos matriculados: lo que hoy queda libre.">Vacantes hoy <strong>{dato(fila.vacantes_hoy)}</strong></span>
      <span title="Capacidad menos matriculados y por confirmar: si todos los pre-matriculados confirman.">
        Vacantes si todos confirman <strong>{dato(fila.vacantes_si_confirman)}</strong>
      </span>
      {nuevosSae !== null && <ContadorNuevosSae cantidad={nuevosSae} onVer={onVerNuevosSae} />}
      {fila.cupos === null && <span className="text-xs text-gray-600">Capacidad no registrada en Oferta educativa.</span>}
    </div>
  );
}
