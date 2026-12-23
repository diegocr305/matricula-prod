import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';
import { validarRun } from '../../../utils/rut';

export type EstadoSae = 'continua' | 'nuevo' | 'se_va' | 'desconocido';
/** 'declarar': no figura en la lista SAE pero la etapa «Anótate en la lista» permite matricular con la declaración del colegio. */
export type AccionSae = 'permitir' | 'advertir' | 'bloquear' | 'declarar';

export interface GradoSae {
  cod_tipo_ensenanza: number | null;
  cod_grado: number | null;
  texto: string | null;
  jornada: string | null;
}

export interface ExcepcionResumen { id: number; estado: 'solicitada' | 'autorizada' | 'rechazada' | 'usada' }

/** Respuesta de GET /sae/evaluar (sin contactos). */
export interface EvaluacionSae {
  lista_cargada: boolean;
  accion: AccionSae;
  codigo: string;
  mensaje: string;
  avisos: string[];
  estado_sae: EstadoSae | null;
  nombre_sae: string | null;
  grado_sugerido: GradoSae | null;
  excepcion: ExcepcionResumen | null;
  /** Aviso de edad (solo informativo, nunca bloquea): edad al 31 de marzo lejos de la esperada para el curso. */
  aviso_edad?: { edad: number; esperada: number; mensaje: string } | null;
  /** Colegio con lista SAE y alumno nuevo que no figura en ella (etapa «Anótate en la lista» activa): debe aceptar la declaracion de admision (steering 27). */
  requiere_declaracion_admision?: boolean;
  declaracion_admision?: TextosDeclaracionAdmision | null;
}
/** Texto y version vigentes de la declaracion (los define el servidor; {nombre} y {run} se completan en pantalla). */
export interface TextosDeclaracionAdmision {
  version: string;
  texto_anotate: string;
  texto_fuera_proceso: string;
  /** Excepcion tras el cierre del SAE: matricula ya registrada en papel antes del cierre. */
  texto_registro_papel?: string;
  motivo_min: number;
  motivo_max: number;
}

/** Respuesta de GET /sae/precarga (unica salida de contactos del apoderado). */
export interface PrecargaSae {
  lista_no_cargada?: boolean;
  aplica: boolean;
  estado_sae?: EstadoSae;
  ya_existe_en_rgm?: boolean;
  nombre_completo?: string;
  grado?: GradoSae;
  nombre_sugerido?: { nombres: string; apellido_paterno: string; apellido_materno: string };
  apoderado?: {
    nombre_completo: string;
    nombre_sugerido: { nombres: string; apellido_paterno: string; apellido_materno: string };
    celular: string | null;
    email: string | null;
  };
  origen?: string;
}

export interface ExcepcionSae {
  id: number;
  run: string;
  nombre_alumno: string | null;
  estado_sae: string | null;
  estado: 'solicitada' | 'autorizada' | 'rechazada' | 'usada';
  motivo: string;
  motivo_rechazo: string | null;
  id_matricula: number | null;
  creada_en: string | null;
  resuelta_en: string | null;
  solicitante: string | null;
}

export interface ItemListaSae { run: string; nombre: string; curso?: string | null }

export interface ResumenColegioSae {
  lista_no_cargada?: boolean;
  anio: number;
  id_establecimiento: number;
  carga?: { id_carga: number; archivo: string; cargada_en: string | null; total: number; invalidas: number };
  conteos?: {
    continua: number; nuevo: number; se_va: number; desconocido: number;
    ya_matriculados_o_renovados: number; nuevos_pendientes: number; se_va_con_prematricula_abierta: number;
    continua_sin_prematricula: number; prematriculas_fuera_de_lista: number;
  };
  listas?: Record<string, ItemListaSae[]>;
}

export interface FilaColegioSae {
  id_establecimiento: number; rbd: string; colegio: string;
  total: number; continua: number; nuevo: number; se_va: number; desconocido: number; cargada_en: string | null;
}
export interface ResumenCentralSae { lista_no_cargada?: boolean; anio: number; colegios?: FilaColegioSae[] }

export interface CargaPrevia {
  rbd: string; anio: number; nombre_colegio: string;
  resumen: { total: number; continua: number; nuevo: number; se_va: number; desconocido: number; invalidas: number; estados_desconocidos?: string[] };
  invalidas: { fila: number; run: string | null; motivo: string }[];
  id_establecimiento: number; colegio: string;
  sin_cambios: boolean; reemplaza_lista: boolean; aplicado: boolean;
  advertencias?: string[]; id_carga?: number;
}

export const etiquetaEstadoSae: Record<string, string> = {
  continua: 'Continúa', nuevo: 'Nuevo', se_va: 'Se va', desconocido: 'Estado no reconocido',
};

/** Clave comparable de un RUN/IPE: solo alfanumericos en mayuscula. */
export const claveRunSae = (r?: string | null): string => String(r ?? '').replace(/[^0-9kK]/g, '').toUpperCase();

export const estaBloqueadoSae = (e: EvaluacionSae | null | undefined): boolean => e?.accion === 'bloquear';

