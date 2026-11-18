// Etiqueta de un plan / tipo de enseñanza para selectores y grillas: nombre primero, código después.
// Ej.: "Enseñanza Básica · 110". El nombre viene de matriculas.catalogo_tipo_ensenanza.
export function etiquetaPlan(codigo: number | string | null | undefined, nombre?: string | null): string {
  const cod = codigo === null || codigo === undefined || codigo === '' ? '' : String(codigo);
  const nom = (nombre ?? '').trim();
  if (nom && cod) return `${nom} · ${cod}`;
  return nom || (cod ? `Código ${cod}` : '');
}
