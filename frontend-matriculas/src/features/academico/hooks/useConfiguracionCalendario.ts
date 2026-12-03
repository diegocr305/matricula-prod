import { useCallback, useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { llamarApi } from '../../usuarios/api';

export interface RegimenColegio {
  anio: number;
  id_establecimiento: number;
  configurado: boolean;
  regimen: 'semestral' | 'trimestral';
  con_jec: boolean;
  epja: boolean;
  receso_invierno_trimestral: boolean;
  rex_numero: string | null;
}

export interface DiaCalendario {
  fecha: string;
  lectivo: boolean;
  tipo: string | null;
  etiqueta: string;
  descripcion: string | null;
}

export interface Modificacion {
  id: number;
  fecha: string;
  cod_tipo_ensenanza: number | null;
  cod_grado: number | null;
  letra: string | null;
  trabajado: boolean;
  motivo: string | null;
  rex_numero: string;
  rex_fecha: string | null;
}

export interface RecuperacionSuspension {
  id: number;
  fecha_recuperacion: string;
  observacion: string | null;
  realizada: boolean;
}
export type EstadoSuspension = 'en_tramite' | 'autorizada' | 'rechazada';
export interface Suspension {
  id: number;
  fecha: string;
  cod_tipo_ensenanza: number | null;
  cod_grado: number | null;
  letra: string | null;
  motivo: string;
  oficio_numero: string;
  oficio_fecha: string;
  estado: EstadoSuspension;
  rex_numero: string | null;
  rex_fecha: string | null;
  motivo_rechazo: string | null;
  dias_transcurridos: number;
  atrasada: boolean;
  fuera_de_plazo_solicitud: boolean;
  recuperaciones: RecuperacionSuspension[];
}
export interface NuevaSuspension {
  fecha: string;
  cod_tipo_ensenanza: number | null;
  cod_grado: number | null;
  letra: string;
  motivo: string;
  oficio_numero: string;
  oficio_fecha: string;
}
export interface CalendarioColegio {
  anio: number;
  regimen: RegimenColegio;
  inicio_clases: string | null;
  dias_no_lectivos_o_especiales: DiaCalendario[];
  dias_trabajados_por_mes: Record<string, number>;
  dias_trabajados_total: number;
  modificaciones: Modificacion[];
  suspensiones: Suspension[];
}

export interface CursoAcademico {
  id_curso: number;
  anio: number;
  cod_tipo_ensenanza: number;
  cod_grado: number;
  letra: string;
  curso_etiqueta: string;
  jornada: number | null;
  jornada_texto: string | null;
  run_profesor_jefe: string | null;
  nombre_profesor_jefe: string | null;
}

export interface NuevaModificacion {
  fecha: string;
  trabajado: boolean;
  cod_tipo_ensenanza: number | null;
  cod_grado: number | null;
  letra: string;
  motivo: string;
  rex_numero: string;
  rex_fecha: string;
}

/** Calendario, régimen, modificaciones y cursos del colegio seleccionado (el de la sesión, o el elegido por SLEP). */
export const useConfiguracionCalendario = () => {
  const { colegioSeleccionado } = useOutletContext<{ colegioSeleccionado: string }>();
  const [anio, setAnio] = useState(2027);
  const [calendario, setCalendario] = useState<CalendarioColegio | null>(null);
  const [cursos, setCursos] = useState<CursoAcademico[]>([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const [errorCursos, setErrorCursos] = useState('');

  const qs = useCallback(
    (extra: Record<string, string | number> = {}) => {
      const p = new URLSearchParams({ anio: String(anio) });
      if (colegioSeleccionado) p.append('establecimiento_id', colegioSeleccionado);
      Object.entries(extra).forEach(([k, v]) => p.append(k, String(v)));
      return p.toString();
    },
    [anio, colegioSeleccionado],
  );

  const cargar = useCallback(async () => {
    setCargando(true);
    setError('');
    setErrorCursos('');
    try {
      setCalendario(await llamarApi<CalendarioColegio>(`/academico/calendario?${qs()}`));
    } catch (e: any) {
      setCalendario(null);
      setError(e.message);
    }
    try {
      setCursos(await llamarApi<CursoAcademico[]>(`/academico/cursos?${qs()}`));
    } catch (e: any) {
      setCursos([]);
      setErrorCursos(e.message);
    }
    setCargando(false);
  }, [qs]);

  useEffect(() => { cargar(); }, [cargar]);

  const guardarRegimen = async (r: Pick<RegimenColegio, 'regimen' | 'con_jec' | 'epja' | 'receso_invierno_trimestral'> & { rex_numero: string }) => {
    await llamarApi(`/academico/regimen?${qs()}`, { metodo: 'PUT', cuerpo: { ...r, rex_numero: r.rex_numero || null } });
    await cargar();
  };

  const agregarModificacion = async (m: NuevaModificacion) => {
    await llamarApi(`/academico/calendario/modificaciones?${qs().replace(/anio=\d+&?/, '')}`, {
      metodo: 'POST',
      cuerpo: {
        anio, fecha: m.fecha, trabajado: m.trabajado, cod_tipo_ensenanza: m.cod_tipo_ensenanza,
        cod_grado: m.cod_grado, letra: m.letra.trim() || null, motivo: m.motivo.trim() || null,
        rex_numero: m.rex_numero.trim(), rex_fecha: m.rex_fecha || null,
      },
    });
    await cargar();
  };

  const eliminarModificacion = async (id: number) => {
    await llamarApi(`/academico/calendario/modificaciones/${id}`, { metodo: 'DELETE' });
    await cargar();
  };

  const rutaSuspensiones = (sufijo = '') =>
    `/suspensiones${sufijo}${colegioSeleccionado && sufijo === '' ? `?establecimiento_id=${colegioSeleccionado}` : ''}`;
  const registrarSuspension = async (s: NuevaSuspension): Promise<{ fuera_de_plazo_solicitud: boolean }> => {
    const r = await llamarApi<{ id: number; fuera_de_plazo_solicitud: boolean }>(rutaSuspensiones(), {
      metodo: 'POST',
      cuerpo: {
        anio, fecha: s.fecha, cod_tipo_ensenanza: s.cod_tipo_ensenanza, cod_grado: s.cod_grado,
        letra: s.letra.trim() || null, motivo: s.motivo.trim(), oficio_numero: s.oficio_numero.trim(),
        oficio_fecha: s.oficio_fecha,
      },
    });
    await cargar();
    return r;
  };
  const completarSuspensionConRex = async (id: number, rex_numero: string, rex_fecha: string) => {
    await llamarApi(rutaSuspensiones(`/${id}/rex`), {
      metodo: 'POST', cuerpo: { rex_numero: rex_numero.trim(), rex_fecha: rex_fecha || null },
    });
    await cargar();
  };
  const rechazarSuspension = async (id: number, motivo_rechazo: string) => {
    await llamarApi(rutaSuspensiones(`/${id}/rechazo`), { metodo: 'POST', cuerpo: { motivo_rechazo: motivo_rechazo.trim() } });
    await cargar();
  };
  const eliminarSuspension = async (id: number) => {
    await llamarApi(rutaSuspensiones(`/${id}`), { metodo: 'DELETE' });
    await cargar();
  };
  const agregarRecuperacion = async (id: number, fecha_recuperacion: string, observacion: string) => {
    await llamarApi(rutaSuspensiones(`/${id}/recuperaciones`), {
      metodo: 'POST', cuerpo: { fecha_recuperacion, observacion: observacion.trim() || null },
    });
    await cargar();
  };
  const marcarRecuperacion = async (id: number, idRecuperacion: number, realizada: boolean) => {
    await llamarApi(rutaSuspensiones(`/${id}/recuperaciones/${idRecuperacion}`), { metodo: 'PUT', cuerpo: { realizada } });
    await cargar();
  };
  const eliminarRecuperacion = async (id: number, idRecuperacion: number) => {
    await llamarApi(rutaSuspensiones(`/${id}/recuperaciones/${idRecuperacion}`), { metodo: 'DELETE' });
    await cargar();
  };
  const guardarCurso = async (
    id: number, datos: { jornada: number | null; run_profesor_jefe: string; nombre_profesor_jefe: string },
  ) => {
    await llamarApi(`/academico/cursos/${id}`, {
      metodo: 'PUT',
      cuerpo: {
        jornada: datos.jornada,
        run_profesor_jefe: datos.run_profesor_jefe.trim() || null,
        nombre_profesor_jefe: datos.nombre_profesor_jefe.trim() || null,
      },
    });
    await cargar();
  };

  return {
    anio, setAnio, calendario, cursos, cargando, error, errorCursos, colegioSeleccionado,
    guardarRegimen, agregarModificacion, eliminarModificacion, guardarCurso,
    registrarSuspension, completarSuspensionConRex, rechazarSuspension, eliminarSuspension,
    agregarRecuperacion, marcarRecuperacion, eliminarRecuperacion,
  };
};