export const consulta = (p: Record<string, string | number | null | undefined>): string => {
  const q = new URLSearchParams();
  Object.entries(p).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') q.append(k, String(v)); });
  return q.toString();
};

interface ParamsEvaluacion {
  rut: string;
  anio: number | string;
  idEstablecimiento?: number | string | null;
  codGrado?: number | string | null;
  codTipo?: number | string | null;
  /** true solo en matricula nueva: el servidor bloquea si el nivel elegido difiere del SAE. */
  validarNivel?: boolean;
  /** false = no consulta (p. ej. aun no hay RUN). */
  activo?: boolean;
}

/**
 * Evalua el RUN contra la lista SAE (GET /sae/evaluar). No consulta con un RUN invalido (el servidor responde 422)
 * y tolera cualquier fallo de red o de servidor: sin evaluacion se mantiene el comportamiento anterior,
 * porque el servidor vuelve a validar al guardar.
 */
export const useEvaluacionSae = ({ rut, anio, idEstablecimiento, codGrado, codTipo, validarNivel = false, activo = true }: ParamsEvaluacion) => {
  const [evaluacion, setEvaluacion] = useState<EvaluacionSae | null>(null);
  const [cargando, setCargando] = useState(false);
  const [version, setVersion] = useState(0);
  const refrescar = useCallback(() => setVersion(v => v + 1), []);
  const rutLimpio = (rut || '').trim();
  const anioNum = Number(anio);

  useEffect(() => {
    if (!activo || !rutLimpio || !validarRun(rutLimpio) || !anioNum) {
      setEvaluacion(null);
      setCargando(false);
      return;
    }
    let vigente = true;
    setCargando(true);
    const t = setTimeout(() => {
      llamarApi<EvaluacionSae>(`/sae/evaluar?${consulta({
        rut: rutLimpio, anio: anioNum, establecimiento_id: idEstablecimiento || undefined,
        cod_grado: codGrado || undefined, cod_tipo_ensenanza: codTipo || undefined,
        validar_nivel: validarNivel ? 'true' : undefined,
      })}`)
        .then(d => { if (vigente) setEvaluacion(d); })
        .catch(() => { if (vigente) setEvaluacion(null); })
        .finally(() => { if (vigente) setCargando(false); });
    }, 350);
    return () => { vigente = false; clearTimeout(t); };
  }, [activo, rutLimpio, anioNum, idEstablecimiento, codGrado, codTipo, validarNivel, version]);

  return { evaluacion, cargando, refrescar };
};

/** Precarga del alumno nuevo desde el SAE (GET /sae/precarga). Solo cuando `activo`. */
export const usePrecargaSae = (rut: string, anio: number | string, idEstablecimiento: number | string | null | undefined, activo: boolean) => {
  const [precarga, setPrecarga] = useState<PrecargaSae | null>(null);
  const rutLimpio = (rut || '').trim();
  const anioNum = Number(anio);
  useEffect(() => {
    if (!activo || !rutLimpio || !validarRun(rutLimpio) || !anioNum) { setPrecarga(null); return; }
    let vigente = true;
    llamarApi<PrecargaSae>(`/sae/precarga?${consulta({ rut: rutLimpio, anio: anioNum, establecimiento_id: idEstablecimiento || undefined })}`)
      .then(d => { if (vigente) setPrecarga(d); })
      .catch(() => { if (vigente) setPrecarga(null); });
    return () => { vigente = false; };
  }, [activo, rutLimpio, anioNum, idEstablecimiento]);
  return precarga;
};

/** Excepciones del colegio y alumnos que se van con pre-matricula abierta, para la grilla de Admision Escolar. */
export const useSaeGrilla = (anio: number, idEstablecimiento: string | number | null | undefined, puedeAutorizar: boolean) => {
  const [excepciones, setExcepciones] = useState<ExcepcionSae[]>([]);
  const [seVa, setSeVa] = useState<Set<string>>(new Set());
  const [version, setVersion] = useState(0);
  const recargar = useCallback(() => setVersion(v => v + 1), []);

  useEffect(() => {
    if (!anio || !idEstablecimiento) { setExcepciones([]); setSeVa(new Set()); return; }
    let vigente = true;
    const est = Number(idEstablecimiento);
    llamarApi<{ excepciones: ExcepcionSae[] }>(`/sae/excepciones?${consulta({ anio, establecimiento_id: est })}`)
      .then(d => { if (vigente) setExcepciones(d.excepciones ?? []); })
      .catch(() => { if (vigente) setExcepciones([]); });
    if (puedeAutorizar) {
      llamarApi<ResumenColegioSae>(`/sae/resumen?${consulta({ anio, establecimiento_id: est })}`)
        .then(d => {
          if (!vigente) return;
          const lista = d.listas?.se_va_con_prematricula_abierta ?? [];
          setSeVa(new Set(lista.map(i => claveRunSae(i.run))));
        })
        .catch(() => { if (vigente) setSeVa(new Set()); });
    } else {
      setSeVa(new Set());
    }
    return () => { vigente = false; };
  }, [anio, idEstablecimiento, puedeAutorizar, version]);

  return { excepciones, seVa, recargar };
};
