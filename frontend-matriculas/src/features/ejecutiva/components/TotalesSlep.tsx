import InfoTip from '../../../components/InfoTip';
import type { GrupoTotales, TotalesPorGrupo } from '../hooks/useVistaEjecutiva';

const num = (n: number) => n.toLocaleString('es-CL');

function Cifra({ etiqueta, valor, ayuda }: { etiqueta: string; valor: string; ayuda: string }) {
  return (
    <div>
      <p className="text-xs font-medium text-gray-500 flex items-center gap-1">{etiqueta}<InfoTip titulo={etiqueta} texto={ayuda} /></p>
      <p className="text-2xl font-extrabold text-blue-900 tabular-nums">{valor}</p>
    </div>
  );
}

function Bloque({ titulo, ayuda, g, destacado }: { titulo: string; ayuda: string; g: GrupoTotales; destacado?: boolean }) {
  return (
    <section className={`rounded-xl border p-4 shadow-sm ${destacado ? 'bg-blue-50 border-blue-300' : 'bg-white border-gray-200'}`}>
      <h3 className="text-sm font-bold text-blue-900 flex items-center gap-1">
        {titulo}<InfoTip titulo={titulo} texto={ayuda} />
      </h3>
      <p className="text-xs text-gray-500 mb-3">{g.colegios_total} establecimientos</p>
      <div className="grid grid-cols-3 gap-3">
        <Cifra etiqueta="Proyectados" valor={num(g.proyectados)}
          ayuda="Alumnos esperados: continuidad desde el año anterior más nuevos del SAE que aún no se matriculan." />
        <Cifra etiqueta="Matriculados" valor={num(g.matriculados)}
          ayuda="Matrícula vigente del año, la misma cifra del cuadro Proyección del Panel de Control." />
        <Cifra etiqueta="Por confirmar" valor={num(g.por_confirmar)}
          ayuda="Pre-matrículas que el apoderado aún no confirma. Se cuenta una vez por alumno y colegio." />
      </div>
      <p className="text-xs text-gray-600 mt-3">
        Avance: <b>{g.pct_avance === null ? 'sin datos' : `${g.pct_avance}%`}</b> (matriculados sobre proyectados)
      </p>
    </section>
  );
}

/** Totales en tres niveles: colegios con proceso SAE, jardines VTF y escuela especial, y total SLEP (= Panel de Control). */
export default function TotalesSlep({ t }: { t: TotalesPorGrupo }) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
      <Bloque titulo="Colegios con proceso de matrícula (SAE)" g={t.sae}
        ayuda="Establecimientos que deben cumplir el proceso anual de matrícula con lista SAE. Es la cifra que sigue el semáforo de avance." />
      <Bloque titulo="Jardines VTF y escuela especial" g={t.no_requiere}
        ayuda="Establecimientos que no requieren el proceso (estado «No requiere»): jardines VTF y escuela especial. Sus alumnos también cuentan en el total del SLEP." />
      <Bloque titulo="Total SLEP" g={t.total_slep} destacado
        ayuda="Suma de los dos grupos anteriores, con todos los establecimientos. Es igual al bloque Proyección del Panel de Control para el mismo año." />
    </div>
  );
}