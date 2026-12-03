import { API_BASE_URL } from '../../config/api';

/** Llamada autenticada a la API. Lanza Error con el mensaje del servidor (campo `detail`). */
export async function llamarApi<T = any>(ruta: string, opciones: { metodo?: string; cuerpo?: unknown } = {}): Promise<T> {
  const token = localStorage.getItem('token');
  const res = await fetch(`${API_BASE_URL}${ruta}`, {
    method: opciones.metodo ?? 'GET',
    headers: {
      Authorization: `Bearer ${token}`,
      ...(opciones.cuerpo !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    body: opciones.cuerpo !== undefined ? JSON.stringify(opciones.cuerpo) : undefined,
  });
  let datos: any = null;
  try { datos = await res.json(); } catch { /* respuesta sin cuerpo */ }
  if (!res.ok) {
    const detalle = datos?.detail;
    const mensaje = typeof detalle === 'string'
      ? detalle
      : Array.isArray(detalle) ? detalle.map((d: any) => d?.msg).filter(Boolean).join('. ') : '';
    const mensajeObjeto = detalle && typeof detalle === 'object' && !Array.isArray(detalle) && typeof detalle.mensaje === 'string'
      ? detalle.mensaje : '';
    const error: Error & { status?: number; detalle?: unknown } = new Error(mensaje || mensajeObjeto || `No se pudo completar la operación (error ${res.status}).`);
    error.status = res.status;
    error.detalle = detalle;
    throw error;
  }
  return datos as T;
}

export interface CursoAnio { anio: number; curso: string }

export interface PerfilCatalogo {
  rol: string;
  descripcion: string;
  alcance: string;
  escribe: boolean;
  pestanas: string[];
}

export interface RolAsignable {
  rol: string;
  descripcion: string;
  acepta_cursos: boolean;
  exige_cursos: boolean;
}

export interface Catalogo {
  roles_asignables: RolAsignable[];
  roles_colegio: string[];
  roles_slep: string[];
  perfiles: PerfilCatalogo[];
  colegios: { id_establecimiento: number; rbd: string; nombre: string }[];
  anios: { anio_actual: number; anios_permitidos: number[]; siguiente_abierto: boolean };
  puede_gestionar_slep: boolean;
  dominio_correo: string;
}

export interface Acceso {
  id: number;
  correo: string;
  id_establecimiento: number;
  establecimiento: string;
  rbd: string;
  rol: string;
  es_principal: boolean;
  activo: boolean;
  ultimo_ingreso: string | null;
  cursos: CursoAnio[];
}

export interface UsuarioSlep {
  id_usuario: number;
  correo: string;
  nombre: string;
  rol: string;
  activo: boolean;
  ultimo_ingreso: string | null;
}

export interface EventoHistorial {
  fecha: string;
  tabla: string;
  accion: string;
  actor: string | null;
  campos: string[];
  detalle: Record<string, unknown>;
}

export interface EstadoCorreoInfo {
  frontend_url: string;
  frontend_url_es_localhost: boolean;
  remitente_configurado: boolean;
  remitente: string;
  password_configurado: boolean;
  smtp_server: string;
  smtp_port: number;
  advertencias: string[];
}

/** Integración con el web service SIGE (solo TI). Nunca incluye secretos: solo si cada variable está definida. */
export interface EstadoSige {
  configurado: boolean;
  ambiente: string;
  variables: Record<string, boolean>;
  faltantes: string[];
  urls: Record<string, string>;
  namespaces: { fs: string; dido: string };
  bitacora_disponible: boolean | null;
  migracion_pendiente: string | null;
}
export interface EnvioAsistenciaSige {
  id_envio: number;
  rbd: string;
  letras: string[];
  cod_tipo_ensenanza: number;
  cod_grado: number;
  presentes: number;
  ausentes: number;
  omitidos_sin_run: number;
  sin_registro: number;
  codigo_respuesta: number;
  glosa: string;
  codigo_envio: string | null;
  mensajes: string[];
  exito: boolean;
}
export interface ResultadoEnvioSige {
  fecha: string;
  envios: EnvioAsistenciaSige[];
  rechazados: { id_curso: number; curso: string | null; motivo: string }[];
}
export interface FilaBitacoraSige {
  id: number;
  operacion: string;
  rbd: string;
  establecimiento: string;
  id_curso: number | null;
  cod_tipo_ensenanza: number | null;
  cod_grado: number | null;
  fecha: string | null;
  codigo_respuesta: number | null;
  glosa_respuesta: string | null;
  codigo_envio: string | null;
  estado_reporte: number | null;
  glosa_reporte: string | null;
  mensaje: string | null;
  creado_en: string | null;
}
export interface CursoSige { id_curso: number; curso_etiqueta: string }
export interface CursoDisponible { clave: string; etiqueta: string; cod_tipo_ensenanza: number | null }

export const formatearFecha = (iso: string | null | undefined): string => {
  if (!iso) return 'Nunca';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('es-CL', { dateStyle: 'short', timeStyle: 'short' });
};
