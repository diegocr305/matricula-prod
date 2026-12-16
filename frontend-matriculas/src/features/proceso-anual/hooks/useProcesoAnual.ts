import { useCallback, useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { llamarApi } from '../../usuarios/api';
import { useDescarga } from '../../academico/hooks/useCursosPermitidos';

/** Año del proceso de matrícula en curso (steering 28). */
export const ANIO_PROCESO = 2027;

export type EstadoProceso = 'no_iniciado' | 'en_configuracion' | 'activo' | 'cerrado';
export type NivelAlerta = 'critica' | 'advertencia' | 'info';
export type EstadoGrado = 'deficit' | 'holgura_excesiva' | 'equilibrado' | 'sin_oferta' | 'sin_demanda';

export type ClavePasoServidor = 'cursos' | 'sae' | 'regimen' | 'reconocimiento';
export interface ItemChecklist {
  codigo: string; ok: boolean; obligatorio: boolean; detalle: string;
  /** Paso del asistente al que lleva este item. */
  paso: ClavePasoServidor;
  /** Cursos pendientes (cursos sin capacidad o cupos, o sin reconocimiento registrado). */
  pendientes: string[];
  /** Cursos pendientes, o 1 si el paso falta y no se lista por curso, o 0 si esta completo. */
  cantidad: number;
}
export interface CursoEstructura { cod_tipo_ensenanza: number; cod_grado: number; letra: string; curso_etiqueta: string }

export interface EstadoProcesoColegio {
  anio: number;
  id_establecimiento: number;
  estado: EstadoProceso;
  no_disponible: boolean;
  exige_activacion: boolean;
  anio_desde: number;
  checklist: ItemChecklist[];
  faltantes: string[];
  /** Frases simples de por que Activar esta deshabilitado (vacio si se puede activar o ya esta activo). */
  motivos_no_activar?: string[];
  /** Primer paso obligatorio pendiente, 'revision' si solo falta activar o null si ya esta activo. */
  paso_siguiente?: ClavePasoServidor | 'revision' | null;
  puede_activar: boolean;
  puede_confirmar: boolean;
  estructura_confirmada_en: string | null;
  sae_estado: 'pendiente' | 'cargada' | 'no_aplica';
  sae_motivo_no_aplica: string | null;
  sae_aplicable: boolean;
  activado_en: string | null;
  cerrado_en: string | null;
  cursos: number;
  estructura_cursos?: CursoEstructura[];
}

/** Que hacer con los alumnos de un curso que se quita de la estructura (steering 28). */
export interface ReasignacionQuitar {
  cod_tipo_ensenanza: number; cod_grado: number; letra_origen: string;
  letra_destino: string; sin_curso: boolean; mover_confirmadas: boolean;
}
export interface FilaPropuesta {
  /** Matriculas y pre-matriculas vigentes del curso en el ano, y cuantas ya estan firmadas o confirmadas. */
  vigentes?: number;
  confirmadas?: number;
  cod_tipo_ensenanza: number;
  cod_grado: number;
  letra: string;
  curso_etiqueta: string;
  capacidad_autorizada: number | null;
  cupos_ofrecidos: number | null;
  reconocimiento_oficial: boolean | null;
  rex_reconocimiento_numero: string | null;
  rex_reconocimiento_fecha: string | null;
  observaciones: string | null;
  alumnos_origen?: number;
  /** Calculados por el servidor (solo lectura). */
  matriculados?: number;
  en_proceso?: number;
  nuevos_sae_grado?: number;
  cursos_en_grado?: number;
  origen?: 'promocion' | 'borrador' | 'ambos';
}
export interface NoSigue { cod_tipo_ensenanza: number; cod_grado: number; letra: string; alumnos: number; accion: string }
export interface GradoDisponible { cod_tipo_ensenanza: number; cod_grado: number; etiqueta: string }
export interface Propuesta {
  estado: EstadoProceso; confirmada: boolean; solo_guardada?: boolean; filas: FilaPropuesta[]; no_siguen: NoSigue[];
  /** Grados que el selector ofrece (parvularia y educación especial), según lo que el colegio imparte o impartió. */
  grados_disponibles?: GradoDisponible[];
  /** El colegio solo imparte educación especial: el proceso anual es opcional. */
  solo_especial?: boolean;
}

export interface Alerta { codigo: string; nivel: NivelAlerta; texto: string; cantidad: number }
export interface Avance {
  proyectado: number; matriculados: number; confirmados: number; firmados: number;
  pct_matriculados?: number; pct_confirmados?: number; pct_firmados?: number;
}
export interface CursoProyeccion { letra: string; etiqueta: string; capacidad: number | null; cupos: number | null; matriculados: number; en_proceso: number }
export interface GradoProyeccion {
  cod_tipo_ensenanza: number; cod_grado: number; etiqueta: string;
  continuidad: number; nuevos_sae: number; demanda: number; oferta: number; diferencia: number;
  estado: EstadoGrado; curso_de_mas: boolean; avance: Avance; cursos: CursoProyeccion[];
}
export interface Proyeccion {
  estado: EstadoProceso;
  sae: { aplicable: boolean; lista_cargada: boolean; no_aplica: boolean };
  grados: GradoProyeccion[];
  /** Demanda por (tipo, grado) tal como se registra (SAE 310 sin reubicar): sirve para recalcular los grupos de media en vivo. */
  demanda_cruda?: Array<{ cod_tipo_ensenanza: number; cod_grado: number; continuidad: number; nuevos_sae: number }>;
  totales: { demanda: number; oferta: number; diferencia: number; continuidad: number; nuevos_sae: number; avance: Avance };
  alertas: Alerta[];
  alertas_por_nivel: Record<NivelAlerta, number>;
}

export interface ColegioMonitoreo {
  id_establecimiento: number; rbd: string | null; nombre: string | null;
  estado: EstadoProceso; sae: 'cargada' | 'no_aplica' | 'pendiente';
  demanda: number; oferta: number; diferencia: number; estado_proyeccion: EstadoGrado | null;
  pct_matriculados: number; pct_confirmados: number; pct_firmados: number;
  alertas: Record<NivelAlerta, number>; pasos_pendientes: number;
  estructura_confirmada: boolean; fecha_activacion: string | null;
  cursos_estructura: number; cursos_sin_capacidad: number;
  /** Proyectados = continuidad + nuevos SAE sin matricula. null = sin datos (sin lista SAE o sin capacidad). */
  proyectados: number; nuevos_sae_pendientes: number | null; capacidad_total: number;
  pct_avance_proyectado: number | null; pct_ocupacion: number | null;
  matriculados: number; por_confirmar: number; pendientes_firma: number;
  firmadas_clave_unica: number; firmadas_papel: number; firmadas: number;
  matriculas_nuevas: number; no_renueva: number; egresados: number;
  pct_avance_firmas: number; ultimo_movimiento: string | null;
  requiere_proceso: boolean; alumnos: number;
  accion_sugerida: string; semaforo: Semaforo;
}
export type Semaforo = 'rojo' | 'amarillo' | 'verde';
export interface TotalesMonitoreo {
  colegios: number; matriculados: number; por_confirmar: number; pendientes_firma: number;
  firmadas_clave_unica: number; firmadas_papel: number; firmadas: number; matriculas_nuevas: number;
  no_renueva: number; egresados: number; cursos_estructura: number; cursos_sin_capacidad: number;
  pct_avance_firmas: number; por_semaforo: Record<Semaforo, number>;
}
export interface Monitoreo {
  totales: TotalesMonitoreo;
  colegios: ColegioMonitoreo[];
  por_estado: Record<string, number>;
  sin_lista_sae: number;
  con_deficit: number;
}

export const ETIQUETA_ESTADO: Record<EstadoProceso, { texto: string; clase: string }> = {
  no_iniciado: { texto: 'No iniciado', clase: 'bg-gray-100 text-gray-700 border-gray-300' },
  en_configuracion: { texto: 'En configuración', clase: 'bg-yellow-50 text-yellow-800 border-yellow-200' },
  activo: { texto: 'Activo', clase: 'bg-green-50 text-green-800 border-green-200' },
  cerrado: { texto: 'Cerrado', clase: 'bg-blue-50 text-blue-800 border-blue-200' },
};
export const ETIQUETA_ESTADO_GRADO: Record<EstadoGrado, { texto: string; clase: string }> = {
  deficit: { texto: 'Déficit de cupos', clase: 'bg-red-50 text-red-800 border-red-200' },
  holgura_excesiva: { texto: 'Cupos de sobra', clase: 'bg-yellow-50 text-yellow-800 border-yellow-200' },
  equilibrado: { texto: 'Equilibrado', clase: 'bg-green-50 text-green-800 border-green-200' },
  sin_oferta: { texto: 'Sin cursos', clase: 'bg-red-50 text-red-800 border-red-200' },
  sin_demanda: { texto: 'Sin demanda', clase: 'bg-gray-100 text-gray-700 border-gray-300' },
};
export const CLASE_NIVEL: Record<NivelAlerta, string> = {
  critica: 'bg-red-50 text-red-800 border-red-200',
  advertencia: 'bg-yellow-50 text-yellow-800 border-yellow-200',
  info: 'bg-blue-50 text-blue-800 border-blue-200',
};
export const ORDEN_NIVEL: Record<NivelAlerta, number> = { critica: 0, advertencia: 1, info: 2 };

const qsColegio = (colegio: string | number | undefined | null) => (colegio ? `&establecimiento_id=${colegio}` : '');

/** Estado y checklist del proceso anual de un colegio. Sin colegio (nivel central sin selección) no consulta. */
export const useEstadoProceso = (colegio: string | number | undefined | null, requiereColegio: boolean, anio = ANIO_PROCESO) => {
  const [estado, setEstado] = useState<EstadoProcesoColegio | null>(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (requiereColegio && !colegio) { setEstado(null); return; }
    let vigente = true;
    setCargando(true);
    setError('');
    llamarApi<EstadoProcesoColegio>(`/proceso-anual/estado?anio=${anio}${qsColegio(colegio)}`)
      .then((d) => { if (vigente) setEstado(d); })
      .catch((e: any) => { if (vigente) { setEstado(null); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [colegio, requiereColegio, anio, version]);
  const recargar = useCallback(() => setVersion((v) => v + 1), []);
  return { estado, cargando, error, recargar };
};

/** Colegio seleccionado en el Layout (vacío para el perfil de colegio: el servidor usa el propio). */
export const useColegioLayout = (): string => {
  const ctx = useOutletContext<{ colegioSeleccionado?: string }>() || {};
  return ctx.colegioSeleccionado || '';
};

/** Acciones del Director/a sobre el proceso: iniciar, activar, SAE no aplica, estructura, reasignar y repitente. */
export const useAccionesProceso = (colegio: string | number | undefined | null, anio = ANIO_PROCESO) => {
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState('');
  const [mensaje, setMensaje] = useState('');
  const sufijo = colegio ? `?establecimiento_id=${colegio}` : '';
  const ejecutar = useCallback(async <T,>(ruta: string, cuerpo: unknown, textoOk: string, metodo = 'POST'): Promise<T | null> => {
    setTrabajando(true);
    setError('');
    setMensaje('');
    try {
      const r = await llamarApi<T>(`/proceso-anual${ruta}${sufijo}`, { metodo, cuerpo });
      if (textoOk) setMensaje(textoOk);
      return r;
    } catch (e: any) {
      setError(e.message);
      return null;
    } finally {
      setTrabajando(false);
    }
  }, [sufijo]);
  const iniciar = () => ejecutar('/iniciar', { anio }, 'Proceso iniciado.');
  const activar = () => ejecutar('/activar', { anio }, 'El proceso quedó activo.');
  const saeNoAplica = (motivo: string) => ejecutar('/sae-no-aplica', { anio, motivo }, 'Paso SAE declarado como no aplica.');
  const guardarEstructura = (filas: FilaPropuesta[], confirmar: boolean, motivo?: string, reasignaciones: ReasignacionQuitar[] = []) =>
    ejecutar<{ guardadas: number; confirmada: boolean; estado: EstadoProceso }>('/estructura', {
      anio, confirmar, motivo: motivo || undefined, reasignaciones,
      filas: filas.map((f) => ({
        cod_tipo_ensenanza: f.cod_tipo_ensenanza, cod_grado: f.cod_grado, letra: f.letra, curso_etiqueta: f.curso_etiqueta,
        reconocimiento_oficial: f.reconocimiento_oficial,
        rex_reconocimiento_numero: f.rex_reconocimiento_numero || null,
        rex_reconocimiento_fecha: f.rex_reconocimiento_fecha || null,
        capacidad_autorizada: f.capacidad_autorizada,
        observaciones: f.observaciones || null,
      })),
    }, confirmar ? 'Estructura confirmada.' : 'Borrador guardado.', 'PUT');
  const reasignar = (cod_tipo_ensenanza: number, cod_grado: number, letra_origen: string, letra_destino: string, confirmar: boolean) =>
    ejecutar<{ aplicado: boolean; cantidad: number; curso_destino: string }>('/reasignar', {
      anio, cod_tipo_ensenanza, cod_grado, letra_origen, letra_destino, confirmar,
    }, '');
  const repitente = (idMatricula: number) => ejecutar(`/matricula/${idMatricula}/repitente`, undefined, 'Marcado como repitente.');
  return { trabajando, error, mensaje, setError, setMensaje, iniciar, activar, saeNoAplica, guardarEstructura, reasignar, repitente };
};

/** Propuesta de estructura (precargada desde el año anterior) y proyección del colegio. Acotados por curso: 403. */
export const useProyeccionColegio = (colegio: string | number | undefined | null, anio = ANIO_PROCESO) => {
  const [propuesta, setPropuesta] = useState<Propuesta | null>(null);
  const [proyeccion, setProyeccion] = useState<Proyeccion | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const [errorProyeccion, setErrorProyeccion] = useState('');
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    setErrorProyeccion('');
    const q = `?anio=${anio}${qsColegio(colegio)}`;
    Promise.all([
      llamarApi<Propuesta>(`/proceso-anual/propuesta${q}`)
        .then((d) => { if (vigente) setPropuesta(d); })
        .catch((e: any) => { if (vigente) { setPropuesta(null); setError(e.message); } }),
      llamarApi<Proyeccion>(`/proceso-anual/proyeccion${q}`)
        .then((d) => { if (vigente) setProyeccion(d); })
        .catch((e: any) => { if (vigente) { setProyeccion(null); setErrorProyeccion(e.message); } }),
    ]).finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [colegio, anio, version]);
  const recargar = useCallback(() => setVersion((v) => v + 1), []);
  return { propuesta, proyeccion, cargando, error, errorProyeccion, recargar };
};

export type ClaveOrden = 'semaforo' | 'nombre' | 'estado' | 'estructura' | 'activacion' | 'sae' | 'cursos' | 'sin_capacidad' | 'proyectados' | 'nuevos_sae' | 'avance_proyectado' | 'ocupacion' | 'matriculados'
  | 'por_confirmar' | 'pendientes' | 'firmadas_cu' | 'firmadas_papel' | 'nuevas' | 'no_renueva' | 'egresados' | 'avance' | 'movimiento' | 'accion';
const ORDEN_SEMAFORO: Record<Semaforo, number> = { rojo: 0, amarillo: 1, verde: 2 };
const ORDEN_ESTADO: Record<EstadoProceso, number> = { no_iniciado: 0, en_configuracion: 1, activo: 2, cerrado: 3 };
const ORDEN_SAE = { pendiente: 0, cargada: 1, no_aplica: 2 } as const;
const VALOR_ORDEN: Record<ClaveOrden, (c: ColegioMonitoreo) => number | string> = {
  semaforo: (c) => ORDEN_SEMAFORO[c.semaforo], nombre: (c) => (c.nombre ?? '').toLowerCase(), estado: (c) => ORDEN_ESTADO[c.estado],
  estructura: (c) => (c.estructura_confirmada ? 1 : 0), activacion: (c) => c.fecha_activacion ?? '', sae: (c) => ORDEN_SAE[c.sae],
  cursos: (c) => c.cursos_estructura, sin_capacidad: (c) => c.cursos_sin_capacidad, proyectados: (c) => c.proyectados,
  nuevos_sae: (c) => c.nuevos_sae_pendientes ?? -1, avance_proyectado: (c) => c.pct_avance_proyectado ?? -1, ocupacion: (c) => c.pct_ocupacion ?? -1, matriculados: (c) => c.matriculados,
  por_confirmar: (c) => c.por_confirmar, pendientes: (c) => c.pendientes_firma, firmadas_cu: (c) => c.firmadas_clave_unica,
  firmadas_papel: (c) => c.firmadas_papel, nuevas: (c) => c.matriculas_nuevas, no_renueva: (c) => c.no_renueva, egresados: (c) => c.egresados,
  avance: (c) => c.pct_avance_firmas, movimiento: (c) => c.ultimo_movimiento ?? '', accion: (c) => c.accion_sugerida.toLowerCase(),
};
/** Ordena una copia de la lista; a igual valor, por nombre. */
export const ordenarColegios = (lista: ColegioMonitoreo[], clave: ClaveOrden, asc: boolean): ColegioMonitoreo[] => {
  const valor = VALOR_ORDEN[clave];
  const signo = asc ? 1 : -1;
  return [...lista].sort((a, b) => {
    const va = valor(a), vb = valor(b);
    if (va < vb) return -signo;
    if (va > vb) return signo;
    return (a.nombre ?? '').localeCompare(b.nombre ?? '');
  });
};
/** Totales de la lista mostrada (misma regla del servidor: avance = firmadas / (por confirmar + pendientes + firmadas)). */
export const totalizarColegios = (lista: ColegioMonitoreo[]) => {
  const suma = (f: (c: ColegioMonitoreo) => number) => lista.reduce((t, c) => t + f(c), 0);
  const firmadas = suma((c) => c.firmadas);
  const total = suma((c) => c.por_confirmar) + suma((c) => c.pendientes_firma) + firmadas;
  return {
    colegios: lista.length, matriculados: suma((c) => c.matriculados), por_confirmar: suma((c) => c.por_confirmar),
    pendientes_firma: suma((c) => c.pendientes_firma), firmadas_clave_unica: suma((c) => c.firmadas_clave_unica),
    firmadas_papel: suma((c) => c.firmadas_papel), firmadas, matriculas_nuevas: suma((c) => c.matriculas_nuevas),
    no_renueva: suma((c) => c.no_renueva), egresados: suma((c) => c.egresados), cursos_sin_capacidad: suma((c) => c.cursos_sin_capacidad),
    pct_avance_firmas: total > 0 ? Math.round((firmadas / total) * 1000) / 10 : 0,
    por_semaforo: {
      rojo: lista.filter((c) => c.semaforo === 'rojo').length, amarillo: lista.filter((c) => c.semaforo === 'amarillo').length,
      verde: lista.filter((c) => c.semaforo === 'verde').length,
    },
  };
};

/** Monitoreo del proceso anual para el nivel central (solo lectura): una fila por establecimiento, con filtros, orden y exportacion. */
export const useMonitoreoProcesoAnual = () => {
  const [anio, setAnio] = useState(ANIO_PROCESO);
  const [texto, setTexto] = useState('');
  const [estado, setEstado] = useState<EstadoProceso | ''>('');
  const [semaforo, setSemaforo] = useState<Semaforo | ''>('');
  const [soloAlertas, setSoloAlertas] = useState(false);
  const [orden, setOrden] = useState<{ clave: ClaveOrden; asc: boolean }>({ clave: 'semaforo', asc: true });
  const [datos, setDatos] = useState<Monitoreo | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const { descargar, error: errorDescarga } = useDescarga();
  const qs = useCallback(() => new URLSearchParams({ anio: String(anio) }).toString(), [anio]);
  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    llamarApi<Monitoreo>(`/proceso-anual/monitoreo?${qs()}`)
      .then((d) => { if (vigente) setDatos(d); })
      .catch((e: any) => { if (vigente) { setDatos(null); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [qs]);
  const buscado = texto.trim().toLowerCase();
  const filtrados = (datos?.colegios ?? []).filter((c) =>
    (!estado || c.estado === estado) && (!semaforo || c.semaforo === semaforo) && (!soloAlertas || c.alertas.critica > 0) &&
    (!buscado || `${c.rbd ?? ''} ${c.nombre ?? ''}`.toLowerCase().includes(buscado)));
  const colegios = ordenarColegios(filtrados, orden.clave, orden.asc);
  const totales = totalizarColegios(filtrados);
  const ordenarPor = (clave: ClaveOrden) => setOrden((o) => (o.clave === clave ? { clave, asc: !o.asc } : { clave, asc: true }));
  const exportar = () => descargar(`/proceso-anual/monitoreo/exportar?${qs()}`, `Proceso_anual_${anio}.xlsx`);
  return {
    anio, setAnio, texto, setTexto, estado, setEstado, semaforo, setSemaforo, soloAlertas, setSoloAlertas, orden, ordenarPor,
    datos, colegios, totales, cargando, error, errorDescarga, exportar,
  };
};
