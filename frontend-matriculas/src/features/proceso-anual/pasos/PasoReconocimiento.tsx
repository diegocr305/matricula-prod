import { Link } from 'react-router-dom';
import { School } from 'lucide-react';
import { itemDelPaso } from '../hooks/useAsistentePaso';
import { EncabezadoPaso, PiePaso, QueFalta, type PropsPaso } from './comun';

/** Paso 4 (opcional): registrar el reconocimiento oficial de cada curso en Oferta educativa. */
export default function PasoReconocimiento({ estado, anterior, siguiente }: PropsPaso) {
  const item = itemDelPaso(estado, 'reconocimiento');
  const total = estado.cursos;
  const conDato = Math.max(0, total - (item?.pendientes.length ?? 0));
  return (
    <div className="space-y-4">
      <EncabezadoPaso numero={4} titulo="Reconocimiento oficial" item={item}>
        <p>Indique si cada curso tiene reconocimiento oficial y el número de la resolución. Este paso no impide activar el proceso.</p>
        {total > 0 && <p className="font-semibold">{conDato} de {total} cursos con reconocimiento registrado.</p>}
      </EncabezadoPaso>
      <QueFalta item={item} />
      <Link to="/oferta" className="inline-flex items-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800">
        <School className="w-4 h-4" aria-hidden="true" /> Registrar en Oferta educativa
      </Link>
      <PiePaso anterior={anterior} siguiente={siguiente} textoSiguiente="Saltar este paso" nota="Este paso es opcional." />
    </div>
  );
}
