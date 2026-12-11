/**
 * Equivalencia de media para la demanda (espejo de backend/reglas_proyeccion.construir_grupos_media; el servidor es la autoridad).
 * La lista SAE registra la media como 310 (humanista-científico), pero muchos liceos la imparten como técnico-profesional (410 a 810)
 * y no tienen cursos 310 en ese grado. En un grado con cursos TP, todos los tipos TP forman un solo grupo (representado por el TP
 * menor) y, si el grado no tiene cursos 310, la demanda 310 se cuenta en ese grupo.
 */
export const TIPO_MEDIA_HC = 310;
export const TIPOS_MEDIA_TP = [410, 510, 610, 710, 810];
export const esMediaTp = (tipo: number) => TIPOS_MEDIA_TP.includes(tipo);

/** {`tipo-grado` -> [tipoGrupo, grado]} solo para los pares que cambian de grupo. */
export function construirGruposMedia(pares: Array<[number, number]>): Map<string, [number, number]> {
  const porGrado = new Map<number, Set<number>>();
  for (const [tipo, grado] of pares) {
    if (!porGrado.has(grado)) porGrado.set(grado, new Set());
    porGrado.get(grado)!.add(tipo);
  }
  const mapa = new Map<string, [number, number]>();
  porGrado.forEach((tipos, grado) => {
    const tp = Array.from(tipos).filter(esMediaTp).sort((a, b) => a - b);
    if (tp.length === 0) return;
    const rep = tp[0];
    for (const t of TIPOS_MEDIA_TP) if (t !== rep) mapa.set(`${t}-${grado}`, [rep, grado]);
    if (!tipos.has(TIPO_MEDIA_HC)) mapa.set(`${TIPO_MEDIA_HC}-${grado}`, [rep, grado]);
  });
  return mapa;
}

export const grupoDe = (mapa: Map<string, [number, number]>, tipo: number, grado: number): [number, number] =>
  mapa.get(`${tipo}-${grado}`) ?? [tipo, grado];

/** Etiqueta del grupo de media: «1° medio» o «1° medio técnico-profesional». */
export const etiquetaMedia = (tipo: number, grado: number) => `${grado}° medio${tipo === TIPO_MEDIA_HC ? '' : ' técnico-profesional'}`;