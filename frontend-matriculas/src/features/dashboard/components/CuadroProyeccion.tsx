import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ListChecks, Loader2, Target } from 'lucide-react';
import { llamarApi } from '../../usuarios/api';
import { puedeVerNuevosSaePendientes, rolActual } from '../../../config/roles';
import InfoTip from '../../../components/InfoTip';
import CuadroEstablecimiento, { type CuadroEstablecimientoDatos } from './CuadroEstablecimiento';

export interface FilaProyeccion {
  nivel: string;
  capacidad: number;
  proyectados: number;
  matriculados: number;
  por_confirmar: number;
  pendientes_firma: number;
  nuevos_pendientes: number | null;
  vacantes: number | null;
  pct_avance: number | null;
  pct_ocupacion: number | null;
}

export interface CuadroProyeccionDatos {
  anio: number;
  id_establecimiento: number | null;
  totales: FilaProyeccion;
  por_nivel: FilaProyeccion[];
  sin_datos: { capacidad: boolean; estructura: boolean; lista_sae: boolean; proyectados: boolean };
  sae_estado: 'cargada' | 'no_aplica' | 'pendiente';
  colegios?: { con_datos: number; sin_lista_sae: number; sin_capacidad: number };
}

const ALCANCE = 'Solo parvularia, básica y media; no incluye educación especial ni adultos. Cuenta alumnos distintos por establecimiento.';
const AYUDA_PROYECTADOS = 'Alumnos que se esperan matricular: continuidad (pre-matrículas del año anterior) más los nuevos de la lista SAE que aún no tienen matrícula. No incluye a quienes el SAE marca como «se va».';
const AYUDA_MATRICULADOS = 'Matrícula vigente (activa o pendiente de retiro, sin fecha de retiro), más la firmada que espera pasar a activa. No incluye pre-matrículas por confirmar, pendientes de firma, «No renueva» ni anuladas. ' + ALCANCE;
const AYUDA_POR_CONFIRMAR = 'Pre-matrículas generadas desde el año anterior en estado «Por renovar» que el apoderado aún no confirma. No cuenta retiradas ni anuladas. ' + ALCANCE;
const AYUDA_NUEVOS_SAE = 'Alumnos «nuevo» de la lista SAE vigente del colegio que todavía no tienen matrícula del año. Sin lista SAE cargada se muestra «Sin datos».';
const AYUDA_PENDIENTES_FIRMA = 'Matrículas que esperan la firma del apoderado: renovaciones confirmadas y matrículas nuevas en «Pendiente Firma» que aún no están firmadas.';
const AYUDA_CAPACIDAD = 'Suma de la capacidad autorizada de los cursos de la estructura del año registrada en Oferta educativa (sin educación especial ni adultos).';
const AYUDA_VACANTES = 'Capacidad menos matriculados, solo en los cursos y colegios que tienen capacidad registrada. Negativo = sobre la capacidad.';
const AYUDA_AVANCE = 'Avance del proceso: matriculados dividido por proyectados. Dice cuánto de lo que se espera ya está matriculado.';
const AYUDA_OCUPACION = 'Ocupación de las salas: matriculados dividido por la capacidad autorizada. Solo cuenta cursos y colegios con capacidad registrada.';
const AYUDA_NIVEL = 'Cada fila agrupa los grados del nivel (parvularia, básica o media). Las columnas siguen las mismas definiciones que los cuadros de arriba.';
const pctTexto = (v: number | null) => (v === null ? 'Sin datos' : `${v}%`);
const numTexto = (v: number | null) => (v === null ? 'Sin datos' : v);

function Dato({ titulo, valor, ayuda, tono }: { titulo: string; valor: string | number; ayuda: string; tono?: string }) {
  const sinDatos = valor === 'Sin datos';
  return (
    <div className="bg-gray-50 border border-gray-200 rounded-lg px-3 py-2">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-500 flex items-center gap-1">{titulo}<InfoTip titulo={titulo} texto={ayuda} /></p>
      <p className={`font-black tabular-nums ${sinDatos ? 'text-base text-gray-400' : `text-2xl ${tono ?? 'text-blue-950'}`}`}>{valor}</p>
    </div>
  );
}

function Porcentaje({ titulo, valor, ayuda, sinDatosTexto }: { titulo: string; valor: number | null; ayuda: string; sinDatosTexto: string }) {
  return (
    <div className="border border-blue-200 bg-blue-50/40 rounded-lg p-3">
      <p className="text-[11px] font-bold uppercase tracking-wide text-blue-900 flex items-center gap-1">{titulo}<InfoTip titulo={titulo} texto={ayuda} /></p>
      <p className={`font-black tabular-nums ${valor === null ? 'text-lg text-gray-400' : 'text-3xl text-blue-950'}`}>{pctTexto(valor)}</p>
      {valor === null && <p className="text-xs text-gray-600 mt-1">{sinDatosTexto}</p>}
    </div>
  );
}

