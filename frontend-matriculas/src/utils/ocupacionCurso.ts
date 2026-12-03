/** Ocupación de un curso según GET /oferta/curso-destino (Oferta educativa, steering 23). */
export interface OcupacionOferta {
  capacidad: number | null;
  capacidadRegistrada: boolean;
  cursoEncontrado: boolean;
  matriculados: number;
  enProceso: number;
  vacantes: number | null;
}

export const ocupacionDesdeApi = (d: any): OcupacionOferta => ({
  capacidad: typeof d?.capacidad === 'number' ? d.capacidad : null,
  capacidadRegistrada: Boolean(d?.capacidad_registrada) && typeof d?.capacidad === 'number',
  cursoEncontrado: Boolean(d?.curso_encontrado),
  matriculados: Number(d?.matriculados) || 0,
  enProceso: Number(d?.en_proceso) || 0,
  vacantes: typeof d?.vacantes === 'number' ? d.vacantes : null,
});

/** Capacidad y conteos que se muestran: la registrada en Oferta educativa si existe; si no, el valor referencial heredado. */
export const resolverOcupacion = (
  oferta: OcupacionOferta | null,
  capacidadReferencial: number,
  matriculadosReferenciales: number,
) => {
  const registrada = Boolean(oferta?.capacidadRegistrada);
  return {
    capacidad: registrada ? (oferta!.capacidad as number) : capacidadReferencial,
    capacidadRegistrada: registrada,
    matriculados: oferta?.cursoEncontrado ? oferta.matriculados : matriculadosReferenciales,
    enProceso: oferta?.cursoEncontrado ? oferta.enProceso : null,
  };
};
