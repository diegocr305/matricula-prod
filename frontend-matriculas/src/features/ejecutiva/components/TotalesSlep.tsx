import InfoTip from '../../../components/InfoTip';
import type { GrupoTotales, PuntoCurva, TotalesPorGrupo } from '../hooks/useVistaEjecutiva';

const num = (n: number) => n.toLocaleString('es-CL');
const sinDatos = (g: GrupoTotales) => g.proyectados === 0 && g.matriculados === 0 && g.por_confirmar === 0;
const fechaLarga = (iso: string) => iso.slice(0, 10).split('-').reverse().join('-');

/** Semaforo del avance: verde desde 70%, amarillo desde 40%, rojo bajo 40%. */
const COLOR_AVANCE = (pct: number | null) =>
  pct === null ? { barra: 'bg-gray-300', texto: 'text-gray-500' }
    : pct >= 70 ? { barra: 'bg-green-600', texto: 'text-green-700' }
      : pct >= 40 ? { barra: 'bg-yellow-400', texto: 'text-yellow-700' }
        : { barra: 'bg-red-600', texto: 'text-red-700' };

function Barra({ pct, alto = 'h-2' }: { pct: number | null; alto?: string }) {
  const ancho = pct === null ? 0 : Math.max(0, Math.min(100, pct));
  return (
    <div className={`w-full ${alto} rounded-full bg-gray-200 overflow-hidden`} aria-hidden="true">
      <div className={`h-full ${COLOR_AVANCE(pct).barra}`} style={{ width: `${ancho}%` }} />
    </div>
  );
}

/** Variacion de matriculados en la curva entre el ultimo punto y el mas cercano a 7 dias antes. Null si no hay datos suficientes. */
function variacionSemanal(curva: PuntoCurva[]): number | null {
  if (curva.length < 2) return null;
  const ultimo = curva[curva.length - 1];
  const t = new Date(ultimo.fecha).getTime();
  if (Number.isNaN(t)) return null;
  const previos = curva.slice(0, -1).filter((p) => t - new Date(p.fecha).getTime() >= 6 * 86400000);
  if (previos.length === 0) return null;
  return ultimo.matriculados - previos[previos.length - 1].matriculados;
}

function Hero({ g, curva }: { g: GrupoTotales; curva: PuntoCurva[] }) {
  const corte = curva.length > 0 ? fechaLarga(curva[curva.length - 1].fecha) : null;
  const variacion = variacionSemanal(curva);
  return (
    <section className="rounded-xl border border-blue-300 bg-blue-50 p-4 shadow-sm" aria-label="Total SLEP">
      <p className="text-xs font-semibold uppercase tracking-wide text-blue-900">Total SLEP</p>
      <p className="mt-1 text-3xl font-extrabold text-blue-900 tabular-nums">
        {num(g.matriculados)} <span className="text-lg font-semibold text-gray-600">de {num(g.proyectados)} matriculados</span>
      </p>
      <div className="mt-3 flex items-center gap-3">
        <div className="flex-1"><Barra pct={g.pct_avance} alto="h-3" /></div>
        <p className={`text-xl font-bold tabular-nums ${COLOR_AVANCE(g.pct_avance).texto}`}>{g.pct_avance === null ? 'sin datos' : `${g.pct_avance}%`}</p>
      </div>
      <p className="mt-2 flex flex-wrap gap-x-4 text-xs text-gray-600">
        {corte && <span>Fecha de corte: <b>{corte}</b></span>}
        {variacion !== null && (
          <span>Variación semanal: <b>{variacion > 0 ? '+' : ''}{num(variacion)}</b> matriculados</span>
        )}
      </p>
    </section>
  );
}

const AYUDA_SUBGRUPO: Record<string, string> = {
  vtf: 'Jardines VTF: establecimientos que imparten solo educación parvularia. No deben cumplir el proceso con lista SAE.',
  especial: 'Escuelas de educación especial: más de la mitad de su matrícula está en los tipos 212 a 218. Se cuentan todos sus niveles.',
  adultos: 'Educación de adultos: más de la mitad de su matrícula está en los tipos de adultos (165, 167, 363, 463, 563, 663). Se cuentan todos sus niveles.',
  otros: 'Establecimientos sin proceso SAE que no calzan con jardín VTF, educación especial ni adultos.',
};

function textoPanel(t: TotalesPorGrupo): string {
  const p = t.equivalente_panel;
  if (!p || (p.proyectados === t.total_slep.proyectados && p.matriculados === t.total_slep.matriculados)) {
    return 'Es igual al bloque Proyección del Panel de Control para el mismo año.';
  }
  return `El cuadro Proyección del Panel de Control no incluye educación especial ni adultos: muestra ${num(p.proyectados)} proyectados y ${num(p.matriculados)} matriculados.`;
}

