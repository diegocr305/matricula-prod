/** Opciones de curso que entrega GET /matriculas/opciones-filtro (ya sin duplicados por mayúsculas/tildes/espacios). */
export interface OpcionesCursos {
  cursos?: string[];
  cursos_por_plan?: Record<string, string[]>;
  cursos_por_anio?: Record<string, string[]>;
  cursos_por_anio_plan?: Record<string, string[]>;
}

/** Misma clave que el servidor (alcance_cursos.clave_curso): sin tildes, minúsculas, sin ° y con espacios colapsados. */
export const claveCurso = (texto: string): string =>
  (texto || '')
    .replace(/[°º]/g, ' ')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase();

/** Quita repetidos por clave conservando la primera etiqueta. */
export const sinDuplicados = (cursos: string[]): string[] => {
  const vistos = new Map<string, string>();
  cursos.forEach((c) => {
    const k = claveCurso(c);
    if (k && !vistos.has(k)) vistos.set(k, c);
  });
  return Array.from(vistos.values()).sort((a, b) => claveCurso(a).localeCompare(claveCurso(b), 'es', { numeric: true }));
};

/** Cursos del año y tipo de enseñanza elegidos (cada uno opcional). Sin año ni tipo: todos. */
export const cursosParaFiltro = (o: OpcionesCursos, anio?: string | number | '', plan?: string | number | ''): string[] => {
  const a = anio === '' || anio == null ? '' : String(anio);
  const p = plan === '' || plan == null ? '' : String(plan);
  let lista: string[] | undefined;
  if (a && p) lista = o.cursos_por_anio_plan?.[`${a}|${p}`];
  else if (a) lista = o.cursos_por_anio?.[a];
  else if (p) lista = o.cursos_por_plan?.[p];
  if (!lista) {
    // Sin combinación año/tipo en el servidor (versión antigua de la API): se usa lo que haya.
    const hayMapaNuevo = Boolean(o.cursos_por_anio || o.cursos_por_anio_plan);
    lista = (a || p) && hayMapaNuevo ? [] : (p ? o.cursos_por_plan?.[p] : o.cursos);
  }
  return sinDuplicados(lista ?? []);
};
