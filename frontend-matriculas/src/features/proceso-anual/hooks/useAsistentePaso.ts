import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ANIO_PROCESO, type EstadoProcesoColegio, type ItemChecklist } from './useProcesoAnual';

export type ClavePaso = 'cursos' | 'sae' | 'regimen' | 'reconocimiento' | 'revision';

export const PASOS: { clave: ClavePaso; titulo: string; descripcion: string }[] = [
  { clave: 'cursos', titulo: 'Cursos y cupos', descripcion: 'Confirme la estructura' },
  { clave: 'sae', titulo: 'Lista SAE', descripcion: 'Cargue la lista' },
  { clave: 'regimen', titulo: 'Régimen del calendario', descripcion: 'Semestral o trimestral' },
  { clave: 'reconocimiento', titulo: 'Reconocimiento oficial', descripcion: 'Opcional' },
  { clave: 'revision', titulo: 'Revisión y activación', descripcion: 'Active el proceso' },
];

export const esPasoValido = (valor: string | null | undefined): valor is ClavePaso =>
  PASOS.some((p) => p.clave === valor);

/** Item del checklist del servidor que corresponde a un paso del asistente (la revisión no tiene item propio). */
export const itemDelPaso = (estado: EstadoProcesoColegio | null, clave: ClavePaso): ItemChecklist | undefined =>
  estado?.checklist.find((i) => i.paso === clave);

const claveAlmacen = (idEstablecimiento: number | string, anio: number) => `rgm.proceso.paso.${idEstablecimiento}.${anio}`;

const leerRecordado = (idEstablecimiento: number | string, anio: number): ClavePaso | null => {
  try {
    const v = localStorage.getItem(claveAlmacen(idEstablecimiento, anio));
    return esPasoValido(v) ? v : null;
  } catch { return null; }
};

/**
 * Paso actual del asistente. Manda el parametro ?paso= de la URL (enlaces de la campana y del banner); si no viene,
 * el ultimo paso recordado en este navegador y, si no hay, el primer paso pendiente del servidor.
 * La navegacion es libre: cualquier paso se puede abrir en cualquier momento.
 */
export function useAsistentePaso(estado: EstadoProcesoColegio | null, anio = ANIO_PROCESO) {
  const [params, setParams] = useSearchParams();
  const idEst = estado?.id_establecimiento ?? 'propio';
  const delUrl = params.get('paso');
  const [paso, setPaso] = useState<ClavePaso>(() =>
    (esPasoValido(delUrl) ? delUrl : leerRecordado(idEst, anio)) ?? 'cursos');
  const [resuelto, setResuelto] = useState(esPasoValido(delUrl) || leerRecordado(idEst, anio) !== null);

  // El enlace profundo manda sobre lo recordado, tambien cuando cambia con el asistente ya abierto (clic en la campana).
  useEffect(() => {
    if (esPasoValido(delUrl)) { setPaso(delUrl); setResuelto(true); }
  }, [delUrl]);

  // Sin URL ni paso recordado: empezar donde falta algo.
  useEffect(() => {
    if (resuelto || !estado) return;
    const sugerido = estado.paso_siguiente;
    if (esPasoValido(sugerido)) setPaso(sugerido);
    setResuelto(true);
  }, [estado, resuelto]);

  const irA = useCallback((nuevo: ClavePaso) => {
    setPaso(nuevo);
    setResuelto(true);
    try { localStorage.setItem(claveAlmacen(idEst, anio), nuevo); } catch { /* sin almacenamiento: no se recuerda */ }
    const siguiente = new URLSearchParams(params);
    siguiente.set('paso', nuevo);
    siguiente.delete('alerta');
    setParams(siguiente, { replace: true });
  }, [idEst, anio, params, setParams]);

  const indice = PASOS.findIndex((p) => p.clave === paso);
  const siguiente = useCallback(() => { if (indice < PASOS.length - 1) irA(PASOS[indice + 1].clave); }, [indice, irA]);
  const anterior = useCallback(() => { if (indice > 0) irA(PASOS[indice - 1].clave); }, [indice, irA]);
  return { paso, indice, irA, siguiente, anterior };
}
