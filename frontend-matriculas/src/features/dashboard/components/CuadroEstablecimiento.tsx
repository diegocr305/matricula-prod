import { Building2 } from 'lucide-react';
import InfoTip from '../../../components/InfoTip';

export interface FilaCursoEstablecimiento {
  curso: string;
  capacidad: number;
  matriculados: number;
  por_confirmar: number;
  vacantes: number | null;
}
export interface CuadroEstablecimientoDatos {
  modo: 'establecimiento';
  anio: number;
  id_establecimiento: number;
  totales: {
    matriculados: number;
    por_confirmar: number;
    pendientes_firma: number;
    capacidad: number;
    vacantes: number | null;
    pct_ocupacion: number | null;
  };
  cursos: FilaCursoEstablecimiento[];
  sin_datos: { estructura: boolean; capacidad: boolean };
}

const ALCANCE = 'Cuenta todos los niveles del establecimiento, incluida la educación especial y la de adultos. Alumnos distintos del año.';
const AYUDA_MATRICULADOS = 'Matrícula vigente (activa o pendiente de retiro, sin fecha de retiro), más la firmada que espera pasar a activa. No incluye pre-matrículas por confirmar, pendientes de firma, «No renueva» ni anuladas. ' + ALCANCE;
const AYUDA_POR_CONFIRMAR = 'Pre-matrículas generadas desde el año anterior en estado «Por renovar» que el apoderado aún no confirma. No cuenta retiradas ni anuladas. ' + ALCANCE;
const AYUDA_PENDIENTES_FIRMA = 'Matrículas que esperan la firma del apoderado (o del propio estudiante, en adultos): renovaciones confirmadas y matrículas nuevas en «Pendiente Firma». ' + ALCANCE;
const AYUDA_CAPACIDAD = 'Suma de la capacidad autorizada de todos los cursos del año registrados en Oferta educativa, de cualquier tipo de enseñanza (incluye educación especial y adultos).';
const AYUDA_VACANTES = 'Capacidad menos matriculados, solo en los cursos que tienen capacidad registrada. Negativo = sobre la capacidad.';
const AYUDA_OCUPACION = 'Ocupación de las salas: matriculados dividido por la capacidad autorizada. Solo cuenta cursos con capacidad registrada.';
const AYUDA_CURSO = 'Cada fila es un curso registrado en Oferta educativa del año. «Sin curso en la estructura» agrupa matrículas cuyo curso no figura en esa oferta.';

const num = (v: number | null) => (v === null ? 'Sin datos' : v);

function Dato({ titulo, valor, ayuda, tono }: { titulo: string; valor: string | number; ayuda: string; tono?: string }) {
  const sinDatos = valor === 'Sin datos';
  return (
    <div className="bg-gray-50 border border-gray-200 rounded-lg px-3 py-2">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-500 flex items-center gap-1">{titulo}<InfoTip titulo={titulo} texto={ayuda} /></p>
      <p className={`font-black tabular-nums ${sinDatos ? 'text-base text-gray-400' : `text-2xl ${tono ?? 'text-blue-950'}`}`}>{valor}</p>
    </div>
  );
}

function Th({ children, ayuda, derecha = true }: { children: string; ayuda: string; derecha?: boolean }) {
  return (
    <th className={`py-2 pr-3 font-medium ${derecha ? 'text-right' : ''}`}>
      <span className={`inline-flex items-center gap-1 ${derecha ? 'justify-end' : ''}`}>{children}<InfoTip titulo={children} texto={ayuda} /></span>
    </th>
  );
}

/** Caja «Matrícula {año} del establecimiento» para colegios que no participan del SAE (especiales, adultos, jardines VTF). */
export default function CuadroEstablecimiento({ d }: { d: CuadroEstablecimientoDatos }) {
  const t = d.totales;
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden" data-testid="cuadro-establecimiento">
      <div className="p-5 border-b border-gray-100 bg-gradient-to-r from-blue-900 to-indigo-900 text-white">
        <h3 className="font-bold text-lg flex items-center gap-2"><Building2 size={20} /> Matrícula {d.anio} del establecimiento</h3>
        <p className="text-blue-200 text-xs mt-0.5">Este establecimiento no participa del SAE: se cuenta toda su matrícula, en todos los niveles, contra la capacidad de sus cursos.</p>
      </div>
      <div className="p-5 space-y-4">
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          <Dato titulo="Matriculados" valor={t.matriculados} ayuda={AYUDA_MATRICULADOS} />
          <Dato titulo="Por confirmar" valor={t.por_confirmar} tono="text-amber-700" ayuda={AYUDA_POR_CONFIRMAR} />
          <Dato titulo="Pendientes de firma" valor={t.pendientes_firma} ayuda={AYUDA_PENDIENTES_FIRMA} />
          <Dato titulo="Capacidad total" valor={t.capacidad > 0 ? t.capacidad : 'Sin datos'} ayuda={AYUDA_CAPACIDAD} />
          <Dato titulo="Vacantes" valor={num(t.vacantes)} tono={t.vacantes !== null && t.vacantes < 0 ? 'text-red-700' : undefined} ayuda={AYUDA_VACANTES} />
        </div>
        <div className="border border-blue-200 bg-blue-50/40 rounded-lg p-3 max-w-xs">
          <p className="text-[11px] font-bold uppercase tracking-wide text-blue-900 flex items-center gap-1">% ocupación sobre capacidad<InfoTip titulo="% ocupación" texto={AYUDA_OCUPACION} /></p>
          <p className={`font-black tabular-nums ${t.pct_ocupacion === null ? 'text-lg text-gray-400' : 'text-3xl text-blue-950'}`}>{t.pct_ocupacion === null ? 'Sin datos' : `${t.pct_ocupacion}%`}</p>
        </div>
        {d.sin_datos.estructura && (
          <p role="status" className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
            Sin datos: el establecimiento aún no registra cursos con su capacidad en Oferta educativa para {d.anio}.
          </p>
        )}
        {d.cursos.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-[11px] uppercase tracking-wider text-gray-500 border-b">
                <tr>
                  <Th derecha={false} ayuda={AYUDA_CURSO}>Curso</Th>
                  <Th ayuda={AYUDA_CAPACIDAD}>Capacidad</Th>
                  <Th ayuda={AYUDA_MATRICULADOS}>Matriculados</Th>
                  <Th ayuda={AYUDA_POR_CONFIRMAR}>Por confirmar</Th>
                  <Th ayuda={AYUDA_VACANTES}>Vacantes</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {d.cursos.map((c) => (
                  <tr key={c.curso}>
                    <td className="py-2 pr-3 font-semibold text-gray-800">{c.curso}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{c.capacidad > 0 ? c.capacidad : 'Sin datos'}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{c.matriculados}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{c.por_confirmar}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{num(c.vacantes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-gray-500">No hay cursos ni matrículas de este año.</p>
        )}
      </div>
    </div>
  );
}