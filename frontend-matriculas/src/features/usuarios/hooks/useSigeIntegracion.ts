import { useCallback, useEffect, useRef, useState } from 'react';
import { useToast } from '../../../components/Toast';
import { llamarApi } from '../api';
import type { CursoSige, EstadoSige, FilaBitacoraSige, ResultadoEnvioSige } from '../api';

/** Estado y acciones de la integración SIGE (solo TI). Los errores 502/503 del servidor se muestran como texto. */
export const useSigeIntegracion = () => {
  const { toast: toastCtx } = useToast();
  const toastRef = useRef(toastCtx);
  toastRef.current = toastCtx;

  const [estado, setEstado] = useState<EstadoSige | null>(null);
  const [errorEstado, setErrorEstado] = useState('');
  const [bitacora, setBitacora] = useState<FilaBitacoraSige[]>([]);
  const [errorBitacora, setErrorBitacora] = useState('');
  const [cursos, setCursos] = useState<CursoSige[]>([]);
  const [probando, setProbando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [consultando, setConsultando] = useState<number | null>(null);
  const [mensajeProbar, setMensajeProbar] = useState<{ ok: boolean; texto: string } | null>(null);
  const [resultado, setResultado] = useState<ResultadoEnvioSige | null>(null);
  const [errorEnvio, setErrorEnvio] = useState('');

  const cargarEstado = useCallback(async () => {
    setErrorEstado('');
    try {
      setEstado(await llamarApi<EstadoSige>('/sige/estado'));
    } catch (e) {
      setErrorEstado(e instanceof Error ? e.message : 'No se pudo cargar el estado de la integración.');
    }
  }, []);

  const cargarBitacora = useCallback(async () => {
    setErrorBitacora('');
    try {
      setBitacora(await llamarApi<FilaBitacoraSige[]>('/sige/bitacora?limit=50'));
    } catch (e) {
      setBitacora([]);
      setErrorBitacora(e instanceof Error ? e.message : 'No se pudo cargar la bitácora.');
    }
  }, []);

  useEffect(() => {
    cargarEstado();
    cargarBitacora();
  }, [cargarEstado, cargarBitacora]);

  const cargarCursos = useCallback(async (idEstablecimiento: string) => {
    setCursos([]);
    if (!idEstablecimiento) return;
    try {
      const anio = new Date().getFullYear();
      setCursos(await llamarApi<CursoSige[]>(`/academico/cursos?anio=${anio}&establecimiento_id=${idEstablecimiento}`));
    } catch {
      setCursos([]);
    }
  }, []);

  const probarConexion = async () => {
    setProbando(true);
    setMensajeProbar(null);
    try {
      await llamarApi('/sige/probar-semilla', { metodo: 'POST' });
      setMensajeProbar({ ok: true, texto: 'Conexión correcta: SIGE entregó una semilla.' });
    } catch (e) {
      setMensajeProbar({ ok: false, texto: e instanceof Error ? e.message : 'No se pudo probar la conexión.' });
    } finally {
      setProbando(false);
    }
  };

  const enviarAsistencia = async (fecha: string, idEstablecimiento: string, idCurso: string) => {
    setEnviando(true);
    setErrorEnvio('');
    setResultado(null);
    try {
      const cuerpo = idCurso
        ? { fecha, id_curso: Number(idCurso) }
        : { fecha, establecimiento_id: Number(idEstablecimiento) };
      const r = await llamarApi<ResultadoEnvioSige>('/sige/asistencia/enviar', { metodo: 'POST', cuerpo });
      setResultado(r);
      toastRef.current.success('Envío realizado. Revise el resultado y la bitácora.');
    } catch (e) {
      setErrorEnvio(e instanceof Error ? e.message : 'No se pudo enviar la asistencia.');
    } finally {
      setEnviando(false);
      cargarBitacora();
    }
  };

  const consultarReporte = async (idEnvio: number) => {
    setConsultando(idEnvio);
    try {
      const r = await llamarApi<{ glosa: string }>(`/sige/asistencia/reporte/${idEnvio}`);
      toastRef.current.success(r.glosa);
    } catch (e) {
      toastRef.current.error(e instanceof Error ? e.message : 'No se pudo consultar el reporte.');
    } finally {
      setConsultando(null);
      cargarBitacora();
    }
  };

  return {
    estado, errorEstado, cargarEstado, bitacora, errorBitacora, cargarBitacora, cursos, cargarCursos,
    probando, probarConexion, mensajeProbar, enviando, enviarAsistencia, resultado, errorEnvio,
    consultando, consultarReporte,
  };
};
