// Etiqueta uniforme de un establecimiento: "RBD · Nombre" (el RBD primero alinea las listas).
export function etiquetaColegio(est?: { rbd?: string | number | null; nombre?: string | null } | null): string {
  if (!est) return '';
  const nombre = String(est.nombre || '').replace(/\s*\(\s*\d+\s*\)\s*$/, '').trim();
  return est.rbd ? `${est.rbd} · ${nombre}` : nombre;
}