interface Props {
  colegio: string;
  anio: number;
  niveles: string[];
}

/** Cuadro «Proyección {año}» arriba del Panel de Control: lo esperado (continuidad + nuevos SAE) contra lo matriculado y la capacidad. */
export default function CuadroProyeccion({ colegio, anio, niveles }: Props) {
  const [d, setD] = useState<CuadroProyeccionDatos | CuadroEstablecimientoDatos | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const rol = rolActual();

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    const q = new URLSearchParams({ anio: String(anio) });
    if (colegio) q.append('establecimiento_id', colegio);
    if (niveles.length < 5) q.append('nivel', niveles.join(','));
    llamarApi<CuadroProyeccionDatos | CuadroEstablecimientoDatos>(`/dashboard/proyeccion?${q.toString()}`)
      .then((r) => { if (vigente) setD(r); })
      .catch((e: Error) => { if (vigente) { setD(null); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [colegio, anio, niveles]);

  const encabezado = (
    <div className="p-5 border-b border-gray-100 bg-gradient-to-r from-blue-900 to-indigo-900 text-white">
      <h3 className="font-bold text-lg flex items-center gap-2"><Target size={20} /> Proyección {anio}</h3>
      <p className="text-blue-200 text-xs mt-0.5">
        Lo que se espera matricular (continuidad + nuevos asignados por el SAE) contra lo ya matriculado y la capacidad de los cursos
      </p>
      <p className="text-blue-100 text-xs mt-1 font-semibold" data-testid="alcance-proyeccion">
        Alcance: solo parvularia, básica y media. No incluye educación especial ni educación de adultos, por eso estas cifras pueden ser menores que las tarjetas de más abajo.
      </p>
    </div>
  );

  if (cargando) {
    return (
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
        {encabezado}
        <div className="p-6 flex items-center text-sm text-gray-500"><Loader2 className="animate-spin mr-2" size={16} /> Calculando la proyección...</div>
      </div>
    );
  }
  if (error || !d) {
    return (
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
        {encabezado}
        <p role="status" className="p-6 text-sm text-gray-500">{error || 'La proyección no está disponible.'}</p>
      </div>
    );
  }

  if ('modo' in d) return <CuadroEstablecimiento d={d} />;
  const t = d.totales;
  const sd = d.sin_datos;
  const unColegio = d.id_establecimiento !== null && d.id_establecimiento !== undefined;
  const colegioDestino = unColegio ? String(d.id_establecimiento) : '';
  const sinCapacidadTexto = unColegio
    ? 'Sin datos: el colegio aún no registra la estructura de cursos con su capacidad (Proceso de matrícula).'
    : 'Sin datos: ningún colegio tiene capacidad registrada.';
  const sinProyectadosTexto = 'Sin datos: no hay alumnos proyectados para este filtro.';
  const verNuevos = unColegio && puedeVerNuevosSaePendientes(rol) && !sd.lista_sae && d.sae_estado === 'cargada';

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden" data-testid="cuadro-proyeccion">
      {encabezado}
      <div className="p-5 space-y-4">
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
          <Dato titulo="Proyectados" valor={t.proyectados} ayuda={AYUDA_PROYECTADOS} />
          <Dato titulo="Matriculados" valor={t.matriculados} ayuda={AYUDA_MATRICULADOS} />
          <Dato titulo="Por confirmar" valor={t.por_confirmar} tono="text-amber-700" ayuda={AYUDA_POR_CONFIRMAR} />
          <Dato titulo="Nuevos SAE sin matricular" valor={numTexto(t.nuevos_pendientes)} tono="text-indigo-700" ayuda={AYUDA_NUEVOS_SAE} />
          <Dato titulo="Pendientes de firma" valor={t.pendientes_firma} ayuda={AYUDA_PENDIENTES_FIRMA} />
          <Dato titulo="Capacidad total" valor={t.capacidad > 0 ? t.capacidad : 'Sin datos'} ayuda={AYUDA_CAPACIDAD} />
          <Dato titulo="Vacantes" valor={numTexto(t.vacantes)} tono={t.vacantes !== null && t.vacantes < 0 ? 'text-red-700' : undefined} ayuda={AYUDA_VACANTES} />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <Porcentaje titulo="% avance sobre proyectados" valor={t.pct_avance} ayuda={AYUDA_AVANCE} sinDatosTexto={sinProyectadosTexto} />
          <Porcentaje titulo="% ocupación sobre capacidad" valor={t.pct_ocupacion} ayuda={AYUDA_OCUPACION} sinDatosTexto={sinCapacidadTexto} />
        </div>
        <p className="text-xs text-gray-500">
          Los dos porcentajes miden cosas distintas: el <strong>avance</strong> dice cuánto falta para matricular a quienes se esperan;
          la <strong>ocupación</strong> dice cuán llenas están las salas. Un colegio puede tener poco avance y poca ocupación a la vez, o mucho avance con salas aún con vacantes.
        </p>

        {sd.lista_sae && (
          <p role="status" className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
            {unColegio
              ? 'Falta cargar la lista SAE del año: los nuevos asignados no se pueden contar (se muestra «Sin datos», no 0) y los proyectados incluyen solo la continuidad.'
              : 'Ningún colegio con datos tiene lista SAE cargada: los nuevos no se pueden contar.'}
          </p>
        )}
        {d.sae_estado === 'no_aplica' && (
          <p className="text-xs text-gray-500">Este colegio no participa del SAE: los proyectados corresponden a la continuidad.</p>
        )}
        {d.colegios && (
          <p className="text-xs text-gray-500">
            {d.colegios.con_datos} establecimientos con estructura o matrícula
            {d.colegios.sin_lista_sae > 0 && ` · ${d.colegios.sin_lista_sae} sin lista SAE (sus nuevos no se cuentan)`}
            {d.colegios.sin_capacidad > 0 && ` · ${d.colegios.sin_capacidad} sin capacidad registrada (no entran en la ocupación ni en las vacantes)`}.
          </p>
        )}

        {verNuevos && (
          <Link
            to={`/sae?anio=${d.anio}&colegio=${colegioDestino}&lista=nuevos_pendientes`}
            className="inline-flex items-center gap-2 rounded-lg bg-[#006BB9] px-4 py-2 text-sm font-semibold text-white hover:bg-[#25306B]"
          >
            <ListChecks size={16} aria-hidden="true" /> Ver nuevos SAE pendientes
          </Link>
        )}

        {d.por_nivel.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-[11px] uppercase tracking-wider text-gray-500 border-b">
                <tr>
                  <th className="py-2 pr-3 font-medium"><span className="inline-flex items-center gap-1">Nivel<InfoTip titulo="Nivel" texto={AYUDA_NIVEL} /></span></th>
                  <th className="py-2 pr-3 font-medium text-right"><span className="inline-flex items-center justify-end gap-1">Capacidad<InfoTip titulo="Capacidad" texto={AYUDA_CAPACIDAD} /></span></th>
                  <th className="py-2 pr-3 font-medium text-right"><span className="inline-flex items-center justify-end gap-1">Proyectados<InfoTip titulo="Proyectados" texto={AYUDA_PROYECTADOS} /></span></th>
                  <th className="py-2 pr-3 font-medium text-right"><span className="inline-flex items-center justify-end gap-1">Matriculados<InfoTip titulo="Matriculados" texto={AYUDA_MATRICULADOS} /></span></th>
                  <th className="py-2 pr-3 font-medium text-right"><span className="inline-flex items-center justify-end gap-1">Por confirmar<InfoTip titulo="Por confirmar" texto={AYUDA_POR_CONFIRMAR} /></span></th>
                  <th className="py-2 pr-3 font-medium text-right"><span className="inline-flex items-center justify-end gap-1">Nuevos SAE pendientes<InfoTip titulo="Nuevos SAE pendientes" texto={AYUDA_NUEVOS_SAE} /></span></th>
                  <th className="py-2 pr-3 font-medium text-right"><span className="inline-flex items-center justify-end gap-1">Vacantes<InfoTip titulo="Vacantes" texto={AYUDA_VACANTES} /></span></th>
                  <th className="py-2 pr-3 font-medium text-right"><span className="inline-flex items-center justify-end gap-1">% avance<InfoTip titulo="% avance" texto={AYUDA_AVANCE} /></span></th>
                  <th className="py-2 font-medium text-right"><span className="inline-flex items-center justify-end gap-1">% ocupación<InfoTip titulo="% ocupación" texto={AYUDA_OCUPACION} /></span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {d.por_nivel.map((n) => (
                  <tr key={n.nivel}>
                    <td className="py-2 pr-3 font-semibold text-gray-800">{n.nivel}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{n.capacidad > 0 ? n.capacidad : 'Sin datos'}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{n.proyectados}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{n.matriculados}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{n.por_confirmar}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{numTexto(n.nuevos_pendientes)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{numTexto(n.vacantes)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{pctTexto(n.pct_avance)}</td>
                    <td className="py-2 text-right tabular-nums">{pctTexto(n.pct_ocupacion)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-gray-500">No hay cursos ni matrículas de este año para el filtro elegido.</p>
        )}
      </div>
    </div>
  );
}
