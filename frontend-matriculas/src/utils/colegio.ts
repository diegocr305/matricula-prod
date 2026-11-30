// Etiqueta uniforme de un establecimiento: "RBD · Nombre" (el RBD primero alinea las listas).
export function etiquetaColegio(est?: { rbd?: string | number | null; nombre?: string | null } | null): string {
  if (!est) return '';
  const bruto = String(est.nombre || '');
  const nombre = bruto.replace(/\s*\(\s*\d+\s*\)\s*$/, '').trim();
  // si el RBD no viene aparte, se rescata del sufijo "(1520)" del nombre
  const rbd = est.rbd || bruto.match(/\(\s*(\d+)\s*\)\s*$/)?.[1];
  return rbd ? `${rbd} · ${nombre}` : nombre;
}
