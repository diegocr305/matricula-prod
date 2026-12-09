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
  const estado = (mat?.estado || '').trim().toLowerCase();
  if (ESTADOS_CERRADOS.includes(estado)) return false;
  const renov = (mat?.estado_renovacion || '').trim().toLowerCase();
  const firma = (mat?.estado_firma || '').trim().toLowerCase();
  if (firma === 'firmada' || renov === 'firmada') return false;
  return estado === 'pendiente firma' || renov === 'por renovar' || renov === 'pendiente firma';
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
  declaracion_presente: boolean; archivo: File;
}): Promise<void> {
  const f = new FormData();
  f.append('opcion_religion', datos.opcion_religion);
  f.append('acepta_compromiso', datos.acepta_compromiso ? 'SI' : 'NO');
  f.append('autoriza_entrevista', datos.autoriza_entrevista ? 'SI' : 'NO');
  f.append('autoriza_imagen', datos.autoriza_imagen ? 'SI' : 'NO');
  f.append('declaracion_presente', datos.declaracion_presente ? 'SI' : 'NO');
  f.append('archivo', datos.archivo);
  const resp = await fetch(`${API_BASE_URL}/matriculas/${id}/firma-manual`, {
    method: 'POST', headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }, body: f,
  });
  if (!resp.ok) throw new Error(await mensajeDeError(resp, 'No se pudo registrar la firma manual.'));
}
