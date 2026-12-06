import AyudaTermino from '../../components/AyudaTermino';
import { useEffect, useState } from 'react';
import { Table2, FileSpreadsheet, FileText, ShieldCheck } from 'lucide-react';
import { useGrillaAsistencia } from './hooks/useGrillaAsistencia';
import { useCursosPermitidos, useDescarga } from './hooks/useCursosPermitidos';

const MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'];
const entrada = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white disabled:bg-gray-100';
const COLOR: Record<string, string> = {
  P: 'bg-green-100 text-green-800',
  A: 'bg-red-200 text-red-900 font-semibold',
  NL: 'bg-gray-100 text-gray-400',
  NM: 'bg-gray-300 text-gray-500',
  SA: 'bg-yellow-100 text-yellow-800',
};

export default function GrillaAsistencia() {
  const hoy = new Date();
  const [anio, setAnio] = useState(hoy.getFullYear() < 2027 ? 2027 : hoy.getFullYear());
  const [mes, setMes] = useState(hoy.getMonth() + 1);
  const { cursos, cargando: cargandoCursos, error: errorCursos, colegioSeleccionado } = useCursosPermitidos(anio);
  const [idCurso, setIdCurso] = useState<number | null>(null);
  const { grilla, cargando, error } = useGrillaAsistencia(idCurso, anio, mes);
  const { descargar, error: errorDescarga } = useDescarga();

  useEffect(() => {
    if (cursos.length && !cursos.some((c) => c.id_curso === idCurso)) setIdCurso(cursos[0].id_curso);
    if (!cursos.length) setIdCurso(null);
  }, [cursos, idCurso]);

  const exportar = (formato: 'xlsx' | 'csv') => {
    if (!idCurso) return;
    const p = new URLSearchParams({ curso_id: String(idCurso), anio: String(anio), mes: String(mes), formato });
    if (colegioSeleccionado) p.append('establecimiento_id', colegioSeleccionado);
    descargar(`/academico/asistencia/grilla/exportar?${p.toString()}`, `Asistencia_${anio}_${mes}.${formato}`);
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center gap-3">
        <Table2 className="w-7 h-7 text-blue-900" />
        <div>
          <h1 className="text-2xl font-bold text-blue-900 inline-flex items-center gap-2">Grilla mensual de asistencia <AyudaTermino termino="asistencia_estados" /> <AyudaTermino termino="dia_no_lectivo" /></h1>
          <p className="text-sm text-gray-500">Formato SIGE: alumnos por días. El porcentaje usa los días trabajados en que el alumno estuvo matriculado.</p>
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-4 bg-white rounded-xl border border-gray-200 p-4">
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Curso
          <select className={entrada} value={idCurso ?? ''} disabled={cargandoCursos || !cursos.length}
            onChange={(e) => setIdCurso(Number(e.target.value))}>
            {cursos.map((c) => <option key={c.id_curso} value={c.id_curso}>{c.curso_etiqueta}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Año
          <select className={entrada} value={anio} onChange={(e) => setAnio(Number(e.target.value))}>
            {[2026, 2027, 2028].map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        <label className="text-sm text-gray-600 flex flex-col gap-1">
          Mes
          <select className={entrada} value={mes} onChange={(e) => setMes(Number(e.target.value))}>
            {MESES.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
          </select>
        </label>
        <div className="flex gap-2 ml-auto">
          <button type="button" disabled={!grilla} onClick={() => exportar('xlsx')}
            className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50 flex items-center gap-2 disabled:opacity-50">
            <FileSpreadsheet className="w-4 h-4" /> Excel
          </button>
          <button type="button" disabled={!grilla} onClick={() => exportar('csv')}
            className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50 flex items-center gap-2 disabled:opacity-50">
            <FileText className="w-4 h-4" /> CSV
          </button>
        </div>
      </div>

      {(errorCursos || error || errorDescarga) && (
        <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-4 py-3">{errorCursos || error || errorDescarga}</div>
      )}
      {cargando && <p className="text-sm text-gray-500">Cargando…</p>}

      {grilla && (
        <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
          <div className="px-4 py-3 text-sm text-gray-600 border-b border-gray-100">
            {grilla.curso} · {grilla.mes_nombre} {grilla.anio} · <strong>{grilla.dias_trabajados_mes}</strong> días trabajados en el mes
            <span className="ml-4 text-xs text-gray-500">
              P presente · A ausente · NL no lectivo · NM no matriculado · SA sin asistencia · escudo = día firmado · prov. = firma provisoria, pendiente de ratificar · s/f = tomado sin firmar
            </span>
          </div>
          <table className="text-xs border-collapse min-w-full">
            <thead>
              <tr className="bg-blue-900 text-white">
                <th className="px-2 py-2 text-left sticky left-0 bg-blue-900">N°</th>
                <th className="px-2 py-2 text-left sticky left-6 bg-blue-900 min-w-[14rem]">Alumno</th>
                {grilla.dias.map((d) => (
                  <th key={d.dia} className={`px-1 py-2 w-7 text-center ${d.lectivo && !d.tomado ? '' : 'font-normal'}`}>
                    <div>{d.dia}</div>
                    <div className="opacity-70 font-normal">{d.dia_semana}</div>
                    {d.lectivo && d.tomado && (grilla.firmas?.[d.fecha]?.provisoria ? (
                      <div className="text-[9px] leading-none font-normal text-amber-200" title="Firma provisoria: pendiente de ratificar con un código de Mineduc" aria-label="Firma provisoria pendiente de ratificar">prov.</div>
                    ) : grilla.firmas?.[d.fecha] ? (
                      <div title={`Firmado por ${grilla.firmas[d.fecha].firmante ?? 'docente'}`} aria-label={`Firmado por ${grilla.firmas[d.fecha].firmante ?? 'docente'}`}>
                        <ShieldCheck className="w-3 h-3 mx-auto text-green-300" />
                      </div>
                    ) : (
                      <div className="text-[9px] leading-none font-normal text-yellow-200" title="Asistencia tomada sin firmar">s/f</div>
                    ))}
                  </th>
                ))}
                <th className="px-2 py-2 text-center">Días trab.</th>
                <th className="px-2 py-2 text-center">Asist.</th>
                <th className="px-2 py-2 text-center">%</th>
              </tr>
            </thead>
            <tbody>
              {grilla.alumnos.map((a, i) => (
                <tr key={a.id_estudiante} className="border-t border-gray-100">
                  <td className="px-2 py-1 sticky left-0 bg-white text-gray-400">{i + 1}</td>
                  <td className="px-2 py-1 sticky left-6 bg-white whitespace-nowrap">
                    <span className="font-medium text-gray-800">{a.nombre}</span>
                    <span className="ml-2 text-gray-400">{a.run}</span>
                  </td>
                  {a.celdas.map((c, k) => (
                    <td key={k} className={`text-center w-7 py-1 ${COLOR[c] ?? ''}`}>{c === 'NL' || c === 'NM' ? '' : c}</td>
                  ))}
                  <td className="px-2 text-center tabular-nums">{a.dias_trabajados}</td>
                  <td className="px-2 text-center tabular-nums">{a.presentes}</td>
                  <td className={`px-2 text-center tabular-nums font-semibold ${a.porcentaje !== null && a.porcentaje < 85 ? 'text-red-700' : 'text-gray-800'}`}>
                    {a.porcentaje === null ? '—' : `${a.porcentaje.toFixed(1)}%`}
                  </td>
                </tr>
              ))}
              {!grilla.alumnos.length && (
                <tr><td colSpan={grilla.dias.length + 5} className="px-4 py-4 text-gray-500">El curso no tiene alumnos matriculados en el mes.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}