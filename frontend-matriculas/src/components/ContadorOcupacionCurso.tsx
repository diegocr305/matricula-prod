import type { OcupacionOferta } from '../utils/ocupacionCurso';

interface Props {
  ocupacion: OcupacionOferta | null;
  /** Texto del curso, solo para el aria-label. */
  curso?: string;
}

/** Contador por curso (steering 23): «Cupos X · Matriculados Y · Por confirmar Z · Vacantes hoy V». Sin cupos registrados no se muestra. */
export default function ContadorOcupacionCurso({ ocupacion, curso }: Props) {
  if (!ocupacion?.cursoEncontrado || ocupacion.cupos === null || ocupacion.vacantesHoy === null) return null;
  const sinVacantes = ocupacion.vacantesHoy <= 0;
  const noAlcanza = !sinVacantes && ocupacion.vacantesSiConfirman !== null && ocupacion.vacantesSiConfirman < 0;
  const clase = sinVacantes
    ? 'border-red-200 bg-red-50 text-red-800'
    : noAlcanza ? 'border-yellow-300 bg-yellow-50 text-yellow-900' : 'border-emerald-200 bg-emerald-50 text-emerald-800';
  return (
    <div className={`border px-3 py-2 text-xs font-semibold ${clase}`} data-testid="contador-ocupacion-curso" aria-label={`Ocupación del curso ${curso ?? ''}`}>
      Cupos {ocupacion.cupos} · Matriculados {ocupacion.matriculados} · Por confirmar {ocupacion.porConfirmar} · Vacantes hoy {Math.max(0, ocupacion.vacantesHoy)}
      {noAlcanza && ocupacion.vacantesSiConfirman !== null && (
        <span className="ml-1 font-normal">(si todos los por confirmar confirman: {ocupacion.vacantesSiConfirman})</span>
      )}
    </div>
  );
}