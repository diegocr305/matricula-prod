import { useCallback, useEffect, useRef, useState } from 'react';
import { API_URL } from '../../../config/api';
import { enviarConProgreso } from '../../../utils/subirArchivo';

export interface Permiso {
  permitido: boolean;
  colegios_aplicados?: number;
  minimo_para_todos?: number;
  puede_aplicar_todos?: boolean;
}

export interface ArchivoTrabajo {
  nombre: string;
  tipo: 'SIGE' | 'PLANILLA';
  estado: 'SUBIDO' | 'OK' | 'NO_VALIDO' | 'SIN_COLEGIO';
  rbd: string | null;
  motivo?: string;
  alumnos?: number;
  coincidencia?: number;
}

export interface ResumenColegio {
  plan: Record<string, number>;
  revisar: Record<string, number>;
  protegido: boolean;
  cambios: number;
  avisos: string[];
  segundos: number;
  info: {
    alumnos_sige?: number; alumnos_planilla?: number; en_rgm?: number; retirados_sige?: number;
    planilla_utilizable?: boolean; hojas_planilla?: string[];
    desalineados?: { hoja: string; bloque: string; desplazamiento: number }[];
  };
}

export type EstadoColegio = 'PENDIENTE' | 'ANALIZANDO' | 'ANALIZADO' | 'APLICANDO' | 'APLICADO' | 'ERROR';

export interface ColegioTrabajo {
  estado: EstadoColegio;
  nombre: string | null;
  archivos_sige: string[];
  planilla: string | null;
  resumen: ResumenColegio | null;
  id_carga: number | null;
  error: string | null;
}

export type EstadoTrabajo = 'SUBIENDO' | 'CLASIFICANDO' | 'ANALIZANDO' | 'LISTO' | 'APLICANDO' | 'ERROR';

export interface Trabajo {
  id: string;
  estado: EstadoTrabajo;
  anio: number | null;
  archivos: ArchivoTrabajo[];
  colegios: Record<string, ColegioTrabajo>;
  progreso: { hecho: number; total: number; actual: string };
  mensaje: string;
}

export interface CargaHistorial {
  id_carga: number; rbd: string; colegio: string | null; anio: number; usuario: string; fecha: string;
  estado: string; revierte_a: number | null; protegido: boolean; cambios: number; reversible: boolean;
}

export interface FilaRevisar { tipo: string; rut_cuerpo: string; nombre: string; curso: string; detalle: string }

export interface EstadoSubidaArchivo { estado: 'subiendo' | 'completado' | 'error'; progreso: number; mensaje?: string }
export const claveArchivo = (f: File) => `${f.name}|${f.size}`;
const EN_CURSO: EstadoTrabajo[] = ['CLASIFICANDO', 'ANALIZANDO', 'APLICANDO'];

async function llamar<T = any>(ruta: string, init: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem('token');
  const esFormData = init.body instanceof FormData;
  const resp = await fetch(`${API_URL}/carga-sige${ruta}`, {
    ...init,
    headers: { ...(esFormData ? {} : { 'Content-Type': 'application/json' }), Authorization: `Bearer ${token}`, ...(init.headers || {}) },
  });
  if (!resp.ok) {
    let detalle = `Error ${resp.status}`;
    try { const j = await resp.json(); detalle = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail); } catch { /* sin cuerpo */ }
    throw new Error(detalle);
  }
  return resp.json();
}

