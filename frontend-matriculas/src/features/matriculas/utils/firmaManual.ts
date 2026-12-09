import { API_BASE_URL } from '../../../config/api';

export const OPCIONES_RELIGION: { valor: string; etiqueta: string }[] = [
  { valor: 'catolica', etiqueta: 'Católica' },
  { valor: 'evangelica', etiqueta: 'Evangélica' },
  { valor: 'otra', etiqueta: 'Otra' },
  { valor: 'no_opta', etiqueta: 'No opta por clases de religión' },
];

export const EXTENSIONES_ESCANEO = ['.pdf', '.jpg', '.jpeg', '.png'];

const ESTADOS_CERRADOS = ['anulada', 'anulado', 'retirado', 'retirada', 'inactiva', 'inactivo', 'promovido', 'repitente', 'pendiente retiro'];

/** Espejo de reglas_firma_manual.validar_firmable: la matrícula espera la firma del apoderado y aún no está firmada. */
export function firmaManualDisponible(mat: any): boolean {
  const norm = (v: any): string => String(v ?? '').split(/\s+/).filter(Boolean).join(' ').toLowerCase();
  const estado = norm(mat?.estado);
  if (ESTADOS_CERRADOS.includes(estado)) return false;
  const renov = norm(mat?.estado_renovacion);
  const firma = norm(mat?.estado_firma);
  if (firma === 'firmada' || renov === 'firmada') return false;
  if (norm(mat?.metodo_firma).startsWith('manual')) return true;
  return estado === 'pendiente firma' || renov === 'por renovar' || renov === 'pendiente firma';
}

/** Matrícula del wizard con método «Manual (Papel)» que aún no tiene la ficha firmada registrada (badge «Falta ficha firmada (papel)»). */
export function faltaFichaFirmadaPapel(mat: any): boolean {
  return firmaManualDisponible(mat) && String(mat?.metodo_firma ?? '').trim().toLowerCase().startsWith('manual') && !mat?.tiene_escaneo_firma_manual;
}
/** Matrícula firmada en papel (para el badge «Firmada (papel)»). */
export function firmadaEnPapel(mat: any): boolean {
  return (mat?.metodo_firma || '').trim().toLowerCase() === 'manual_papel' && (mat?.estado_firma || '').toLowerCase() === 'firmada';
}

async function mensajeDeError(resp: Response, porDefecto: string): Promise<string> {
  const d = await resp.json().catch(() => ({}));
  return typeof d.detail === 'string' ? d.detail : porDefecto;
}

/** Descarga un archivo autenticado (Authorization) y lo abre o lo guarda desde un blob. */
export async function abrirArchivoAutenticado(ruta: string, nombreDescarga?: string): Promise<void> {
  const resp = await fetch(`${API_BASE_URL}${ruta}`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } });
  if (!resp.ok) throw new Error(await mensajeDeError(resp, 'No se pudo obtener el archivo.'));
  const url = URL.createObjectURL(await resp.blob());
  if (nombreDescarga) {
    const a = document.createElement('a');
    a.href = url;
    a.download = nombreDescarga;
    a.click();
  } else {
    window.open(url, '_blank');
  }
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

export const descargarFichaFirmaManual = (id: number) =>
  abrirArchivoAutenticado(`/matriculas/${id}/ficha-firma-manual`, `Ficha_firma_manual_${id}.pdf`);

export const verEscaneoFirmaManual = (id: number) =>
  abrirArchivoAutenticado(`/matriculas/${id}/firma-manual/escaneo`);

export async function registrarFirmaManual(id: number, datos: {
  opcion_religion: string; acepta_compromiso: boolean; autoriza_entrevista: boolean; autoriza_imagen: boolean;
  declaracion_presente: boolean; archivo?: File | null; id_documento?: number | null;
}): Promise<void> {
  const f = new FormData();
  f.append('opcion_religion', datos.opcion_religion);
  f.append('acepta_compromiso', datos.acepta_compromiso ? 'SI' : 'NO');
  f.append('autoriza_entrevista', datos.autoriza_entrevista ? 'SI' : 'NO');
  f.append('autoriza_imagen', datos.autoriza_imagen ? 'SI' : 'NO');
  f.append('declaracion_presente', datos.declaracion_presente ? 'SI' : 'NO');
  if (datos.id_documento != null) f.append('id_documento', String(datos.id_documento));
  else if (datos.archivo) f.append('archivo', datos.archivo);
  const resp = await fetch(`${API_BASE_URL}/matriculas/${id}/firma-manual`, {
    method: 'POST', headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }, body: f,
  });
  if (!resp.ok) throw new Error(await mensajeDeError(resp, 'No se pudo registrar la firma manual.'));
}

export interface RespaldoMatricula { id_documento: number; tipo_texto: string; nombre_archivo: string; fecha_carga: string; observacion?: string | null }

/** Respaldos vigentes de la matrícula (los del modal Respaldos), reutilizables como escaneo de la firma manual. */
export async function listarRespaldosMatricula(id: number): Promise<RespaldoMatricula[]> {
  const resp = await fetch(`${API_BASE_URL}/respaldos/matriculas/${id}/documentos`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } });
  if (!resp.ok) throw new Error(await mensajeDeError(resp, 'No se pudieron cargar los documentos adjuntos.'));
  const d = await resp.json();
  return d.documentos || [];
}
