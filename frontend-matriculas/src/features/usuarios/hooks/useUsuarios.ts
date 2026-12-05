import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useToast } from '../../../components/Toast';
import { puedeGestionarUsuariosSlep, rolActual } from '../../../config/roles';
import { llamarApi } from '../api';
import type {
  Acceso, Catalogo, CursoAnio, CursoDisponible, EstadoCorreoInfo, EventoHistorial, UsuarioSlep,
} from '../api';

export type PestanaUsuarios = 'accesos' | 'solicitudes' | 'slep' | 'perfiles' | 'correo' | 'sige';
const PESTANAS: PestanaUsuarios[] = ['accesos', 'solicitudes', 'slep', 'perfiles', 'correo', 'sige'];
const pestanaValida = (p: string | null): PestanaUsuarios | null => (PESTANAS.find(x => x === p) ?? null);

export interface FiltrosAccesos {
  colegio: string;
  rol: string;
  activo: '' | 'true' | 'false';
  q: string;
}

export interface DatosAcceso {
  correo: string;
  id_establecimiento: number;
  rol: string;
  es_principal: boolean;
  cursos: CursoAnio[];
}

const PAGE_SIZE = 20;

export const useUsuarios = () => {
  const { toast: toastCtx } = useToast();
  // El objeto toast cambia en cada aviso: se guarda en una referencia para que un error no dispare recargas en bucle.
  const toastRef = useRef(toastCtx);
  toastRef.current = toastCtx;
  const toast = {
    success: (m: string) => toastRef.current.success(m),
    error: (m: string) => toastRef.current.error(m),
  };
  const esTi = puedeGestionarUsuariosSlep(rolActual());

  // ?pestana=solicitudes (enlace del aviso de la campana) abre esa seccion, tambien si ya se estaba en la pantalla.
  const [searchParams] = useSearchParams();
  const pestanaPedida = pestanaValida(searchParams.get('pestana'));
  const [pestana, setPestana] = useState<PestanaUsuarios>(pestanaPedida ?? 'accesos');
  useEffect(() => { if (pestanaPedida) setPestana(pestanaPedida); }, [pestanaPedida]);
  const [catalogo, setCatalogo] = useState<Catalogo | null>(null);
  const [errorCatalogo, setErrorCatalogo] = useState('');

  const [filtros, setFiltros] = useState<FiltrosAccesos>({ colegio: '', rol: '', activo: '', q: '' });
  const [page, setPage] = useState(1);
  const [accesos, setAccesos] = useState<Acceso[]>([]);
  const [total, setTotal] = useState(0);
  const [cargando, setCargando] = useState(false);

  const [usuariosSlep, setUsuariosSlep] = useState<UsuarioSlep[]>([]);
  const [cargandoSlep, setCargandoSlep] = useState(false);

  const [historial, setHistorial] = useState<EventoHistorial[]>([]);
  const [correoHistorial, setCorreoHistorial] = useState<string | null>(null);
  const [cargandoHistorial, setCargandoHistorial] = useState(false);

  const [estadoCorreo, setEstadoCorreo] = useState<EstadoCorreoInfo | null>(null);
  const [enviandoPrueba, setEnviandoPrueba] = useState(false);

  const totalPaginas = Math.max(1, Math.ceil(total / PAGE_SIZE));

  useEffect(() => {
    llamarApi<Catalogo>('/admin/catalogo')
      .then(setCatalogo)
      .catch(e => setErrorCatalogo(e.message));
  }, []);

  const cargarAccesos = useCallback(async () => {
    setCargando(true);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
      if (filtros.colegio) params.set('id_establecimiento', filtros.colegio);
      if (filtros.rol) params.set('rol', filtros.rol);
      if (filtros.activo) params.set('activo', filtros.activo);
      if (filtros.q.trim()) params.set('q', filtros.q.trim());
      const r = await llamarApi<{ items: Acceso[]; total: number }>(`/admin/accesos?${params.toString()}`);
      setAccesos(r.items);
      setTotal(r.total);
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setCargando(false);
    }
  }, [page, filtros]);

  useEffect(() => {
    // Pequeña espera para no consultar en cada tecla del buscador
    const t = setTimeout(cargarAccesos, 250);
    return () => clearTimeout(t);
  }, [cargarAccesos]);

  const cargarUsuariosSlep = useCallback(async () => {
    if (!esTi) return;
    setCargandoSlep(true);
    try {
      setUsuariosSlep(await llamarApi<UsuarioSlep[]>('/admin/usuarios-slep'));
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setCargandoSlep(false);
    }
  }, [esTi]);

  useEffect(() => {
    if (pestana === 'slep') cargarUsuariosSlep();
  }, [pestana, cargarUsuariosSlep]);

  const cargarEstadoCorreo = useCallback(async () => {
    if (!esTi) return;
    try {
      setEstadoCorreo(await llamarApi<EstadoCorreoInfo>('/admin/estado-correo'));
    } catch (e: any) {
      toast.error(e.message);
    }
  }, [esTi]);

  useEffect(() => {
    if (pestana === 'correo') cargarEstadoCorreo();
  }, [pestana, cargarEstadoCorreo]);

  const cambiarFiltros = (cambio: Partial<FiltrosAccesos>) => {
    setFiltros(prev => ({ ...prev, ...cambio }));
    setPage(1);
  };

  const cursosDisponibles = useCallback(
    (idEstablecimiento: number, anio: number) =>
      llamarApi<CursoDisponible[]>(`/admin/cursos?id_establecimiento=${idEstablecimiento}&anio=${anio}`),
    [],
  );

  /** Devuelve true si se guardó (para que el modal se cierre). */
  const crearAcceso = async (datos: DatosAcceso): Promise<boolean> => {
    try {
      await llamarApi('/admin/accesos', { metodo: 'POST', cuerpo: datos });
      toast.success('Acceso creado.');
      await cargarAccesos();
      return true;
    } catch (e: any) {
      toast.error(e.message);
      return false;
    }
  };

  const actualizarAcceso = async (
    id: number,
    cambios: { rol?: string; es_principal?: boolean; cursos?: CursoAnio[]; anios_vaciar?: number[] },
  ): Promise<boolean> => {
    try {
      await llamarApi(`/admin/accesos/${id}`, { metodo: 'PUT', cuerpo: cambios });
      toast.success('Acceso actualizado.');
      await cargarAccesos();
      return true;
    } catch (e: any) {
      toast.error(e.message);
      return false;
    }
  };

  const cambiarEstadoAcceso = async (a: Acceso, activo: boolean) => {
    try {
      await llamarApi(`/admin/accesos/${a.id}/estado`, { metodo: 'POST', cuerpo: { activo } });
      toast.success(activo ? 'Acceso activado.' : 'Acceso desactivado.');
      await cargarAccesos();
    } catch (e: any) {
      toast.error(e.message);
    }
  };

  const crearUsuarioSlep = async (d: { correo: string; nombre: string; rol: string }): Promise<boolean> => {
    try {
      await llamarApi('/admin/usuarios-slep', { metodo: 'POST', cuerpo: d });
      toast.success('Usuario creado.');
      await cargarUsuariosSlep();
      return true;
    } catch (e: any) {
      toast.error(e.message);
      return false;
    }
  };

  const actualizarUsuarioSlep = async (id: number, d: { nombre?: string; rol?: string }): Promise<boolean> => {
    try {
      await llamarApi(`/admin/usuarios-slep/${id}`, { metodo: 'PUT', cuerpo: d });
      toast.success('Usuario actualizado.');
      await cargarUsuariosSlep();
      return true;
    } catch (e: any) {
      toast.error(e.message);
      return false;
    }
  };

  const cambiarEstadoUsuarioSlep = async (u: UsuarioSlep, activo: boolean) => {
    try {
      await llamarApi(`/admin/usuarios-slep/${u.id_usuario}/estado`, { metodo: 'POST', cuerpo: { activo } });
      toast.success(activo ? 'Usuario activado.' : 'Usuario desactivado.');
      await cargarUsuariosSlep();
    } catch (e: any) {
      toast.error(e.message);
    }
  };

  const verHistorial = async (correo: string) => {
    setCorreoHistorial(correo);
    setHistorial([]);
    setCargandoHistorial(true);
    try {
      setHistorial(await llamarApi<EventoHistorial[]>(`/admin/historial?correo=${encodeURIComponent(correo)}`));
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setCargandoHistorial(false);
    }
  };

  const cerrarHistorial = () => setCorreoHistorial(null);

  const enviarCorreoPrueba = async (destino?: string) => {
    setEnviandoPrueba(true);
    try {
      const r = await llamarApi<{ ok: boolean; mensaje: string; destino: string }>('/admin/correo-prueba', {
        metodo: 'POST',
        cuerpo: destino ? { destino } : {},
      });
      if (r.ok) toast.success(`Correo de prueba enviado a ${r.destino}.`);
      else toast.error(r.mensaje || 'No se pudo enviar el correo de prueba.');
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setEnviandoPrueba(false);
    }
  };

  return {
    esTi, pestana, setPestana, catalogo, errorCatalogo,
    filtros, cambiarFiltros, page, setPage, totalPaginas, total, accesos, cargando,
    cursosDisponibles, crearAcceso, actualizarAcceso, cambiarEstadoAcceso, cargarAccesos,
    usuariosSlep, cargandoSlep, crearUsuarioSlep, actualizarUsuarioSlep, cambiarEstadoUsuarioSlep,
    historial, correoHistorial, cargandoHistorial, verHistorial, cerrarHistorial,
    estadoCorreo, cargarEstadoCorreo, enviandoPrueba, enviarCorreoPrueba,
  };
};
