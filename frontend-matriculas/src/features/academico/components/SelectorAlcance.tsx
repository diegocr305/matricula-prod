import type { CursoAcademico } from '../hooks/useConfiguracionCalendario';
import { alcanceDesdeClave, claveAlcance, type AlcanceCodigos, type ModoAlcance } from '../../../config/alcanceCalendario';

type Props = {
  idBase: string;
  modo: ModoAlcance;
  valor: AlcanceCodigos;
  cursos: CursoAcademico[];
  anio: number;
  onModo: (m: ModoAlcance) => void;
  onValor: (a: AlcanceCodigos) => void;
};

const entradaClase = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white';

/** Elige a quién aplica: a todo el colegio o a un curso real del colegio y año (tabla `curso`). */
export default function SelectorAlcance({ idBase, modo, valor, cursos, anio, onModo, onValor }: Props) {
  return (
    <fieldset className="flex flex-col gap-2 md:col-span-2">
      <legend className="text-xs text-gray-500 mb-1">¿A quién se aplica?</legend>
      <div className="flex flex-wrap gap-4 text-sm text-gray-700">
        <label className="inline-flex items-center gap-2">
          <input type="radio" name={`${idBase}-alcance`} checked={modo === 'colegio'} onChange={() => { onModo('colegio'); onValor({ cod_tipo_ensenanza: null, cod_grado: null, letra: '' }); }} />
          Todo el colegio
        </label>
        <label className="inline-flex items-center gap-2">
          <input type="radio" name={`${idBase}-alcance`} checked={modo === 'curso'} onChange={() => onModo('curso')} />
          Un curso
        </label>
      </div>
      {modo === 'curso' && (
        <label className="text-xs text-gray-500 flex flex-col gap-1" htmlFor={`${idBase}-curso`}>
          Curso {anio}
          <select
            id={`${idBase}-curso`} className={entradaClase} value={claveAlcance(valor)}
            onChange={(e) => onValor(alcanceDesdeClave(e.target.value))}
          >
            <option value="">Seleccione un curso…</option>
            {cursos.map((c) => {
              const clave = claveAlcance({ cod_tipo_ensenanza: c.cod_tipo_ensenanza, cod_grado: c.cod_grado, letra: c.letra });
              return <option key={c.id_curso} value={clave}>{c.curso_etiqueta}</option>;
            })}
          </select>
          {cursos.length === 0 && <span className="text-amber-700">Este colegio no tiene cursos cargados para {anio}.</span>}
        </label>
      )}
    </fieldset>
  );
}
