// utils/situacionMatricula.ts
// Clasifica la situación de un estudiante frente a una matrícula nueva. Replica las reglas del backend
// (matricula_service.crear_nueva_matricula_db) para decidir qué flujo y qué respaldos mostrar.
import { etiquetaColegio } from '../../../utils/colegio';

export type SituacionMatricula = 'nuevo' | 'traslado' | 'reingreso' | 'renovacion' | 'duplicado';
export type DocumentoRequerido = 'traslado' | 'promocion' | 'convalidacion' | null;

export interface ProcedenciaMatricula {
  encontrado?: boolean;
  colegio_procedencia?: string | null;
  rbd_procedencia?: string | number | null;
  estado_previo?: string | null;
  anio_previo?: number | string | null;
  id_establecimiento_previo?: number | string | null;
}

export interface FilaHistorial {
  id?: number;
  estado?: string | null;
  anio?: number | string | null;
  id_establecimiento?: number | string | null;
  estado_renovacion?: string | null;
  curso?: string | null;
}

export interface EntradaSituacion {
  existe: boolean; // el estudiante está en el RGM
  historial?: FilaHistorial[];
  procedencia?: ProcedenciaMatricula | null;
  idEstablecimientoDestino: number | string | null | undefined;
  anioDestino: number | string | null | undefined;
  esMigrante?: boolean;
}

export interface ResultadoSituacion {
  situacion: SituacionMatricula;
  banner: { tono: 'info' | 'alerta' | 'exito'; texto: string };
  requiereCertificado: DocumentoRequerido;
  /** Fila de historial de la renovación pendiente (solo en 'renovacion') o de la matrícula vigente (en 'duplicado'). */
  filaRelacionada?: FilaHistorial;
}

const ESTADOS_VIGENTES = ['Activa', 'Pendiente Retiro', 'Pendiente Firma'];
const mismo = (a: unknown, b: unknown) => a != null && b != null && String(a) === String(b);

export function clasificarSituacion(e: EntradaSituacion): ResultadoSituacion {
  if (!e.existe) {
    return {
      situacion: 'nuevo',
      banner: { tono: 'info', texto: 'No encontramos a este estudiante en el SLEP Valparaíso. Si viene de otro sostenedor, de un colegio particular o del extranjero, regístrelo aquí y quedará matriculado al terminar.' },
      requiereCertificado: e.esMigrante ? 'convalidacion' : 'promocion',
    };
  }

  const historial = e.historial || [];
  // Una matricula Anulada (error de registro) no es renovacion pendiente ni matricula vigente: conserva su estado_renovacion
  // previo, pero no debe mandar a Confirmar renovacion (no se puede confirmar ni firmar una anulada).
  const enEsteColegio = historial.filter(h => mismo(h.id_establecimiento, e.idEstablecimientoDestino) && String(h.estado || '').trim().toLowerCase() !== 'anulada');

  const renovacion = enEsteColegio.find(h => h.estado_renovacion === 'Por renovar' || h.estado_renovacion === 'Pendiente firma');
  if (renovacion) {
    return {
      situacion: 'renovacion',
      banner: { tono: 'alerta', texto: 'Este estudiante tiene una renovación pendiente en este establecimiento. Debe completarla en «Confirmar renovación».' },
      requiereCertificado: null,
      filaRelacionada: renovacion,
    };
  }

  const vigenteAqui = enEsteColegio.find(h => h.estado === 'Activa' && mismo(h.anio, e.anioDestino));
  if (vigenteAqui) {
    return {
      situacion: 'duplicado',
      banner: { tono: 'alerta', texto: 'El estudiante ya tiene una matrícula activa este año en este establecimiento. Si continúa, se reemplazará por la nueva.' },
      requiereCertificado: null,
      filaRelacionada: vigenteAqui,
    };
  }

  const p = e.procedencia;
  const colegioPrevio = p?.colegio_procedencia ? etiquetaColegio({ rbd: p.rbd_procedencia, nombre: p.colegio_procedencia }) : '';
  const otroColegio = !!p?.encontrado && p.id_establecimiento_previo != null && !mismo(p.id_establecimiento_previo, e.idEstablecimientoDestino);

  if (otroColegio && ESTADOS_VIGENTES.includes(p?.estado_previo || '') && mismo(p?.anio_previo, e.anioDestino)) {
    return {
      situacion: 'traslado',
      banner: { tono: 'info', texto: `Se trasladará desde ${colegioPrevio}. Su matrícula allá quedará como «Retirado por traslado».` },
      requiereCertificado: 'traslado',
    };
  }

  return {
    situacion: 'reingreso',
    banner: otroColegio
      ? { tono: 'info', texto: `Proviene de ${colegioPrevio}. Se creará una nueva matrícula.` }
      : { tono: 'exito', texto: 'El estudiante está en el RGM sin matrícula activa. Se creará una nueva matrícula.' },
    requiereCertificado: otroColegio ? 'promocion' : null,
  };
}
