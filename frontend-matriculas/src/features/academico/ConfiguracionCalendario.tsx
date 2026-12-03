import { useEffect, useMemo, useState } from 'react';
import { CalendarDays, Save, Trash2, Plus } from 'lucide-react';
import { puedeConfigurarCalendario, rolActual } from '../../config/roles';
import SuspensionesClases from './components/SuspensionesClases';
import {
  useConfiguracionCalendario,
  type CursoAcademico,
  type NuevaModificacion,
  type RegimenColegio,
} from './hooks/useConfiguracionCalendario';

const MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'];
const JORNADAS: { valor: number; texto: string }[] = [
  { valor: 1, texto: 'Mañana' }, { valor: 2, texto: 'Tarde' }, { valor: 3, texto: 'Mañana y tarde' }, { valor: 4, texto: 'Vespertina' },
];
const MODIFICACION_VACIA: NuevaModificacion = {
  fecha: '', trabajado: false, cod_tipo_ensenanza: null, cod_grado: null, letra: '', motivo: '', rex_numero: '', rex_fecha: '',
};
const fechaCorta = (iso: string) => {
  const [a, m, d] = iso.split('-');
  return `${d}-${m}-${a}`;
};
const entradaClase = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white disabled:bg-gray-100 disabled:text-gray-500';

