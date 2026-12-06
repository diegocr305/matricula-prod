import { Link } from 'react-router-dom';
import { CalendarDays } from 'lucide-react';
import { itemDelPaso } from '../hooks/useAsistentePaso';
import { EncabezadoPaso, PiePaso, QueFalta, type PropsPaso } from './comun';

/** Enlace a Calendario y cursos que vuelve a este paso tras guardar el regimen (solo rutas internas del proceso anual). */
export const ENLACE_REGIMEN = `/academico/calendario?volver=${encodeURIComponent('/proceso-anual?paso=regimen')}`;

/** Paso 3: registrar el regimen del colegio (semestral o trimestral) en Calendario y cursos. */
export default function PasoRegimen({ estado, anterior, siguiente }: PropsPaso) {
  const item = itemDelPaso(estado, 'regimen');
  return (
    <div className="space-y-4">
      <EncabezadoPaso numero={3} titulo="Régimen del calendario" item={item}>
        <p>El régimen indica si el colegio trabaja con semestres o trimestres y si tiene jornada escolar completa. El calendario del año depende de este dato.</p>
        <p>Se registra en la pantalla Calendario y cursos. Al guardar, el sistema le ofrece volver a este asistente.</p>
      </EncabezadoPaso>
      <QueFalta item={item} />
      <Link to={ENLACE_REGIMEN} className="inline-flex items-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800">
        <CalendarDays className="w-4 h-4" aria-hidden="true" /> {item?.ok ? 'Revisar el régimen' : 'Registrar el régimen'}
      </Link>
      <PiePaso anterior={anterior} siguiente={siguiente} />
    </div>
  );
}
