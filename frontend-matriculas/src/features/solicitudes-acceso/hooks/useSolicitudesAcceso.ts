import { useCallback, useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';
import { funcionPorClave } from '../../../config/solicitudAcceso';
import type { ClaveFuncion, RolSolicitable } from '../../../config/solicitudAcceso';

export interface CursoSolicitud { anio: number; curso: string }

/** Una persona del formulario (estado editable en pantalla). */
export interface PersonaForm {
  uid: number;
  nombre: string;
  correo: string;
  funcion: ClaveFuncion;
  rol: RolSolicitable;
  cursos: string[];
  observacion: string;
}

export interface SolicitudAcceso {
  id: number;
  nombre: string;
  correo: string;
  funcion: ClaveFuncion;
  rol_solicitado: RolSolicitable;
  estado: 'pendiente' | 'aprobada' | 'rechazada' | 'cancelada';
  cursos: CursoSolicitud[];
  observacion: string | null;
  rol_aprobado: string | null;
  motivo_resolucion: string | null;
  creado_en: string | null;
  resuelto_en: string | null;
}

export interface PerfilEquipo {
  nombre: string | null;
  correo: string;
  establecimiento: { rbd: string; nombre: string } | null;
}

export interface CursoColegio { clave: string; etiqueta: string; cod_tipo_ensenanza: number | null }

/** Año para el que se piden los cursos (proceso anual 2027). */
export const ANIO_SOLICITUD = 2027;

let contador = 0;
export const personaVacia = (funcion: ClaveFuncion = 'otra'): PersonaForm => ({
  uid: ++contador, nombre: '', correo: '', funcion, rol: funcionPorClave(funcion)!.rol, cursos: [], observacion: '',
});

export const useSolicitudesAcceso = (funcionInicial?: string | null) => {
  const [perfil, setPerfil] = useState<PerfilEquipo | null>(null);
  const [cursos, setCursos] = useState<CursoColegio[]>([]);
  const [mias, setMias] = useState<SolicitudAcceso[]>([]);
  const [noDisponible, setNoDisponible] = useState(false);
  const [personas, setPersonas] = useState<PersonaForm[]>(() => [personaVacia(funcionInicial === 'sae' ? 'encargado_sae' : 'otra')]);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const [exito, setExito] = useState('');

  const cargarMias = useCallback(async () => {
    try {
      const r = await llamarApi<{ items: SolicitudAcceso[]; no_disponible: boolean }>('/solicitudes-acceso/mias');
      setMias(r.items);
      setNoDisponible(r.no_disponible);
    } catch (e: any) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    llamarApi<PerfilEquipo>('/auth/mi-perfil').then(setPerfil).catch(() => setPerfil(null));
    llamarApi<CursoColegio[]>(`/solicitudes-acceso/cursos?anio=${ANIO_SOLICITUD}`).then(setCursos).catch(() => setCursos([]));
    cargarMias();
  }, [cargarMias]);

  const cambiarPersona = (uid: number, cambio: Partial<PersonaForm>) =>
    setPersonas(prev => prev.map(p => (p.uid === uid ? { ...p, ...cambio } : p)));

  /** Al cambiar la función se propone el perfil que corresponde y se limpian los cursos que ya no aplican. */
  const cambiarFuncion = (uid: number, funcion: ClaveFuncion) => {
    const rol = funcionPorClave(funcion)!.rol;
    cambiarPersona(uid, { funcion, rol, cursos: [] });
  };

  const agregarPersona = (funcion: ClaveFuncion = 'otra') => setPersonas(prev => [...prev, personaVacia(funcion)]);
  const quitarPersona = (uid: number) => setPersonas(prev => (prev.length > 1 ? prev.filter(p => p.uid !== uid) : prev));

  /** Devuelve true si se envió (para limpiar el formulario). */
  const enviar = async (): Promise<boolean> => {
    setError('');
    setExito('');
    setEnviando(true);
    try {
      const cuerpo = {
        personas: personas.map(p => ({
          nombre: p.nombre.trim(),
          correo: p.correo.trim(),
          funcion: p.funcion,
          rol: p.rol,
          cursos: (p.rol === 'Matriculador' || p.rol === 'Docente_Jefe') ? p.cursos.map(c => ({ anio: ANIO_SOLICITUD, curso: c })) : [],
          observacion: p.observacion.trim() || null,
        })),
      };
      const r = await llamarApi<{ creadas: number }>('/solicitudes-acceso', { metodo: 'POST', cuerpo });
      setExito(`Solicitud enviada a UATP (${r.creadas} ${r.creadas === 1 ? 'persona' : 'personas'}). Le avisaremos por la campana y por correo cuando la resuelvan.`);
      setPersonas([personaVacia()]);
      await cargarMias();
      return true;
    } catch (e: any) {
      setError(e.message);
      return false;
    } finally {
      setEnviando(false);
    }
  };

  const cancelar = async (id: number) => {
    setError('');
    try {
      await llamarApi(`/solicitudes-acceso/${id}/cancelar`, { metodo: 'POST' });
      await cargarMias();
    } catch (e: any) {
      setError(e.message);
    }
  };

  return {
    perfil, cursos, mias, noDisponible, personas, enviando, error, exito,
    cambiarPersona, cambiarFuncion, agregarPersona, quitarPersona, enviar, cancelar,
  };
};
