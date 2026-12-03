import { useCallback, useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { llamarApi } from '../../usuarios/api';

export type SemaforoOferta = 'sin_datos' | 'sin_reconocimiento' | 'sobre_capacidad' | 'en_capacidad' | 'ok';

export interface FilaOferta {
  cod_tipo_ensenanza: number;
  cod_grado: number;
  letra: string;
  curso_etiqueta: string;
  reconocimiento_oficial: boolean | null;
  rex_reconocimiento_numero: string | null;
  rex_reconocimiento_fecha: string | null;
  capacidad_autorizada: number | null;
  cupos_ofrecidos: number | null;
  observaciones: string | null;
  matriculados: number;
  en_proceso: number;
  vacantes: number | null;
  semaforo: SemaforoOferta;
}

interface RespuestaOferta {
  anio: number;
  id_establecimiento: number;
  puede_escribir: boolean;
  filas: FilaOferta[];
}

export const ETIQUETA_SEMAFORO: Record<SemaforoOferta, { texto: string; clase: string }> = {
  sin_datos: { texto: 'Sin datos', clase: 'bg-gray-100 text-gray-700 border-gray-300' },
  sin_reconocimiento: { texto: 'Sin reconocimiento oficial', clase: 'bg-red-50 text-red-800 border-red-200' },
  sobre_capacidad: { texto: 'Sobre capacidad', clase: 'bg-red-50 text-red-800 border-red-200' },
  en_capacidad: { texto: 'En capacidad', clase: 'bg-yellow-50 text-yellow-800 border-yellow-200' },
  ok: { texto: 'Con cupos', clase: 'bg-green-50 text-green-800 border-green-200' },
};

/** Oferta educativa del colegio seleccionado: grilla editable por curso (Director/a y TI) o de solo lectura. */
export const useOfertaColegio = () => {
  const { colegioSeleccionado } = useOutletContext<{ colegioSeleccionado: string }>();
  const [anio, setAnio] = useState(2027);
  const [filas, setFilas] = useState<FilaOferta[]>([]);
  const [puedeEscribir, setPuedeEscribir] = useState(false);
  const [cargando, setCargando] = useState(true);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState('');
  const [mensaje, setMensaje] = useState('');
  const [version, setVersion] = useState(0);

  const qsColegio = colegioSeleccionado ? `&establecimiento_id=${colegioSeleccionado}` : '';
  const qsColegioSolo = colegioSeleccionado ? `?establecimiento_id=${colegioSeleccionado}` : '';

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError('');
    llamarApi<RespuestaOferta>(`/oferta?anio=${anio}${qsColegio}`)
      .then((d) => { if (vigente) { setFilas(d.filas); setPuedeEscribir(d.puede_escribir); } })
      .catch((e: any) => { if (vigente) { setFilas([]); setError(e.message); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [anio, qsColegio, version]);

  const cambiar = useCallback((indice: number, cambios: Partial<FilaOferta>) => {
    setMensaje('');
    setFilas((prev) => prev.map((f, i) => (i === indice ? { ...f, ...cambios } : f)));
  }, []);

  const guardar = async () => {
    setGuardando(true);
    setError('');
    setMensaje('');
    try {
      const cuerpo = {
        anio,
        // Solo se guardan los cursos que tienen algun dato registrado: un curso sin datos sigue "sin datos".
        filas: filas
          .filter((f) => f.reconocimiento_oficial !== null || f.capacidad_autorizada !== null || f.cupos_ofrecidos !== null
            || !!f.rex_reconocimiento_numero || !!f.observaciones)
          .map((f) => ({
            cod_tipo_ensenanza: f.cod_tipo_ensenanza, cod_grado: f.cod_grado, letra: f.letra, curso_etiqueta: f.curso_etiqueta,
            reconocimiento_oficial: f.reconocimiento_oficial,
            rex_reconocimiento_numero: f.rex_reconocimiento_numero || null,
            rex_reconocimiento_fecha: f.rex_reconocimiento_fecha || null,
            capacidad_autorizada: f.capacidad_autorizada, cupos_ofrecidos: f.cupos_ofrecidos,
            observaciones: f.observaciones || null,
          })),
      };
      await llamarApi(`/oferta${qsColegioSolo}`, { metodo: 'PUT', cuerpo });
      setMensaje('Oferta educativa guardada.');
      setVersion((v) => v + 1);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setGuardando(false);
    }
  };

  const copiarAnioAnterior = async () => {
    setGuardando(true);
    setError('');
    setMensaje('');
    try {
      const r = await llamarApi<{ copiadas: number; anio_origen: number }>(
        `/oferta/copiar-anio-anterior${qsColegioSolo}`, { metodo: 'POST', cuerpo: { anio } },
      );
      setMensaje(r.copiadas > 0
        ? `Se copiaron ${r.copiadas} curso(s) desde ${r.anio_origen}. Revise los datos antes de darlos por vigentes.`
        : `No hay cursos de ${r.anio_origen} por copiar.`);
      setVersion((v) => v + 1);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setGuardando(false);
    }
  };

  return {
    anio, setAnio, filas, puedeEscribir, cargando, guardando, error, mensaje, cambiar, guardar, copiarAnioAnterior,
    colegioSeleccionado,
  };
};
