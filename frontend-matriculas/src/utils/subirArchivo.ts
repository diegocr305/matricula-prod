// Envío de formularios con archivos usando XMLHttpRequest, para informar el avance de la subida.
// Mantiene el contrato de fetch usado hasta ahora: mismos endpoints, token Bearer y errores con `detail`.
export function enviarConProgreso<T = any>(
  url: string,
  cuerpo: FormData,
  opciones: { token?: string | null; metodo?: string; onProgreso?: (porcentaje: number) => void } = {},
): Promise<T> {
  return new Promise((resolver, rechazar) => {
    const xhr = new XMLHttpRequest();
    xhr.open(opciones.metodo || 'POST', url);
    if (opciones.token) xhr.setRequestHeader('Authorization', `Bearer ${opciones.token}`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && opciones.onProgreso) opciones.onProgreso(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onerror = () => rechazar(new Error('Error al subir el archivo'));
    xhr.onabort = () => rechazar(new Error('Subida cancelada'));
    xhr.onload = () => {
      let datos: any = {};
      try { datos = JSON.parse(xhr.responseText || '{}'); } catch { /* respuesta sin JSON */ }
      if (xhr.status >= 200 && xhr.status < 300) { opciones.onProgreso?.(100); resolver(datos as T); return; }
      const detalle = typeof datos.detail === 'string' ? datos.detail : datos.detail ? JSON.stringify(datos.detail) : `Error ${xhr.status}`;
      rechazar(new Error(detalle));
    };
    xhr.send(cuerpo);
  });
}
