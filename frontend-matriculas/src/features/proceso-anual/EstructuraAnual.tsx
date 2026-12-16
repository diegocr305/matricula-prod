import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Plus, Trash2 } from 'lucide-react';
import AyudaTermino from '../../components/AyudaTermino';
import { nombreCurso } from '../../utils/gradoCurso';
import { construirGruposMedia, esMediaTp, etiquetaMedia, grupoDe, TIPO_MEDIA_HC } from '../../config/equivalenciaMedia';
import { calcularVacantes, TEXTO_SOLO_CAPACIDAD } from '../../utils/vacantesCurso';
import {
  ANIO_PROCESO, useAccionesProceso,
  type EstadoProcesoColegio, type FilaPropuesta, type Propuesta, type Proyeccion, type ReasignacionQuitar,
} from './hooks/useProcesoAnual';

// Mismos umbrales que backend/reglas_proyeccion.py (solo para el aviso en vivo; el servidor es la autoridad).
const HOLGURA_PCT = 0.25;
const HOLGURA_MIN_CUPOS = 10;

const entrada = 'border border-gray-300 rounded-lg px-2 py-1 text-sm bg-white';
const claveFila = (f: Pick<FilaPropuesta, 'cod_tipo_ensenanza' | 'cod_grado' | 'letra'>) => `${f.cod_tipo_ensenanza}-${f.cod_grado}-${f.letra}`;
const claveGrado = (f: Pick<FilaPropuesta, 'cod_tipo_ensenanza' | 'cod_grado'>) => `${f.cod_tipo_ensenanza}-${f.cod_grado}`;

// Mismo texto que ya traen las matrículas y curso.curso_textos (ej. «1er nivel de Transición (Pre-kinder) A», «Nivel de Transición 1 A»).
const etiquetaCurso = nombreCurso;
const esTipoConGradosPropios = (tipo: number) => tipo === 10 || (tipo >= 212 && tipo <= 218);

// Tipos de enseñanza que la estructura admite: los del proceso más educación especial (212 a 218; solo oferta y cupos, fuera de la
// proyección SAE y del gate). Adultos queda fuera (steering 28, decisión 5).
const ETIQUETA_TIPO: Record<number, string> = {
  10: 'Parvularia (10)', 110: 'Básica (110)', 310: 'Media humanista-científica (310)',
  410: 'Media técnico-profesional comercial (410)', 510: 'Media técnico-profesional industrial (510)',
  610: 'Media técnico-profesional técnica (610)', 810: 'Media técnico-profesional marítima (810)',
  212: 'Especial: discapacidad intelectual (212)', 213: 'Especial (213)', 214: 'Especial: trastornos específicos del lenguaje (214)',
  215: 'Especial: trastornos motores (215)', 216: 'Especial: autismo (216)', 217: 'Especial (217)', 218: 'Especial: discapacidad múltiple (218)',
};
// Respaldo si el servidor no envía grados_disponibles: Nivel Medio Mayor, Pre-kínder y Kínder.
const GRADOS_PARVULARIA = [
  { cod_tipo_ensenanza: 10, cod_grado: 3, etiqueta: 'Nivel Medio Mayor' },
  { cod_tipo_ensenanza: 10, cod_grado: 4, etiqueta: '1er nivel de Transición (Pre-kinder)' },
  { cod_tipo_ensenanza: 10, cod_grado: 5, etiqueta: '2° nivel de Transición (Kinder)' },
];

interface AvisoVivo { clave: string; nivel: 'critica' | 'advertencia'; texto: string }