export const useCargaSige = () => {
  const [permiso, setPermiso] = useState<Permiso | null>(null);
  const [trabajo, setTrabajo] = useState<Trabajo | null>(null);
  const [historial, setHistorial] = useState<CargaHistorial[]>([]);
  const [subida, setSubida] = useState<{ hecho: number; total: number } | null>(null);
  const [subidas, setSubidas] = useState<Record<string, EstadoSubidaArchivo>>({});
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const id = useRef<string | null>(null);

  const cargarPermiso = useCallback(async () => {
    try { setPermiso(await llamar<Permiso>('/permiso')); } catch (e: any) { setPermiso({ permitido: false }); setError(e.message); }
  }, []);

  const cargarHistorial = useCallback(async () => {
    try { setHistorial(await llamar<CargaHistorial[]>('/cargas')); } catch { /* el usuario sin permiso no ve historial */ }
  }, []);

  const refrescar = useCallback(async () => {
    if (!id.current) return;
    try { setTrabajo(await llamar<Trabajo>(`/trabajos/${id.current}`)); } catch (e: any) { setError(e.message); }
  }, []);

  useEffect(() => { cargarPermiso(); }, [cargarPermiso]);
  useEffect(() => { if (permiso?.permitido) cargarHistorial(); }, [permiso?.permitido, cargarHistorial]);

  // mientras el servidor trabaja, consulta el avance cada 2 segundos
  useEffect(() => {
    if (!trabajo || !EN_CURSO.includes(trabajo.estado)) return;
    const t = setInterval(refrescar, 2000);
    return () => clearInterval(t);
  }, [trabajo?.estado, refrescar]);

  // al terminar un proceso, actualizar permisos (contador de colegios aplicados) e historial
  const estadoAnterior = useRef<EstadoTrabajo | null>(null);
  useEffect(() => {
    if (estadoAnterior.current === 'APLICANDO' && trabajo?.estado === 'LISTO') { cargarPermiso(); cargarHistorial(); }
    estadoAnterior.current = trabajo?.estado ?? null;
  }, [trabajo?.estado, cargarPermiso, cargarHistorial]);

  const subirYAnalizar = async (archivos: File[]): Promise<boolean> => {
    setError(''); setOcupado(true); setSubidas({});
    try {
      const t = await llamar<Trabajo>('/trabajos', { method: 'POST' });
      id.current = t.id;
      setTrabajo(t);
      const token = localStorage.getItem('token');
      for (let i = 0; i < archivos.length; i++) {
        const clave = claveArchivo(archivos[i]);
        setSubida({ hecho: i, total: archivos.length });
        setSubidas((s) => ({ ...s, [clave]: { estado: 'subiendo', progreso: 0 } }));
        const fd = new FormData();
        fd.append('archivo', archivos[i]);
        try {
          // XMLHttpRequest para informar el avance; mismo endpoint y mismo contrato que antes
          await enviarConProgreso(`${API_URL}/carga-sige/trabajos/${t.id}/archivos`, fd, {
            token, onProgreso: (p) => setSubidas((s) => ({ ...s, [clave]: { estado: 'subiendo', progreso: p } })),
          });
        } catch (e: any) {
          setSubidas((s) => ({ ...s, [clave]: { estado: 'error', progreso: 100, mensaje: e.message } }));
          throw e;
        }
        setSubidas((s) => ({ ...s, [clave]: { estado: 'completado', progreso: 100 } }));
      }
      setSubida({ hecho: archivos.length, total: archivos.length });
      setTrabajo(await llamar<Trabajo>(`/trabajos/${t.id}/analizar`, { method: 'POST' }));
      return true;
    } catch (e: any) { setError(e.message); await refrescar(); return false; }
    finally { setSubida(null); setOcupado(false); }
  };

  const aplicar = async (rbds: string[]) => {
    if (!id.current) return;
    setError(''); setOcupado(true);
    try { setTrabajo(await llamar<Trabajo>(`/trabajos/${id.current}/aplicar`, { method: 'POST', body: JSON.stringify({ rbds }) })); }
    catch (e: any) { setError(e.message); }
    finally { setOcupado(false); }
  };

  const revertir = async (idCarga: number) => {
    setError(''); setOcupado(true);
    try { await llamar(`/cargas/${idCarga}/revertir`, { method: 'POST' }); await cargarHistorial(); await cargarPermiso(); }
    catch (e: any) { setError(e.message); }
    finally { setOcupado(false); }
  };

  const verLista = async (rbd: string): Promise<{ total: number; filas: FilaRevisar[] }> =>
    llamar(`/trabajos/${id.current}/colegios/${rbd}/lista-revisar`);

  const descargarLista = async (rbd: string) => {
    const token = localStorage.getItem('token');
    const resp = await fetch(`${API_URL}/carga-sige/trabajos/${id.current}/colegios/${rbd}/lista-revisar?descargar=true`, { headers: { Authorization: `Bearer ${token}` } });
    if (!resp.ok) { setError('No se pudo descargar la lista'); return; }
    const url = URL.createObjectURL(await resp.blob());
    const a = document.createElement('a');
    a.href = url; a.download = `lista_revisar_${rbd}.csv`; a.click();
    URL.revokeObjectURL(url);
  };

  const nuevoTrabajo = async () => {
    if (id.current) { try { await llamar(`/trabajos/${id.current}`, { method: 'DELETE' }); } catch { /* ya no existe */ } }
    id.current = null; setTrabajo(null); setError('');
  };

  return { permiso, trabajo, historial, subida, subidas, ocupado, error, setError, subirYAnalizar, aplicar, revertir, verLista, descargarLista, nuevoTrabajo, cargarHistorial };
};
