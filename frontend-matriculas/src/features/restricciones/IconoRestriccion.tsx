import { ShieldAlert } from 'lucide-react';

/** Ícono de alerta de las grillas: el estudiante tiene una restricción vigente (el detalle está en su ficha). */
export default function IconoRestriccion() {
  return (
    <span className="inline-flex shrink-0 text-red-600" title="Tiene una restricción vigente: vea el detalle en la ficha del estudiante" data-testid="icono-restriccion">
      <ShieldAlert size={16} aria-hidden="true" />
      <span className="sr-only">Tiene una restricción vigente</span>
    </span>
  );
}