export default function ConfiguracionCalendario() {
  const h = useConfiguracionCalendario();
  const puedeEditar = puedeConfigurarCalendario(rolActual());
  const [mensaje, setMensaje] = useState<{ tipo: 'ok' | 'error'; texto: string } | null>(null);
  const [regimen, setRegimen] = useState<RegimenColegio | null>(null);
  const [rex, setRex] = useState('');
  const [nueva, setNueva] = useState<NuevaModificacion>(MODIFICACION_VACIA);

  useEffect(() => {
    if (h.calendario) {
      setRegimen(h.calendario.regimen);
      setRex(h.calendario.regimen.rex_numero ?? '');
    }
  }, [h.calendario]);

  const ejecutar = async (accion: () => Promise<void>, exito: string) => {
    setMensaje(null);
    try {
      await accion();
      setMensaje({ tipo: 'ok', texto: exito });
    } catch (e: any) {
      setMensaje({ tipo: 'error', texto: e.message });
    }
  };

  const noLectivosPorMes = useMemo(() => {
    const porMes: Record<number, { fecha: string; texto: string; lectivo: boolean }[]> = {};
    for (const d of h.calendario?.dias_no_lectivos_o_especiales ?? []) {
      const dia = new Date(`${d.fecha}T12:00:00`);
      const finDeSemana = dia.getDay() === 0 || dia.getDay() === 6;
      // Los fines de semana y los días fuera del período de clases no se listan: ya se ven en el resumen.
      if (d.tipo === 'fin_de_semana' || d.tipo === 'fuera_de_periodo' || (finDeSemana && !d.lectivo)) continue;
      (porMes[dia.getMonth()] ??= []).push({
        fecha: d.fecha, lectivo: d.lectivo, texto: `${d.etiqueta}${d.descripcion ? ` · ${d.descripcion}` : ''}`,
      });
    }
    return porMes;
  }, [h.calendario]);

  const selectorAnio = (
    <label className="text-sm text-gray-600 flex items-center gap-2">
      Año
      <select className={entradaClase} value={h.anio} onChange={(e) => h.setAnio(Number(e.target.value))}>
        {[2026, 2027, 2028].map((a) => <option key={a} value={a}>{a}</option>)}
      </select>
    </label>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <CalendarDays className="w-7 h-7 text-blue-900" />
          <div>
            <h1 className="text-2xl font-bold text-blue-900">Calendario y cursos del colegio</h1>
            <p className="text-sm text-gray-500">
              Régimen, jornada escolar completa y días trabajados. Los días no lectivos bloquean la toma de asistencia.
            </p>
          </div>
        </div>
        {selectorAnio}
      </div>

      {mensaje && (
        <div className={`rounded-lg border px-4 py-3 text-sm ${mensaje.tipo === 'ok' ? 'bg-green-50 border-green-200 text-green-800' : 'bg-red-50 border-red-200 text-red-700'}`}>
          {mensaje.texto}
        </div>
      )}

      {h.cargando && <p className="text-gray-500 text-sm">Cargando…</p>}
      {!h.cargando && h.error && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-5 text-amber-800 text-sm">
          {!h.colegioSeleccionado && /establecimiento/i.test(h.error)
            ? 'Seleccione un establecimiento en el menú superior para ver su calendario.'
            : h.error}
        </div>
      )}

      {h.calendario && regimen && (
        <>
          <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-4">
            <h2 className="font-bold text-gray-800">Régimen del colegio {h.anio}</h2>
            {!regimen.configurado && (
              <p className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                Este colegio aún no tiene régimen definido. Se muestra el valor por defecto (semestral, con JEC).
              </p>
            )}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <label className="text-sm text-gray-600 flex flex-col gap-1">
                Régimen
                <select
                  className={entradaClase} disabled={!puedeEditar} value={regimen.regimen}
                  onChange={(e) => setRegimen({ ...regimen, regimen: e.target.value as RegimenColegio['regimen'] })}
                >
                  <option value="semestral">Semestral</option>
                  <option value="trimestral">Trimestral</option>
                </select>
              </label>
              <label className="text-sm text-gray-600 flex flex-col gap-1">
                N° de REX (si tiene calendario propio)
                <input className={entradaClase} disabled={!puedeEditar} value={rex} maxLength={40} onChange={(e) => setRex(e.target.value)} />
              </label>
              <div className="flex flex-col gap-2 text-sm text-gray-700 justify-end">
                <label className="flex items-center gap-2">
                  <input type="checkbox" disabled={!puedeEditar} checked={regimen.con_jec} onChange={(e) => setRegimen({ ...regimen, con_jec: e.target.checked })} />
                  Jornada Escolar Completa (fin de clases 3 dic)
                </label>
                <label className="flex items-center gap-2">
                  <input type="checkbox" disabled={!puedeEditar} checked={regimen.epja} onChange={(e) => setRegimen({ ...regimen, epja: e.target.checked })} />
                  Educación de Personas Jóvenes y Adultas (fin de clases 19 nov)
                </label>
                {regimen.regimen === 'trimestral' && (
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox" disabled={!puedeEditar} checked={regimen.receso_invierno_trimestral}
                      onChange={(e) => setRegimen({ ...regimen, receso_invierno_trimestral: e.target.checked })}
                    />
                    Optó por recesos trimestrales (sin vacaciones de invierno)
                  </label>
                )}
              </div>
            </div>
            {puedeEditar ? (
              <button
                className="inline-flex items-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800"
                onClick={() => ejecutar(() => h.guardarRegimen({ ...regimen, rex_numero: rex }), 'Régimen guardado.')}
              >
                <Save className="w-4 h-4" /> Guardar régimen
              </button>
            ) : (
              <p className="text-xs text-gray-500">Solo Director/a y TI pueden modificar el régimen. Usted lo ve en modo lectura.</p>
            )}
          </section>

          <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5">
            <h2 className="font-bold text-gray-800 mb-1">Días trabajados por mes</h2>
            <p className="text-sm text-gray-500 mb-3">
              Total del año: <strong>{h.calendario.dias_trabajados_total}</strong> días
              {h.calendario.inicio_clases && <> · inicio de clases {fechaCorta(h.calendario.inicio_clases)}</>}
            </p>
            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
              {MESES.map((nombre, i) => {
                const lista = noLectivosPorMes[i] ?? [];
                return (
                  <div key={nombre} className="border border-gray-200 rounded-lg p-3">
                    <p className="text-xs uppercase text-gray-500">{nombre}</p>
                    <p className="text-2xl font-bold text-blue-900">{h.calendario!.dias_trabajados_por_mes[String(i + 1)] ?? 0}</p>
                    <ul className="mt-1 space-y-0.5">
                      {lista.map((d) => (
                        <li key={d.fecha} className={`text-[11px] leading-tight ${d.lectivo ? 'text-green-700' : 'text-gray-500'}`} title={d.texto}>
                          {d.fecha.slice(8)} · {d.texto.split(' · ')[0]}
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-4">
            <h2 className="font-bold text-gray-800">Modificaciones autorizadas por REX u oficio</h2>
            <p className="text-sm text-gray-500">
              Un día trabajado o no trabajado distinto del calendario regional solo se registra con el número de la REX que lo autoriza
              (SIGE: «Rectificación de días trabajados»). Deje tipo de enseñanza, grado y letra vacíos para aplicarlo a todo el colegio.
            </p>
            {h.calendario.modificaciones.length === 0 ? (
              <p className="text-sm text-gray-400">Sin modificaciones.</p>
            ) : (
              <table className="w-full text-sm">
                <thead className="text-left text-gray-500 border-b">
                  <tr><th className="py-1">Fecha</th><th>Alcance</th><th>Resultado</th><th>REX</th><th>Motivo</th><th /></tr>
                </thead>
                <tbody>
                  {h.calendario.modificaciones.map((m) => (
                    <tr key={m.id} className="border-b last:border-0">
                      <td className="py-1">{fechaCorta(m.fecha)}</td>
                      <td>{[m.cod_tipo_ensenanza && `tipo ${m.cod_tipo_ensenanza}`, m.cod_grado && `grado ${m.cod_grado}`, m.letra && `letra ${m.letra}`].filter(Boolean).join(', ') || 'Todo el colegio'}</td>
                      <td>{m.trabajado ? 'Día trabajado' : 'Día no trabajado'}</td>
                      <td>{m.rex_numero}</td>
                      <td>{m.motivo ?? ''}</td>
                      <td className="text-right">
                        {puedeEditar && (
                          <button
                            className="text-red-600 hover:text-red-800" aria-label="Eliminar modificación"
                            onClick={() => ejecutar(() => h.eliminarModificacion(m.id), 'Modificación eliminada.')}
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {puedeEditar && (
              <div className="grid grid-cols-1 md:grid-cols-4 gap-3 border-t pt-4">
                <input type="date" className={entradaClase} value={nueva.fecha} onChange={(e) => setNueva({ ...nueva, fecha: e.target.value })} aria-label="Fecha" />
                <select className={entradaClase} value={nueva.trabajado ? 'si' : 'no'} onChange={(e) => setNueva({ ...nueva, trabajado: e.target.value === 'si' })} aria-label="Trabajado">
                  <option value="no">Día NO trabajado</option>
                  <option value="si">Día trabajado</option>
                </select>
                <input type="number" className={entradaClase} placeholder="Cód. tipo enseñanza (opcional)" value={nueva.cod_tipo_ensenanza ?? ''} onChange={(e) => setNueva({ ...nueva, cod_tipo_ensenanza: e.target.value ? Number(e.target.value) : null })} />
                <input type="number" className={entradaClase} placeholder="Cód. grado (opcional)" value={nueva.cod_grado ?? ''} onChange={(e) => setNueva({ ...nueva, cod_grado: e.target.value ? Number(e.target.value) : null })} />
                <input className={entradaClase} placeholder="Letra (opcional)" maxLength={3} value={nueva.letra} onChange={(e) => setNueva({ ...nueva, letra: e.target.value })} />
                <input className={entradaClase} placeholder="N° de REX u oficio (obligatorio)" maxLength={40} value={nueva.rex_numero} onChange={(e) => setNueva({ ...nueva, rex_numero: e.target.value })} />
                <input type="date" className={entradaClase} value={nueva.rex_fecha} onChange={(e) => setNueva({ ...nueva, rex_fecha: e.target.value })} aria-label="Fecha de la REX" />
                <input className={entradaClase} placeholder="Motivo" maxLength={500} value={nueva.motivo} onChange={(e) => setNueva({ ...nueva, motivo: e.target.value })} />
                <button
                  className="inline-flex items-center justify-center gap-2 bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800 disabled:opacity-50"
                  disabled={!nueva.fecha || !nueva.rex_numero.trim()}
                  onClick={() => ejecutar(async () => { await h.agregarModificacion(nueva); setNueva(MODIFICACION_VACIA); }, 'Modificación registrada.')}
                >
                  <Plus className="w-4 h-4" /> Agregar
                </button>
              </div>
            )}
          </section>
          <SuspensionesClases h={h} puedeEditar={puedeEditar} ejecutar={ejecutar} />
        </>
      )}

      <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-3">
        <h2 className="font-bold text-gray-800">Cursos {h.anio}</h2>
        {h.errorCursos && <p className="text-sm text-amber-700">{h.errorCursos}</p>}
        {!h.errorCursos && h.cursos.length === 0 && !h.cargando && (
          <p className="text-sm text-gray-400">No hay cursos cargados para este año.</p>
        )}
        {h.cursos.length > 0 && (
          <table className="w-full text-sm">
            <thead className="text-left text-gray-500 border-b">
              <tr><th className="py-1">Curso</th><th>Jornada</th><th>RUN profesor jefe</th><th>Nombre profesor jefe</th><th /></tr>
            </thead>
            <tbody>
              {h.cursos.map((c) => (
                <FilaCurso key={c.id_curso} curso={c} editable={puedeEditar} onGuardar={(d) => ejecutar(() => h.guardarCurso(c.id_curso, d), `Curso ${c.curso_etiqueta} actualizado.`)} />
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}

function FilaCurso({ curso, editable, onGuardar }: {
  curso: CursoAcademico;
  editable: boolean;
  onGuardar: (d: { jornada: number | null; run_profesor_jefe: string; nombre_profesor_jefe: string }) => void;
}) {
  const [jornada, setJornada] = useState<number | null>(curso.jornada);
  const [run, setRun] = useState(curso.run_profesor_jefe ?? '');
  const [nombre, setNombre] = useState(curso.nombre_profesor_jefe ?? '');
  const cambio = jornada !== curso.jornada || run !== (curso.run_profesor_jefe ?? '') || nombre !== (curso.nombre_profesor_jefe ?? '');
  return (
    <tr className="border-b last:border-0">
      <td className="py-1 font-medium">{curso.curso_etiqueta}</td>
      <td>
        {editable ? (
          <select className={entradaClase} value={jornada ?? ''} onChange={(e) => setJornada(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Sin definir</option>
            {JORNADAS.map((j) => <option key={j.valor} value={j.valor}>{j.texto}</option>)}
          </select>
        ) : (curso.jornada_texto ?? 'Sin definir')}
      </td>
      <td>{editable ? <input className={entradaClase} value={run} maxLength={20} onChange={(e) => setRun(e.target.value)} /> : (curso.run_profesor_jefe ?? '—')}</td>
      <td>{editable ? <input className={entradaClase} value={nombre} maxLength={150} onChange={(e) => setNombre(e.target.value)} /> : (curso.nombre_profesor_jefe ?? '—')}</td>
      <td className="text-right">
        {editable && (
          <button
            className="text-blue-900 hover:text-blue-700 disabled:opacity-30" disabled={!cambio} aria-label="Guardar curso"
            onClick={() => onGuardar({ jornada, run_profesor_jefe: run, nombre_profesor_jefe: nombre })}
          >
            <Save className="w-4 h-4" />
          </button>
        )}
      </td>
    </tr>
  );
}
