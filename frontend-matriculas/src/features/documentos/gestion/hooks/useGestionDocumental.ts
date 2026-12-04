import { useCallback, useEffect, useState } from 'react';
import {
  BASE, llamarApi, mensajeError,
  type Acuerdo, type DetalleDocumento, type EventoDocumento, type PersonaColegio,
  type ResumenDocumento, type TipoDocumento,
} from '../api';

export function useListaDocumentos() {
  const [tipo, setTipo] = useState('');
  const [estado, setEstado] = useState('');
  const [texto, setTexto] = useState('');
  const [tipos, setTipos] = useState<TipoDocumento[]>([]);
  const [filas, setFilas] = useState<ResumenDocumento[]>([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    llamarApi<TipoDocumento[]>(`${BASE}/tipos`).then(setTipos).catch(() => setTipos([]));
  }, []);

  const cargar = useCallback(async () => {
    setCargando(true);
    setError('');
    try {
      const q = new URLSearchParams();
      if (tipo) q.set('tipo', tipo);
      if (estado) q.set('estado', estado);
      if (texto.trim()) q.set('texto', texto.trim());
      const s = q.toString();
      setFilas(await llamarApi<ResumenDocumento[]>(`${BASE}${s ? `?${s}` : ''}`));
    } catch (e) {
      setFilas([]);
      setError(mensajeError(e));
    } finally {
      setCargando(false);
    }
  }, [tipo, estado, texto]);

  useEffect(() => { void cargar(); }, [tipo, estado]); // eslint-disable-line react-hooks/exhaustive-deps

  return { tipo, setTipo, estado, setEstado, texto, setTexto, tipos, filas, cargando, error, cargar };
}

/** Carga un documento y expone cada accion del flujo. Cada accion refresca el detalle con la respuesta del servidor. */
export function useDetalleDocumento(id: number) {
  const [doc, setDoc] = useState<DetalleDocumento | null>(null);
  const [cargando, setCargando] = useState(true);
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [eventos, setEventos] = useState<EventoDocumento[]>([]);

  const cargar = useCallback(async () => {
    setCargando(true);
    setError('');
    try {
      const d = await llamarApi<DetalleDocumento>(`${BASE}/${id}`);
      setDoc(d);
      if (d.permisos?.ver_bitacora) {
        llamarApi<EventoDocumento[]>(`${BASE}/${id}/eventos`).then(setEventos).catch(() => setEventos([]));
      } else {
        setEventos([]);
      }
    } catch (e) {
      setDoc(null);
      setError(mensajeError(e));
    } finally {
      setCargando(false);
    }
  }, [id]);

  useEffect(() => { void cargar(); }, [cargar]);

  /** Ejecuta una accion; devuelve el resultado o lanza el error para que la pantalla decida (p. ej. firma). */
  const ejecutar = useCallback(async <T,>(ruta: string, metodo: string, cuerpo?: unknown, mensajeOk?: string): Promise<T> => {
    setTrabajando(true);
    setError('');
    setAviso('');
    try {
      const r = await llamarApi<T>(`${BASE}/${id}${ruta}`, { metodo, cuerpo });
      if (mensajeOk) setAviso(mensajeOk);
      return r;
    } finally {
      setTrabajando(false);
    }
  }, [id]);

  const accion = useCallback(async (ruta: string, metodo: string, cuerpo: unknown, mensajeOk: string): Promise<boolean> => {
    try {
      await ejecutar(ruta, metodo, cuerpo, mensajeOk);
      await cargar();
      return true;
    } catch (e) {
      setError(mensajeError(e));
      return false;
    }
  }, [ejecutar, cargar]);

  return { doc, setDoc, cargando, trabajando, error, setError, aviso, setAviso, eventos, cargar, ejecutar, accion };
}

export function usePersonasColegio() {
  const [firmantes, setFirmantes] = useState<PersonaColegio[]>([]);
  const [internos, setInternos] = useState<PersonaColegio[]>([]);
  useEffect(() => {
    llamarApi<PersonaColegio[]>(`${BASE}/firmantes-posibles`).then(setFirmantes).catch(() => setFirmantes([]));
    llamarApi<PersonaColegio[]>(`${BASE}/destinatarios-internos`).then(setInternos).catch(() => setInternos([]));
  }, []);
  return { firmantes, internos };
}

export function useAcuerdos() {
  const [acuerdos, setAcuerdos] = useState<Acuerdo[]>([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const cargar = useCallback(async () => {
    setCargando(true);
    setError('');
    try {
      setAcuerdos(await llamarApi<Acuerdo[]>(`${BASE}/acuerdos`));
    } catch (e) {
      setAcuerdos([]);
      setError(mensajeError(e));
    } finally {
      setCargando(false);
    }
  }, []);
  useEffect(() => { void cargar(); }, [cargar]);
  const cumplir = useCallback(async (id: number) => {
    setError('');
    try {
      await llamarApi(`${BASE}/acuerdos/${id}/cumplido`, { metodo: 'POST', cuerpo: {} });
      await cargar();
    } catch (e) {
      setError(mensajeError(e));
    }
  }, [cargar]);
  return { acuerdos, cargando, error, cumplir };
}
