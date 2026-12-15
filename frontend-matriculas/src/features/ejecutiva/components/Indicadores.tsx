import type { VistaEjecutivaDatos } from '../hooks/useVistaEjecutiva';

function Tarjeta({ titulo, valor, detalle }: { titulo: string; valor: string | number; detalle?: string }) {
  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm p-4">
      <p className="text-xs font-medium text-gray-500">{titulo}</p>
      <p className="text-3xl font-extrabold text-blue-900 tabular-nums mt-1">{valor}</p>
      {detalle && <p className="text-xs text-gray-500 mt-1">{detalle}</p>}
    </div>
  );
}

const num = (n: number) => n.toLocaleString('es-CL');

/** Indicadores que no se repiten en la tabla de grupos (proyectados, matriculados y avance ya estan ahi). */
export default function Indicadores({ i }: { i: VistaEjecutivaDatos['indicadores'] }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <Tarjeta titulo="Firmadas" valor={num(i.firmadas_cu + i.firmadas_papel)} detalle={`Clave Única ${num(i.firmadas_cu)} · papel ${num(i.firmadas_papel)}`} />
      <Tarjeta titulo="Nuevos SAE sin matricular" valor={num(i.nuevos_sae_sin_matricular)} />
      <Tarjeta titulo="Colegios con proceso activo" valor={`${i.colegios_activos} de ${i.colegios_total}`} />
    </div>
  );
}
