import type { Propuesta, Proyeccion } from '../hooks/useProcesoAnual';
import { itemDelPaso } from '../hooks/useAsistentePaso';
import EstructuraAnual from '../EstructuraAnual';
import { EncabezadoPaso, PiePaso, QueFalta, type PropsPaso } from './comun';
import ResumenGrados from './ResumenGrados';

interface Props extends PropsPaso {
  propuesta: Propuesta | null;
  proyeccion: Proyeccion | null;
  cargando: boolean;
  error: string;
}

/** Paso 1: el Director/a confirma, agrega o quita los cursos y define capacidad y cupos. */
export default function PasoCursos({ colegio, estado, onCambio, siguiente, propuesta, proyeccion, cargando, error }: Props) {
  const item = itemDelPaso(estado, 'cursos');
  return (
    <div className="space-y-4">
      <EncabezadoPaso numero={1} titulo="Cursos y cupos" item={item}>
        <p>La lista parte de los cursos del año anterior. Revise cada curso, agregue o quite los que cambiaron e indique cuántos alumnos caben (capacidad) y cuántos cupos ofrece.</p>
        <p>Al terminar, confirme la estructura: queda registrado quién la confirmó y cuándo.</p>
      </EncabezadoPaso>
      <QueFalta item={item} />
      {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{error}</p>}
      {cargando && <p className="text-sm text-gray-500">Cargando cursos…</p>}
      {propuesta && !cargando && (
        <>
          <ResumenGrados proyeccion={proyeccion} />
          <EstructuraAnual colegio={colegio} estado={estado} propuesta={propuesta} proyeccion={proyeccion} onCambio={onCambio} resaltar alGuardar={siguiente} />
        </>
      )}
      <PiePaso siguiente={siguiente} />
    </div>
  );
}