/** Avisos en vivo "agregó de más / de menos" de la estructura que se está editando contra la demanda proyectada. */
function avisosEnVivo(filas: FilaPropuesta[], propuesta: Propuesta, proyeccion: Proyeccion | null): AvisoVivo[] {
  const avisos: AvisoVivo[] = [];
  const base = new Set(propuesta.filas.map(claveFila));
  const agregados = filas.filter((f) => !base.has(claveFila(f)));
  if (agregados.length > 0 && propuesta.filas.length > 0) {
    avisos.push({ clave: 'agregados', nivel: 'advertencia', texto: `Agregó ${agregados.length} curso(s) respecto de la propuesta: ${agregados.map((a) => a.curso_etiqueta).join(', ')}.` });
  }
  if (!proyeccion) return avisos;
  // Equivalencia de media: la demanda 310 de un grado sin cursos 310 (en la estructura que se edita) pero con cursos TP cuenta en el
  // grupo TP del grado; los tipos TP de un grado forman un solo grupo (mismo criterio que el servidor).
  const grupos = construirGruposMedia(filas.map((f) => [f.cod_tipo_ensenanza, f.cod_grado] as [number, number]));
  const cruda = proyeccion.demanda_cruda
    ?? proyeccion.grados.map((g) => ({ cod_tipo_ensenanza: g.cod_tipo_ensenanza, cod_grado: g.cod_grado, continuidad: g.continuidad, nuevos_sae: g.nuevos_sae }));
  const demandas = new Map<string, number>();
  for (const d of cruda) {
    const [t, g] = grupoDe(grupos, d.cod_tipo_ensenanza, d.cod_grado);
    demandas.set(`${t}-${g}`, (demandas.get(`${t}-${g}`) ?? 0) + d.continuidad + d.nuevos_sae);
  }
  const claves = new Set<string>(demandas.keys());
  for (const f of filas) { const [t, g] = grupoDe(grupos, f.cod_tipo_ensenanza, f.cod_grado); claves.add(`${t}-${g}`); }
  const etiquetaGrupo = (tipo: number, grado: number) => {
    if (tipo === TIPO_MEDIA_HC || esMediaTp(tipo)) return etiquetaMedia(tipo, grado);
    return proyeccion.grados.find((x) => x.cod_tipo_ensenanza === tipo && x.cod_grado === grado)?.etiqueta ?? etiquetaCurso(tipo, grado, '').trim();
  };
  for (const clave of Array.from(claves).sort()) {
    const [tipo, grado] = clave.split('-').map(Number);
    if (tipo >= 212 && tipo <= 218) continue; // educación especial: fuera de la proyección
    const demanda = demandas.get(clave) ?? 0;
    const etiqueta = etiquetaGrupo(tipo, grado);
    const delGrado = filas.filter((f) => { const [t, g] = grupoDe(grupos, f.cod_tipo_ensenanza, f.cod_grado); return t === tipo && g === grado; });
    const oferta = delGrado.reduce((s, f) => s + (f.capacidad_autorizada ?? 0), 0);
    if (demanda > 0 && delGrado.length === 0) {
      avisos.push({ clave: `sin-${clave}`, nivel: 'critica', texto: `${etiqueta}: hay ${demanda} alumno(s) proyectados y ningún curso.` });
    } else if (oferta < demanda) {
      avisos.push({ clave: `menos-${clave}`, nivel: 'critica', texto: `${etiqueta}: faltan ${demanda - oferta} cupo(s) (demanda ${demanda}, cupos ${oferta}). Agregó de menos.` });
    } else if (oferta - demanda >= Math.max(HOLGURA_MIN_CUPOS, HOLGURA_PCT * oferta)) {
      avisos.push({ clave: `mas-${clave}`, nivel: 'advertencia', texto: `${etiqueta}: sobran ${oferta - demanda} cupo(s) (demanda ${demanda}, cupos ${oferta}). Agregó de más.` });
    }
  }
  return avisos;
}

interface Props {
  colegio: string;
  estado: EstadoProcesoColegio;
  propuesta: Propuesta;
  proyeccion: Proyeccion | null;
  onCambio: () => void;
  /** Asistente: marca en ambar los cursos sin capacidad o cupos (o con cupos sobre la capacidad). */
  resaltar?: boolean;
  /** Asistente: se llama tras guardar el borrador o confirmar; el boton de borrador pasa a decir "Guardar y continuar". */
  alGuardar?: () => void;
}

