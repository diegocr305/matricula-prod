import { API_BASE_URL } from '../config/api';

/** Descarga un PDF autenticado del backend. Lanza Error con el mensaje del servidor (nunca cierra sesion por un 403/404). */
export async function descargarPdf(ruta: string, nombreArchivo: string): Promise<void> {
  const token = localStorage.getItem('token');
  const resp = await fetch(`${API_BASE_URL}${ruta}`, { headers: { Authorization: `Bearer ${token}` } });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(typeof err.detail === 'string' ? err.detail : 'No se pudo generar el PDF.');
  }
  const blob = await resp.blob();
  const enlace = document.createElement('a');
  enlace.href = URL.createObjectURL(blob);
  enlace.download = nombreArchivo;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(enlace.href);
}
