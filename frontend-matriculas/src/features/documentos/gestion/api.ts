import { API_BASE_URL } from '../../../config/api';
import { llamarApi } from '../../usuarios/api';

export { llamarApi };

export type EstadoDocumento = 'borrador' | 'en_firma' | 'firmado' | 'rechazado' | 'anulado';

export interface TipoDocumento { tipo: string; sigla: string; etiqueta: string; familia: string }

export interface ResumenDocumento {
  id: number;
  tipo: string;
  etiqueta_tipo: string;
  titulo: string | null;
  estado: EstadoDocumento;
  folio_texto: string | null;
  anio: number;
  sensible: boolean;
  es_adenda: boolean;
  id_redactor: number;
  nombre_redactor: string | null;
  nombre_establecimiento: string | null;
  firmado_en: string | null;
  actualizado_en: string | null;
}

export interface Firmante {
  id_usuario: number;
  nombre: string;
  rol_firma: string;
  orden: number;
  estado: 'pendiente' | 'firmado' | 'rechazado';
  via: string | null;
  firmado_en: string | null;
  motivo_rechazo: string | null;
}

export interface Destinatario {
  id?: number;
  id_usuario?: number | null;
  correo?: string | null;
  nombre?: string | null;
  tipo: 'para' | 'copia';
  enviado_en?: string | null;
  error?: string | null;
}

export interface PermisosDocumento {
  editar: boolean;
  eliminar: boolean;
  enviar_a_firma: boolean;
  retirar_de_firma: boolean;
  firmar: boolean;
  rechazar: boolean;
  anular: boolean;
  adenda: boolean;
  compartir: boolean;
  distribuir: boolean;
  ver_bitacora: boolean;
}

export interface AccesoDocumento {
  id: number;
  id_usuario?: number | null;
  nombre?: string | null;
  rol?: string | null;
  motivo?: string | null;
}

export interface DetalleDocumento {
  id: number;
  tipo: string;
  etiqueta_tipo: string;
  id_establecimiento: number;
  nombre_establecimiento: string | null;
  anio: number;
  estado: EstadoDocumento;
  folio_texto: string | null;
  sensible: boolean;
  version: number;
  titulo: string | null;
  contenido: Record<string, any>;
  id_redactor: number;
  nombre_redactor: string | null;
  id_documento_origen: number | null;
  es_adenda: boolean;
  huella_contenido: string | null;
  huella_pdf: string | null;
  codigo_verificacion: string | null;
  motivo_rechazo: string | null;
  motivo_anulacion: string | null;
  firmado_en: string | null;
  creado_en: string | null;
  actualizado_en: string | null;
  firmantes: Firmante[];
  destinatarios: Destinatario[];
  permisos: PermisosDocumento;
  accesos?: AccesoDocumento[];
  resultado_firma?: { cerrado: boolean; via: string };
}

export interface Acuerdo {
  id: number;
  id_documento: number;
  descripcion: string;
  responsable_texto: string | null;
  id_usuario_responsable: number | null;
  plazo: string | null;
  estado: string;
  folio_texto: string | null;
  titulo: string | null;
}

export interface PersonaColegio { id_usuario: number; nombre: string; correo: string; rol: string; tiene_run?: boolean }

export interface EventoDocumento {
  id?: number;
  accion?: string;
  evento?: string;
  usuario?: string | null;
  nombre_usuario?: string | null;
  creado_en?: string | null;
  fecha?: string | null;
  detalle?: unknown;
}

export const BASE = '/gestion-documental';

/** Traduce un error de la API; el 503 de migracion pendiente se muestra con el texto comun de los modulos. */
export function mensajeError(e: unknown): string {
  const err = e as Error & { status?: number };
  if (err?.status === 503 && !(err as any).detalle?.codigo) return 'Módulo no disponible: falta aplicar la migración.';
  return err?.message || 'No se pudo completar la operación.';
}

/** Abre el PDF de un documento (vista previa o final) con la sesion del usuario, sin enlaces publicos. */
export async function abrirPdfDocumento(id: number): Promise<void> {
  const token = localStorage.getItem('token');
  const res = await fetch(`${API_BASE_URL}${BASE}/${id}/pdf`, { headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) {
    let msg = `No se pudo generar el PDF (error ${res.status}).`;
    try { const d = await res.json(); if (typeof d?.detail === 'string') msg = d.detail; } catch { /* sin cuerpo */ }
    const err: Error & { status?: number } = new Error(msg);
    err.status = res.status;
    throw err;
  }
  const url = URL.createObjectURL(await res.blob());
  window.open(url, '_blank');
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export const ESTADOS: Record<EstadoDocumento, { texto: string; clase: string }> = {
  borrador: { texto: 'Borrador', clase: 'bg-gray-100 text-gray-700 border-gray-300' },
  en_firma: { texto: 'En firma', clase: 'bg-amber-50 text-amber-800 border-amber-300' },
  firmado: { texto: 'Firmado', clase: 'bg-emerald-50 text-emerald-800 border-emerald-300' },
  rechazado: { texto: 'Rechazado', clase: 'bg-red-50 text-red-700 border-red-300' },
  anulado: { texto: 'Anulado', clase: 'bg-red-100 text-red-800 border-red-400' },
};

export const formatearFechaHora = (iso: string | null | undefined): string => {
  if (!iso) return '';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('es-CL', { dateStyle: 'short', timeStyle: 'short' });
};

export const fechaCorta = (iso: string | null | undefined): string => {
  if (!iso) return '';
  const [a, m, d] = String(iso).slice(0, 10).split('-');
  return d && m && a ? `${d}-${m}-${a}` : String(iso);
};
