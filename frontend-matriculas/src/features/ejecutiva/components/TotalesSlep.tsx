import InfoTip from '../../../components/InfoTip';
import type { GrupoTotales, SubgrupoTotales, TotalesPorGrupo } from '../hooks/useVistaEjecutiva';

const num = (n: number) => n.toLocaleString('es-CL');

function Cifra({ etiqueta, valor, ayuda }: { etiqueta: string; valor: string; ayuda: string }) {
  return (
    <div>
      <p className="text-xs font-medium text-gray-500 flex items-center gap-1">{etiqueta}<InfoTip titulo={etiqueta} texto={ayuda} /></p>
      <p className="text-2xl font-extrabold text-blue-900 tabular-nums">{valor}</p>
    </div>
  );
}

function Bloque({ titulo, ayuda, g, destacado, todosLosNiveles }: {
  titulo: string; ayuda: string; g: GrupoTotales; destacado?: boolean; todosLosNiveles?: boolean;
}) {
  const ayudaMatriculados = todosLosNiveles
    ? 'Matrícula vigente del año en TODOS los niveles del establecimiento (incluye educación especial y adultos).'
    : 'Matrícula vigente del año en parvularia, básica y media, la misma cifra del cuadro Proyección del Panel de Control.';
  const ayudaProyectados = todosLosNiveles
    ? 'Alumnos esperados: continuidad y nuevos de parvularia, básica y media, más lo ya matriculado en niveles sin proyección (educación especial y adultos), que se cuenta como proyectado.'
    : 'Alumnos esperados: continuidad desde el año anterior más nuevos del SAE que aún no se matriculan.';
  return (
    <section className={`rounded-xl border p-4 shadow-sm ${destacado ? 'bg-blue-50 border-blue-300' : 'bg-white border-gray-200'}`}>
      <h3 className="text-sm font-bold text-blue-900 flex items-center gap-1">
        {titulo}<InfoTip titulo={titulo} texto={ayuda} />
      </h3>
      <p className="text-xs text-gray-500 mb-3">{g.colegios_total} establecimientos</p>
      <div className="grid grid-cols-3 gap-3">
        <Cifra etiqueta="Proyectados" valor={num(g.proyectados)} ayuda={ayudaProyectados} />
        <Cifra etiqueta="Matriculados" valor={num(g.matriculados)} ayuda={ayudaMatriculados} />
        <Cifra etiqueta="Por confirmar" valor={num(g.por_confirmar)}
          ayuda="Pre-matrículas que el apoderado aún no confirma. Se cuenta una vez por alumno y colegio." />
      </div>
      <p className="text-xs text-gray-600 mt-3">
        Avance: <b>{g.pct_avance === null ? 'sin datos' : `${g.pct_avance}%`}</b> (matriculados sobre proyectados)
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

/** Totales: colegios con proceso SAE, sub-grupos sin proceso (jardines VTF, educación especial, adultos) y total SLEP. */
export default function TotalesSlep({ t }: { t: TotalesPorGrupo }) {
  const subgrupos: SubgrupoTotales[] = t.subgrupos ?? [];
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(18rem,1fr))] gap-3">
      <Bloque titulo="Colegios con proceso de matrícula (SAE)" g={t.sae}
        ayuda="Establecimientos que deben cumplir el proceso anual de matrícula con lista SAE. Cuenta parvularia, básica y media. Es la cifra que sigue el semáforo de avance." />
      {subgrupos.map((s) => (
        <Bloque key={s.clave} titulo={s.titulo} g={s} todosLosNiveles
          ayuda={`${AYUDA_SUBGRUPO[s.clave] ?? ''} Sus alumnos también cuentan en el total del SLEP.`} />
      ))}
      <Bloque titulo="Total SLEP" g={t.total_slep} destacado
        ayuda={`Suma del grupo SAE (parvularia, básica y media) y de los grupos sin proceso SAE, estos con todos sus niveles. ${textoPanel(t)}`} />
    </div>
  );
}