const AYUDA_SAE = 'Establecimientos que deben cumplir el proceso anual de matrícula con lista SAE. Cuenta parvularia, básica y media. Es la cifra que sigue el semáforo de avance.';
const AYUDA_PROYECTADOS_SAE = 'Alumnos esperados: continuidad desde el año anterior más nuevos del SAE que aún no se matriculan. En grupos sin SAE incluye lo ya matriculado en niveles sin proyección.';
const AYUDA_MATRICULADOS = 'Matrícula vigente del año. En el grupo SAE cuenta parvularia, básica y media; en los grupos sin SAE, todos sus niveles.';
const AYUDA_POR_CONFIRMAR = 'Pre-matrículas que el apoderado aún no confirma. Se cuenta una vez por alumno y colegio.';

function Fila({ titulo, ayuda, g, total }: { titulo: string; ayuda: string; g: GrupoTotales; total?: boolean }) {
  const vacio = sinDatos(g);
  const base = total ? 'font-bold bg-blue-50 border-t-2 border-blue-900' : 'border-b border-gray-100';
  return (
    <tr className={`${base} ${vacio ? 'text-gray-400' : 'text-gray-800'}`}>
      <th scope="row" className="py-2 pr-3 text-left font-semibold whitespace-nowrap">
        <span className="inline-flex items-center gap-1">{titulo}<InfoTip titulo={titulo} texto={ayuda} /></span>
      </th>
      <td className="py-2 px-3 text-right tabular-nums">{num(g.colegios_total)}</td>
      <td className="py-2 px-3 text-right tabular-nums">{num(g.proyectados)}</td>
      <td className="py-2 px-3 text-right tabular-nums">{num(g.matriculados)}</td>
      <td className="py-2 px-3 text-right tabular-nums">{num(g.por_confirmar)}</td>
      <td className="py-2 pl-3 min-w-[9rem]">
        {vacio || g.pct_avance === null ? (
          <span className="text-xs italic">sin datos</span>
        ) : (
          <div className="flex items-center gap-2">
            <div className="flex-1"><Barra pct={g.pct_avance} /></div>
            <span className={`w-12 text-right tabular-nums ${COLOR_AVANCE(g.pct_avance).texto}`}>{g.pct_avance}%</span>
          </div>
        )}
      </td>
    </tr>
  );
}

function Cabecera({ texto, ayuda, derecha }: { texto: string; ayuda?: string; derecha?: boolean }) {
  return (
    <th scope="col" className={`py-2 ${derecha ? 'px-3 text-right' : 'pr-3 text-left'} font-medium whitespace-nowrap`}>
      <span className="inline-flex items-center gap-1">{texto}{ayuda && <InfoTip titulo={texto} texto={ayuda} />}</span>
    </th>
  );
}

/** Resumen del SLEP: cifra principal y una tabla con una fila por grupo (sin juntar grupos) y el Total SLEP al final. */
export default function TotalesSlep({ t, curva }: { t: TotalesPorGrupo; curva: PuntoCurva[] }) {
  const subgrupos = t.subgrupos ?? [];
  return (
    <div className="space-y-3">
      <Hero g={t.total_slep} curva={curva} />
      <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
        <h2 className="font-bold text-blue-900 mb-2">Avance por grupo</h2>
        <div className="overflow-x-auto md:overflow-visible">
          <table className="w-full text-sm">
            <thead className="text-gray-500 border-b border-gray-300">
              <tr>
                <Cabecera texto="Grupo" />
                <Cabecera texto="Establecimientos" derecha />
                <Cabecera texto="Proyectados" ayuda={AYUDA_PROYECTADOS_SAE} derecha />
                <Cabecera texto="Matriculados" ayuda={AYUDA_MATRICULADOS} derecha />
                <Cabecera texto="Por confirmar" ayuda={AYUDA_POR_CONFIRMAR} derecha />
                <th scope="col" className="py-2 pl-3 text-left font-medium">Avance</th>
              </tr>
            </thead>
            <tbody>
              <Fila titulo="Colegios con proceso SAE" ayuda={AYUDA_SAE} g={t.sae} />
              {subgrupos.map((s) => (
                <Fila key={s.clave} titulo={s.titulo}
                  ayuda={`${AYUDA_SUBGRUPO[s.clave] ?? ''} Sus alumnos también cuentan en el total del SLEP.`} g={s} />
              ))}
              <Fila titulo="Total SLEP" total g={t.total_slep}
                ayuda={`Suma del grupo SAE (parvularia, básica y media) y de los grupos sin proceso SAE, estos con todos sus niveles. ${textoPanel(t)}`} />
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
