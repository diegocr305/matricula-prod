import { API_BASE_URL } from '../../config/api';
import { llamarApi } from '../usuarios/api';

export type TipoRestriccion = 'no_retirar' | 'no_informar' | 'prohibicion_acercamiento' | 'otra';

export const TIPOS_RESTRICCION: { valor: TipoRestriccion; etiqueta: string }[] = [
  { valor: 'no_retirar', etiqueta: 'No puede retirar al estudiante' },
  { valor: 'no_informar', etiqueta: 'No se le debe entregar información' },
  { valor: 'prohibicion_acercamiento', etiqueta: 'Prohibición de acercamiento' },
  { valor: 'otra', etiqueta: 'Otra restricción' },
];

export interface Restriccion {
  id: number;
  tipo: TipoRestriccion;
  tipo_etiqueta: string;
  run_persona: string;
  nombre_persona: string;
  descripcion: string;
  tiene_documento: boolean;
  vigente_desde: string | null;
  vigente_hasta: string | null;
  id_establecimiento: number;
  de_otro_colegio: boolean;
  creada_en: string | null;
  estado: 'vigente' | 'revocada';
  estado_efectivo: 'vigente' | 'futura' | 'vencida' | 'revocada';
  revocada_en?: string | null;
  motivo_revocacion?: string | null;
}

export interface RespuestaRestricciones {
  restricciones: Restriccion[];
  no_disponible: boolean;
  puede_gestionar: boolean;
}

/** RUN o documento sin puntos, guiones ni espacios, en mayúsculas (igual que el servidor). */
export const sinPuntuacion = (valor?: string | null): string => (valor ?? '').replace(/[.\-\s]/g, '').toUpperCase();

export const coincidePersona = (a?: string | null, b?: string | null): boolean => {
  const x = sinPuntuacion(a);
  return x !== '' && x === sinPuntuacion(b);
};

export const listarRestricciones = (rut: string, historial = false) =>
  llamarApi<RespuestaRestricciones>(`/restricciones/estudiante?rut=${encodeURIComponent(rut)}${historial ? '&historial=true' : ''}`);

export const marcasRestricciones = (ruts: string[]) =>
  llamarApi<{ ruts: string[] }>('/restricciones/marcas', { metodo: 'POST', cuerpo: { ruts } });

export const editarVigencia = (id: number, vigente_desde: string | null, vigente_hasta: string | null) =>
  llamarApi(`/restricciones/${id}/vigencia`, { metodo: 'PUT', cuerpo: { vigente_desde, vigente_hasta } });

export const revocarRestriccion = (id: number, motivo: string) =>
  llamarApi(`/restricciones/${id}/revocar`, { metodo: 'POST', cuerpo: { motivo } });

async function enviarFormulario(ruta: string, formulario: FormData) {
  const res = await fetch(`${API_BASE_URL}${ruta}`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
    body: formulario,
  });
  let datos: any = null;
  try { datos = await res.json(); } catch { /* sin cuerpo */ }
  if (!res.ok) {
    const detalle = datos?.detail;
    throw new Error(typeof detalle === 'string' ? detalle : `No se pudo completar la operación (error ${res.status}).`);
  }
  return datos;
}

export interface NuevaRestriccion {
  rut_estudiante: string;
  run_persona: string;
  nombre_persona: string;
  tipo: TipoRestriccion;
  descripcion: string;
  vigente_desde?: string;
  vigente_hasta?: string;
  archivo?: File | null;
}

export function crearRestriccion(d: NuevaRestriccion) {
  const f = new FormData();
  f.append('rut_estudiante', d.rut_estudiante);
  f.append('run_persona', d.run_persona);
  f.append('nombre_persona', d.nombre_persona);
  f.append('tipo', d.tipo);
  f.append('descripcion', d.descripcion);
  if (d.vigente_desde) f.append('vigente_desde', d.vigente_desde);
  if (d.vigente_hasta) f.append('vigente_hasta', d.vigente_hasta);
  if (d.archivo) f.append('archivo', d.archivo);
  return enviarFormulario('/restricciones', f);
}

export function adjuntarDocumento(id: number, archivo: File) {
  const f = new FormData();
  f.append('archivo', archivo);
  return enviarFormulario(`/restricciones/${id}/documento`, f);
}

/** Abre el respaldo en una pestaña nueva. Usa el encabezado Authorization (el token no viaja en la URL). */
export async function abrirDocumento(id: number): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/restricciones/${id}/documento`, {
    headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
  });
  if (!res.ok) {
    let mensaje = `No se pudo abrir el documento (error ${res.status}).`;
    try { const d = await res.json(); if (typeof d?.detail === 'string') mensaje = d.detail; } catch { /* sin cuerpo */ }
    throw new Error(mensaje);
  }
  const url = URL.createObjectURL(await res.blob());
  window.open(url, '_blank', 'noopener');
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
