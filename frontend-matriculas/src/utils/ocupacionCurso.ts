/** Ocupación de un curso según GET /oferta/curso-destino (Oferta educativa, steering 23). */
export interface OcupacionOferta {
  capacidad: number | null;
  capacidadRegistrada: boolean;
  cursoEncontrado: boolean;
  matriculados: number;
  enProceso: number;
  vacantes: number | null;
  /** Pre-matrículas «Por renovar» / «Pendiente firma» del curso (no descuentan vacantes hasta que confirman). */
  porConfirmar: number;
  /** Cupos que mandan (capacidad registrada) y vacantes hoy / si todos los por confirmar confirman. */
  cupos: number | null;
  vacantesHoy: number | null;
  vacantesSiConfirman: number | null;
}

export const ocupacionDesdeApi = (d: any): OcupacionOferta => ({
  capacidad: typeof d?.capacidad === 'number' ? d.capacidad : null,
  capacidadRegistrada: Boolean(d?.capacidad_registrada) && typeof d?.capacidad === 'number',
  cursoEncontrado: Boolean(d?.curso_encontrado),
  matriculados: Number(d?.matriculados) || 0,
  enProceso: Number(d?.en_proceso) || 0,
  vacantes: typeof d?.vacantes === 'number' ? d.vacantes : null,
  porConfirmar: Number(d?.por_confirmar) || 0,
  cupos: typeof d?.cupos === 'number' ? d.cupos : null,
  vacantesHoy: typeof d?.vacantes_hoy === 'number' ? d.vacantes_hoy : null,
  vacantesSiConfirman: typeof d?.vacantes_si_confirman === 'number' ? d.vacantes_si_confirman : null,
});
/** Sobrecupo (steering 23): se bloquea solo cuando los MATRICULADOS reales llegan a los cupos; las pre-matrículas por confirmar no bloquean. */
/** Cupos sobre la capacidad que Matriculador y Docente_Jefe pueden usar sin el Director/a. Espejo de config.SOBRECUPO_TOLERANCIA. */
export const TOLERANCIA_SOBRECUPO = 10;
export const sinVacantesHoy = (o: OcupacionOferta | null, tolerancia = 0): boolean =>
  Boolean(o?.cursoEncontrado && o.cupos !== null && o.matriculados >= o.cupos + tolerancia);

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