/** Tabla editable de la estructura de cursos y cupos del año, precargada desde la propuesta. El Director/a la confirma. */
export default function EstructuraAnual({ colegio, estado, propuesta, proyeccion, onCambio, resaltar = false, alGuardar }: Props) {
  const acciones = useAccionesProceso(colegio);
  const [filas, setFilas] = useState<FilaPropuesta[]>(propuesta.filas);
  const [nuevo, setNuevo] = useState({ tipo: '110', grado: '', letra: '' });
  const [errorNuevo, setErrorNuevo] = useState('');
  const [modal, setModal] = useState(false);
  const [acepta, setAcepta] = useState(false);
  const [motivo, setMotivo] = useState('');
  // Curso que se esta quitando (modal de reasignacion) y lo decidido para cada curso ya quitado.
  const [quitando, setQuitando] = useState<FilaPropuesta | null>(null);
  const [destino, setDestino] = useState('');
  const [moverConfirmadas, setMoverConfirmadas] = useState(false);
  const [reasignaciones, setReasignaciones] = useState<Record<string, ReasignacionQuitar>>({});
  const activo = estado.estado === 'activo';

  useEffect(() => { setFilas(propuesta.filas); setReasignaciones({}); }, [propuesta]);
  // Solo viaja lo que sigue valido: el curso ya no esta en la lista y su destino (si lo hay) sigue en ella.
  const reasignacionesVigentes = (lista: FilaPropuesta[]): ReasignacionQuitar[] => Object.values(reasignaciones).filter((r) => (
    !lista.some((f) => claveFila(f) === `${r.cod_tipo_ensenanza}-${r.cod_grado}-${r.letra_origen}`)
    && (r.sin_curso || lista.some((f) => claveFila(f) === `${r.cod_tipo_ensenanza}-${r.cod_grado}-${r.letra_destino}`))));
  const quitarFila = (f: FilaPropuesta) => {
    if ((f.vigentes ?? 0) > 0) { setQuitando(f); setDestino(''); setMoverConfirmadas(false); return; }
    setFilas((p) => p.filter((x) => claveFila(x) !== claveFila(f)));
  };
  const otrosDelGrado = quitando ? filas.filter((f) => f.cod_tipo_ensenanza === quitando.cod_tipo_ensenanza
    && f.cod_grado === quitando.cod_grado && f.letra !== quitando.letra) : [];
  const confirmadasQuitando = quitando?.confirmadas ?? 0;
  const quitarConReasignacion = () => {
    if (!quitando) return;
    const sinCurso = otrosDelGrado.length === 0;
    setReasignaciones((p) => ({ ...p, [claveFila(quitando)]: {
      cod_tipo_ensenanza: quitando.cod_tipo_ensenanza, cod_grado: quitando.cod_grado, letra_origen: quitando.letra,
      letra_destino: sinCurso ? '' : destino, sin_curso: sinCurso, mover_confirmadas: moverConfirmadas,
    } }));
    setFilas((p) => p.filter((x) => claveFila(x) !== claveFila(quitando)));
    setQuitando(null);
  };

  // Siempre Parvularia, Básica y Media HC; más los tipos que el colegio imparte (filas de la estructura y cursos del año anterior).
  const tipos = useMemo(() => Array.from(new Set([
    10, 110, 310,
    ...filas.map((f) => f.cod_tipo_ensenanza),
    ...propuesta.no_siguen.map((n) => n.cod_tipo_ensenanza),
    ...(propuesta.grados_disponibles ?? []).map((g) => g.cod_tipo_ensenanza),
  ].filter((t) => t in ETIQUETA_TIPO))).sort((a, b) => a - b), [filas, propuesta.no_siguen]);
  // Grados del selector para parvularia y educación especial: los que envía el servidor (lo que el colegio imparte o impartió).
  const gradosDe = (tipo: number) => {
    const delServidor = (propuesta.grados_disponibles ?? []).filter((g) => g.cod_tipo_ensenanza === tipo);
    return delServidor.length > 0 ? delServidor : tipo === 10 ? GRADOS_PARVULARIA : [];
  };
  const avisos = useMemo(() => avisosEnVivo(filas, propuesta, proyeccion), [filas, propuesta, proyeccion]);
  // El deficit de cupos o un grado sin cursos son alertas (steering 28): se muestran en rojo pero no impiden confirmar.
  // Solo se exige la capacidad autorizada: los cupos y las vacantes los calcula el sistema.
  const incompletas = filas.some((f) => f.capacidad_autorizada === null);
  const vacantes = useMemo(() => calcularVacantes(filas), [filas]);
  const motivoValido = !activo || (motivo.trim().length >= 10 && motivo.trim().length <= 500);

  const cambiar = (i: number, c: Partial<FilaPropuesta>) => setFilas((p) => p.map((f, k) => (k === i ? { ...f, ...c } : f)));
  const numero = (v: string): number | null => (v === '' ? null : Math.max(0, parseInt(v, 10) || 0));

  const agregar = () => {
    const grado = parseInt(nuevo.grado, 10);
    const letra = nuevo.letra.trim().toUpperCase();
    const tipo = Number(nuevo.tipo);
    if (esTipoConGradosPropios(tipo)) {
      if (!gradosDe(tipo).some((g) => g.cod_grado === grado)) { setErrorNuevo('Elija el nivel de la lista.'); return; }
    } else if (!Number.isInteger(grado) || grado < 1 || grado > 8) { setErrorNuevo('Indique un grado entre 1 y 8.'); return; }
    if (!/^[A-ZÑ]{1,3}$/.test(letra)) { setErrorNuevo('La letra debe tener de 1 a 3 letras.'); return; }
    if (filas.some((f) => claveFila(f) === `${tipo}-${grado}-${letra}`)) { setErrorNuevo('Ese curso ya está en la lista.'); return; }
    setReasignaciones((p) => { const { [`${tipo}-${grado}-${letra}`]: _quitado, ...resto } = p; return resto; });
    setErrorNuevo('');
    setFilas((p) => [...p, {
      cod_tipo_ensenanza: tipo, cod_grado: grado, letra, curso_etiqueta: etiquetaCurso(tipo, grado, letra),
      capacidad_autorizada: null, cupos_ofrecidos: null, reconocimiento_oficial: null,
      matriculados: 0, en_proceso: 0, nuevos_sae_grado: filas.find((x) => claveGrado(x) === `${tipo}-${grado}`)?.nuevos_sae_grado ?? 0,
      rex_reconocimiento_numero: null, rex_reconocimiento_fecha: null, observaciones: null, origen: 'borrador' as const,
    }].sort((a, b) => a.cod_tipo_ensenanza - b.cod_tipo_ensenanza || a.cod_grado - b.cod_grado || a.letra.localeCompare(b.letra)));
    setNuevo({ ...nuevo, letra: '' });
  };

  const guardarBorrador = async () => { if (await acciones.guardarEstructura(filas, false, undefined, reasignacionesVigentes(filas))) { onCambio(); alGuardar?.(); } };
  const pendienteFila = (f: FilaPropuesta) => resaltar && f.capacidad_autorizada === null;
  const confirmar = async () => {
    const r = await acciones.guardarEstructura(filas, true, activo ? motivo.trim() : undefined, reasignacionesVigentes(filas));
    if (r) { setModal(false); setAcepta(false); setMotivo(''); onCambio(); alGuardar?.(); }
  };

  return (
    <section className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 space-y-4">
      <div>
        <h2 className="font-bold text-blue-900">Cursos y cupos {ANIO_PROCESO}</h2>
        <p className="text-sm text-gray-500">
          La lista parte de la estructura del año anterior. Confirme, agregue o quite cursos y indique la capacidad autorizada de cada uno.
          {activo && ' El proceso ya está activo: cada cambio exige un motivo y queda registrado.'}
        </p>
      </div>

      <p role="note" className="text-sm text-blue-900 bg-blue-50 border border-blue-200 rounded-lg p-3">{TEXTO_SOLO_CAPACIDAD}</p>
      {propuesta.solo_especial && (
        <p role="note" className="text-sm text-blue-900 bg-blue-50 border border-blue-200 rounded-lg p-3">
          Su establecimiento es de educación especial: el proceso anual es opcional; puede registrar sus cursos y cupos aquí o matricular directamente desde Admisión Escolar.
        </p>
      )}
      {propuesta.no_siguen.length > 0 && (
        <p className="text-xs text-gray-600 bg-gray-50 border border-gray-200 rounded-lg p-2">
          {propuesta.no_siguen.length} curso(s) del año anterior no continúan en la propuesta (egresan, no tienen regla de promoción o están fuera del proceso).
        </p>
      )}

      {avisos.length > 0 && (
        <ul className="space-y-1" aria-label="Avisos de la estructura">
          {avisos.map((a) => (
            <li key={a.clave} className={`flex items-start gap-2 text-sm border rounded-lg px-3 py-2 ${a.nivel === 'critica' ? 'bg-red-50 text-red-800 border-red-200' : 'bg-yellow-50 text-yellow-800 border-yellow-200'}`}>
              <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" /> {a.texto}
            </li>
          ))}
        </ul>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-gray-500 border-b">
            <tr>
              <th className="py-1 pr-3 font-medium">Curso</th>
              <th className="py-1 pr-3 font-medium">Alumnos del año anterior</th>
              <th className="py-1 pr-3 font-medium">Capacidad autorizada <AyudaTermino termino="capacidad_autorizada" /></th>
              <th className="py-1 pr-3 font-medium">Continúan (por confirmar) <AyudaTermino termino="continuan_por_confirmar" /></th>
              <th className="py-1 pr-3 font-medium">Nuevos SAE <AyudaTermino termino="nuevos_sae" /></th>
              <th className="py-1 pr-3 font-medium">Matriculados <AyudaTermino termino="matriculados" /></th>
              <th className="py-1 pr-3 font-medium">Vacantes <AyudaTermino termino="vacantes" /></th>
              <th className="py-1 pr-3 font-medium">Vacantes hoy <AyudaTermino termino="vacantes_hoy" /></th>
              <th className="py-1 pr-3 font-medium">Reconocimiento oficial (opcional)</th>
              <th className="py-1 font-medium"><span className="sr-only">Quitar</span></th>
            </tr>
          </thead>
          <tbody>
            {filas.map((f, i) => (
              <tr key={claveFila(f)} className={`border-b last:border-0 align-top ${pendienteFila(f) ? 'bg-amber-50 border-l-4 border-l-amber-500' : ''}`}>
                <td className="py-1 pr-3 font-semibold text-blue-900">
                  {f.curso_etiqueta}
                  {f.origen === 'borrador' && <span className="ml-1 text-xs font-normal text-gray-500">(agregado)</span>}
                  {pendienteFila(f) && <span className="block text-xs font-normal text-amber-800">Falta indicar la capacidad</span>}
                </td>
                <td className="py-1 pr-3">{f.alumnos_origen ?? '—'}</td>
                <td className="py-1 pr-3">
                  <input
                    aria-label={`Capacidad de ${f.curso_etiqueta}`} className={`${entrada} w-24`} inputMode="numeric"
                    value={f.capacidad_autorizada ?? ''} onChange={(e) => cambiar(i, { capacidad_autorizada: numero(e.target.value.replace(/\D/g, '')) })}
                  />
                </td>
                <td className="py-1 pr-3 text-gray-700">{f.en_proceso ?? 0}</td>
                <td className="py-1 pr-3 text-gray-700">{f.nuevos_sae_grado ?? 0}{(f.cursos_en_grado ?? 1) > 1 && <span className="block text-xs text-gray-500">(del grado)</span>}</td>
                <td className="py-1 pr-3 text-gray-700">{f.matriculados ?? 0}</td>
                <td className={`py-1 pr-3 font-semibold ${(vacantes[claveFila(f)]?.vacantes ?? 0) < 0 ? 'text-red-700' : 'text-blue-900'}`}>
                  {vacantes[claveFila(f)]?.vacantes ?? '—'}
                  {vacantes[claveFila(f)]?.delGrado && <span className="block text-xs font-normal text-gray-500">(del grado)</span>}
                </td>
                <td className="py-1 pr-3 text-gray-700">{vacantes[claveFila(f)]?.hoy ?? '—'}</td>
                <td className="py-1 pr-3">
                  <div className="flex flex-wrap gap-2 items-center">
                    <select
                      aria-label={`Reconocimiento oficial de ${f.curso_etiqueta}`} className={entrada}
                      value={f.reconocimiento_oficial === null ? '' : f.reconocimiento_oficial ? 'si' : 'no'}
                      onChange={(e) => cambiar(i, { reconocimiento_oficial: e.target.value === '' ? null : e.target.value === 'si' })}
                    >
                      <option value="">Sin registrar</option>
                      <option value="si">Sí</option>
                      <option value="no">No</option>
                    </select>
                    {f.reconocimiento_oficial === true && (
                      <input
                        aria-label={`Resolución de ${f.curso_etiqueta}`} className={`${entrada} w-32`} placeholder="N° de resolución" maxLength={40}
                        value={f.rex_reconocimiento_numero ?? ''} onChange={(e) => cambiar(i, { rex_reconocimiento_numero: e.target.value })}
                      />
                    )}
                  </div>
                </td>
                <td className="py-1">
                  <button
                    type="button" aria-label={`Quitar ${f.curso_etiqueta}`} className="p-1 text-gray-500 hover:text-red-700"
                    onClick={() => quitarFila(f)}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </td>
              </tr>
            ))}
            {filas.length === 0 && (
              <tr><td colSpan={11} className="py-3 text-gray-500">No hay cursos. Agregue los cursos del colegio para {ANIO_PROCESO}.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-end gap-2 border-t pt-3">
        <label className="text-xs text-gray-600 flex flex-col gap-1">
          Tipo de enseñanza
          <select className={entrada} value={nuevo.tipo} onChange={(e) => setNuevo({ ...nuevo, tipo: e.target.value, grado: '' })}>
            {tipos.map((t) => <option key={t} value={t}>{ETIQUETA_TIPO[t]}</option>)}
          </select>
        </label>
        <label className="text-xs text-gray-600 flex flex-col gap-1">
          Grado
          {esTipoConGradosPropios(Number(nuevo.tipo)) ? (
            <select className={entrada} value={nuevo.grado} onChange={(e) => setNuevo({ ...nuevo, grado: e.target.value })}>
              <option value="">Elija el nivel</option>
              {gradosDe(Number(nuevo.tipo)).map((g) => <option key={g.cod_grado} value={g.cod_grado}>{g.etiqueta}</option>)}
            </select>
          ) : (
            <input className={`${entrada} w-16`} inputMode="numeric" value={nuevo.grado} onChange={(e) => setNuevo({ ...nuevo, grado: e.target.value.replace(/\D/g, '').slice(0, 1) })} />
          )}
        </label>
        <label className="text-xs text-gray-600 flex flex-col gap-1">
          Letra
          <input className={`${entrada} w-16`} maxLength={3} value={nuevo.letra} onChange={(e) => setNuevo({ ...nuevo, letra: e.target.value.toUpperCase() })} />
        </label>
        <button type="button" className="inline-flex items-center gap-1 border border-blue-900 text-blue-900 px-3 py-1.5 rounded-lg text-sm font-semibold hover:bg-blue-50" onClick={agregar}>
          <Plus className="w-4 h-4" /> Agregar curso
        </button>
        {errorNuevo && <p role="alert" className="text-xs text-red-700">{errorNuevo}</p>}
      </div>

      {acciones.error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{acciones.error}</p>}
      {acciones.mensaje && <p role="status" className="text-sm text-green-800">{acciones.mensaje}</p>}

      <div className="flex flex-wrap gap-2">
        {!activo && (
          <button className="border border-gray-300 px-4 py-2 rounded-lg text-sm font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50" disabled={acciones.trabajando} onClick={guardarBorrador}>
            {alGuardar ? 'Guardar y continuar' : 'Guardar borrador'}
          </button>
        )}
        <button
          className="bg-blue-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-800 disabled:opacity-50"
          disabled={acciones.trabajando || filas.length === 0 || incompletas}
          title={incompletas ? 'Indique la capacidad autorizada de todos los cursos.' : ''}
          onClick={() => setModal(true)}
        >
          {activo ? 'Guardar cambios de la estructura' : 'Confirmar estructura'}
        </button>
      </div>

      {Object.keys(reasignaciones).length > 0 && reasignacionesVigentes(filas).length > 0 && (
        <ul className="text-sm text-blue-900 bg-blue-50 border border-blue-200 rounded-lg p-3 space-y-1" aria-label="Alumnos que se reasignan">
          {reasignacionesVigentes(filas).map((r) => (
            <li key={`${r.cod_tipo_ensenanza}-${r.cod_grado}-${r.letra_origen}`}>
              Al guardar, los alumnos de {etiquetaCurso(r.cod_tipo_ensenanza, r.cod_grado, r.letra_origen)} pasan a{' '}
              {r.sin_curso ? 'sin curso asignado' : etiquetaCurso(r.cod_tipo_ensenanza, r.cod_grado, r.letra_destino)}.
            </li>
          ))}
        </ul>
      )}
      {quitando && (
        <div role="dialog" aria-modal="true" aria-labelledby="titulo-quitar" className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-lg w-full p-6 space-y-4">
            <h3 id="titulo-quitar" className="text-lg font-bold text-blue-900">Quitar {quitando.curso_etiqueta}</h3>
            <p className="text-sm text-gray-700">
              Este curso tiene <strong>{quitando.vigentes}</strong> alumno(s) con matrícula o pre-matrícula vigente en {ANIO_PROCESO}
              ({quitando.en_proceso ?? 0} pre-matrícula(s) por confirmar). Para quitarlo, primero deben reasignarse a otro curso:
              no pueden quedar en un curso que ya no existe.
            </p>
            {otrosDelGrado.length > 0 ? (
              <label className="text-sm text-gray-700 flex flex-col gap-1">
                Pasarlos a
                <select className={entrada} value={destino} onChange={(e) => setDestino(e.target.value)}>
                  <option value="">Elija el curso destino</option>
                  {otrosDelGrado.map((o) => <option key={o.letra} value={o.letra}>{o.curso_etiqueta}</option>)}
                </select>
              </label>
            ) : (
              <p role="note" className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-3">
                No queda otro curso de este grado en la estructura. Los alumnos quedarán «sin curso asignado» hasta que agregue uno.
              </p>
            )}
            {confirmadasQuitando > 0 && (
              <label className="flex items-start gap-2 text-sm text-gray-800">
                <input type="checkbox" className="mt-1" checked={moverConfirmadas} onChange={(e) => setMoverConfirmadas(e.target.checked)} />
                {confirmadasQuitando} de ellos ya están firmados o confirmados. Confirmo que también se muevan (queda registrado).
              </label>
            )}
            <div className="flex justify-end gap-2">
              <button className="px-4 py-2 rounded-lg text-sm border border-gray-300" onClick={() => setQuitando(null)}>Cancelar</button>
              <button
                className="px-4 py-2 rounded-lg text-sm font-semibold bg-blue-900 text-white disabled:opacity-50"
                disabled={(otrosDelGrado.length > 0 && !destino) || (confirmadasQuitando > 0 && !moverConfirmadas)}
                onClick={quitarConReasignacion}
              >
                Quitar curso
              </button>
            </div>
          </div>
        </div>
      )}
      {modal && (
        <div role="dialog" aria-modal="true" aria-labelledby="titulo-confirmar" className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-lg w-full p-6 space-y-4">
            <h3 id="titulo-confirmar" className="text-lg font-bold text-blue-900">
              {activo ? 'Guardar cambios de la estructura' : `Confirmar la estructura ${ANIO_PROCESO}`}
            </h3>
            <p className="text-sm text-gray-700">
              Usted confirma {filas.length} curso(s) con una capacidad total de {filas.reduce((s, f) => s + (f.capacidad_autorizada ?? 0), 0)} estudiantes.
              Quedan registrados su nombre y la fecha. Solo los cursos confirmados estarán disponibles para matricular.
            </p>
            {activo && (
              <label className="text-sm text-gray-700 flex flex-col gap-1">
                Motivo del cambio (entre 10 y 500 caracteres)
                <textarea className="border border-gray-300 rounded-lg px-3 py-2 text-sm" rows={3} maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
              </label>
            )}
            <label className="flex items-start gap-2 text-sm text-gray-800">
              <input type="checkbox" className="mt-1" checked={acepta} onChange={(e) => setAcepta(e.target.checked)} />
              Declaro que revisé los cursos y la capacidad autorizada, y que corresponden a la oferta real del colegio.
            </label>
            {acciones.error && <p role="alert" className="text-sm text-red-700">{acciones.error}</p>}
            <div className="flex justify-end gap-2">
              <button className="px-4 py-2 rounded-lg text-sm border border-gray-300" onClick={() => setModal(false)}>Cancelar</button>
              <button className="px-4 py-2 rounded-lg text-sm font-semibold bg-blue-900 text-white disabled:opacity-50" disabled={!acepta || !motivoValido || acciones.trabajando} onClick={confirmar}>
                Confirmar
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
