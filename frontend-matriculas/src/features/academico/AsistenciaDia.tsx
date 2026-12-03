import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ClipboardCheck, Check, X, Save, ShieldCheck, ShieldAlert } from 'lucide-react';
import { puedeTomarAsistencia, rolActual } from '../../config/roles';
import { useAsistenciaDia } from './hooks/useAsistenciaDia';
import { hoyISO, useCursosPermitidos } from './hooks/useCursosPermitidos';
import { useFirmaDocente } from './hooks/useFirmaDocente';
import type { ResultadoFirma, ViaFirma } from './hooks/useAsistenciaDia';
import ModalFirmarAsistencia from './components/ModalFirmarAsistencia';

const entrada = 'border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white disabled:bg-gray-100';

export default function AsistenciaDia() {
  const hoy = hoyISO();
  const [fecha, setFecha] = useState(hoy);
  const anio = Number(fecha.slice(0, 4)) || new Date().getFullYear();
  const { cursos, cargando: cargandoCursos, error: errorCursos } = useCursosPermitidos(anio);
  const [idCurso, setIdCurso] = useState<number | null>(null);
  const h = useAsistenciaDia(idCurso, fecha);
  const puedeTomar = puedeTomarAsistencia(rolActual());
  const firmaDocente = useFirmaDocente();
  const [modalFirma, setModalFirma] = useState(false);
  const [errorFirma, setErrorFirma] = useState('');
  const [bloqueado, setBloqueado] = useState(false);
  const [mineducCaido, setMineducCaido] = useState<{ respaldoDisponible: boolean } | null>(null);

  useEffect(() => {
    if (cursos.length && !cursos.some((c) => c.id_curso === idCurso)) setIdCurso(cursos[0].id_curso);
    if (!cursos.length) setIdCurso(null);
  }, [cursos, idCurso]);

  const resumen = useMemo(() => {
    const valores = Object.values(h.estados);
    return { presentes: valores.filter((v) => v === 'P').length, ausentes: valores.filter((v) => v === 'A').length };
  }, [h.estados]);

  const dia = h.dia;
  const editable = puedeTomar && !!dia?.editable;
  const firmaDisponible = !!dia?.firma_disponible;
  const firmaObligatoria = !!dia?.firma_obligatoria;
  const tieneRun = !!firmaDocente.estado?.tiene_run;

  const cerrarModal = () => { setModalFirma(false); setErrorFirma(''); setBloqueado(false); setMineducCaido(null); };
  const abrirModal = () => { setErrorFirma(''); setBloqueado(false); setMineducCaido(null); setModalFirma(true); };
  const firmar = async (via: ViaFirma, codigo: string): Promise<ResultadoFirma> => {
    const r = await h.guardar({ via, codigo });
    if (r.ok) { cerrarModal(); firmaDocente.recargar(); return r; }
    setErrorFirma(r.mensaje ?? 'No se pudo firmar.');
    setBloqueado(!!r.bloqueado);
    setMineducCaido(r.mineducCaido ?? null);
    return r;
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center gap-3">
        <ClipboardCheck className="w-7 h-7 text-blue-900" />
        <div>
          <h1 className="text-2xl font-bold text-blue-900">Asistencia del día</h1>
          <p className="text-sm text-gray-500">Se precarga a todos como presentes. Marque a los ausentes y guarde.</p>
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
          Fecha
          <input type="date" className={entrada} value={fecha} max={hoy}
            onChange={(e) => e.target.value && setFecha(e.target.value)} />
        </label>
      </div>

      {errorCursos && <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-4 py-3">{errorCursos}</div>}
      {!cargandoCursos && !errorCursos && !cursos.length && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-sm px-4 py-3">
          No hay cursos disponibles para su perfil en {anio}.
        </div>
      )}
      {h.error && <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 text-sm px-4 py-3">{h.error}</div>}
      {h.aviso && <div className="rounded-lg border border-green-200 bg-green-50 text-green-800 text-sm px-4 py-3">{h.aviso}</div>}

      {dia && !dia.lectivo && (
        <div className="rounded-lg border border-gray-300 bg-gray-50 text-gray-700 text-sm px-4 py-3">
          Día no lectivo para este curso ({dia.motivo_no_lectivo}). No se registra asistencia.
        </div>
      )}
      {dia && dia.lectivo && !dia.tomada && (
        <div className="rounded-lg border border-yellow-200 bg-yellow-50 text-yellow-800 text-sm px-4 py-3">
          Asistencia aún no registrada para este día. Los presentes que ve son una propuesta: no se guarda hasta pulsar «Guardar asistencia».
        </div>
      )}
      {dia && dia.lectivo && !editable && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 text-blue-800 text-sm px-4 py-3">
          Solo lectura. {dia.motivo_no_editable}
        </div>
      )}
      {dia && dia.lectivo && editable && (
        <p className="text-xs text-gray-500">
          Puede editar hoy y los {dia.ventana_dias_lectivos} días lectivos anteriores. Los cambios quedan en la bitácora de auditoría.
        </p>
      )}

      {dia && dia.lectivo && dia.tomada && (
        dia.firma ? (
          <div className={`rounded-lg border text-sm px-4 py-3 flex items-start gap-2 ${dia.firma.provisoria ? 'border-amber-300 bg-amber-50 text-amber-900' : 'border-green-200 bg-green-50 text-green-800'}`}>
            {dia.firma.provisoria ? <ShieldAlert className="w-5 h-5 shrink-0" /> : <ShieldCheck className="w-5 h-5 shrink-0" />}
            <div>
              {dia.firma.provisoria && <strong className="block">Firma provisoria: pendiente de ratificar</strong>}
              Firmado por <strong>{dia.firma.firmante ?? 'docente'}</strong> ({dia.firma.via === 'mineduc' ? 'verificador Mineduc' : 'código RGM de respaldo'}), {new Date(dia.firma.firmado_en).toLocaleString('es-CL', { dateStyle: 'short', timeStyle: 'short' })}.
              {dia.firma.provisoria && <span className="block text-xs mt-1">Cuando Mineduc vuelva, quien firmó debe ratificarla con un código de Mineduc en <Link to="/academico/mi-firma" className="underline font-medium">Mi firma</Link>.</span>}
              {editable && <span className="block text-xs mt-1">Modificar esta asistencia exige firmar de nuevo; la firma anterior queda en el historial.</span>}
            </div>
          </div>
        ) : (
          <div className="rounded-lg border border-gray-300 bg-gray-50 text-gray-700 text-sm px-4 py-3 flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 shrink-0 text-gray-500" /> Sin firmar.
          </div>
        )
      )}
      {dia && dia.lectivo && editable && firmaDisponible && !tieneRun && firmaDocente.estado && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-sm px-4 py-3">
          Para firmar, registre su RUN en <Link to="/academico/mi-firma" className="underline font-medium">Mi firma</Link>.
        </div>
      )}
      {dia && dia.lectivo && editable && !firmaDisponible && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 text-amber-800 text-sm px-4 py-3">
          La firma de asistencia aún no está disponible en el sistema. Se guardará sin firma.
        </div>
      )}
      <p className="text-xs text-gray-500">
        <Link to="/academico/mi-firma" className="underline">Mi firma</Link>: registre su RUN y active el código de respaldo.
      </p>
      {dia && dia.lectivo && (
        <div className="bg-white rounded-xl border border-gray-200">
          <div className="flex flex-wrap items-center justify-between gap-3 p-4 border-b border-gray-100">
            <div className="text-sm text-gray-600">
              {dia.alumnos.length} alumnos · <span className="text-green-700 font-medium">{resumen.presentes} presentes</span> ·{' '}
              <span className="text-red-700 font-medium">{resumen.ausentes} ausentes</span>
            </div>
            {editable && (
              <div className="flex gap-2">
                <button type="button" onClick={h.todosPresentes}
                  className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50">Todos presentes</button>
                {firmaDisponible && (
                  <button type="button" onClick={abrirModal} disabled={h.guardando || !dia.alumnos.length}
                    className="px-4 py-2 text-sm rounded-lg bg-blue-900 text-white hover:bg-blue-800 disabled:opacity-50 flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4" /> Firmar y guardar
                  </button>
                )}
                {!firmaObligatoria && !dia.firma && (
                  <button type="button" onClick={() => h.guardar()} disabled={h.guardando || !dia.alumnos.length}
                    className={`px-4 py-2 text-sm rounded-lg disabled:opacity-50 flex items-center gap-2 ${firmaDisponible ? 'border border-gray-300 hover:bg-gray-50' : 'bg-blue-900 text-white hover:bg-blue-800'}`}>
                    <Save className="w-4 h-4" /> {h.guardando ? 'Guardando…' : firmaDisponible ? 'Guardar sin firmar' : 'Guardar asistencia'}
                  </button>
                )}              </div>
            )}
          </div>
          {h.cargando && <p className="p-4 text-sm text-gray-500">Cargando…</p>}
          {!h.cargando && !dia.alumnos.length && <p className="p-4 text-sm text-gray-500">El curso no tiene alumnos matriculados ese día.</p>}
          <ul className="divide-y divide-gray-100">
            {dia.alumnos.map((a, i) => {
              const estado = h.estados[a.id_estudiante] ?? 'P';
              return (
                <li key={a.id_estudiante} className="flex items-center justify-between gap-3 px-4 py-2">
                  <div className="text-sm">
                    <span className="text-gray-400 mr-3 tabular-nums">{i + 1}</span>
                    <span className="font-medium text-gray-800">{a.nombre}</span>
                    <span className="ml-3 text-xs text-gray-500">{a.run}</span>
                  </div>
                  <div className="flex gap-1" role="group" aria-label={`Asistencia de ${a.nombre}`}>
                    <button type="button" disabled={!editable} aria-pressed={estado === 'P'}
                      onClick={() => h.marcar(a.id_estudiante, 'P')}
                      className={`w-24 px-3 py-1.5 text-sm rounded-l-lg border flex items-center justify-center gap-1 ${estado === 'P' ? 'bg-green-600 border-green-600 text-white' : 'bg-white border-gray-300 text-gray-600'} disabled:opacity-70`}>
                      <Check className="w-4 h-4" /> Presente
                    </button>
                    <button type="button" disabled={!editable} aria-pressed={estado === 'A'}
                      onClick={() => h.marcar(a.id_estudiante, 'A')}
                      className={`w-24 px-3 py-1.5 text-sm rounded-r-lg border flex items-center justify-center gap-1 ${estado === 'A' ? 'bg-red-600 border-red-600 text-white' : 'bg-white border-gray-300 text-gray-600'} disabled:opacity-70`}>
                      <X className="w-4 h-4" /> Ausente
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      <ModalFirmarAsistencia abierto={modalFirma} guardando={h.guardando} error={errorFirma} bloqueado={bloqueado}
        mineducCaido={mineducCaido} tieneRun={tieneRun} onCerrar={cerrarModal} onFirmar={firmar} />
    </div>
  );
}