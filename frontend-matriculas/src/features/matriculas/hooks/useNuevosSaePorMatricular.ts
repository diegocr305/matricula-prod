import { useEffect, useState } from 'react';
import { llamarApi } from '../../usuarios/api';

export interface NuevoSaePendiente {
  run: string;
  nombre: string;
  cod_tipo_ensenanza: number;
  cod_grado: number | null;
  grado_texto: string | null;
}

export interface NuevosSaePorMatricular {
  lista_no_cargada: boolean;
  total: number;
  /** Solo con tipo y grado: cantidad del grado del curso (con la equivalencia 310/TP del servidor). */
  total_grado: number | null;
  por_grado: { cod_tipo_ensenanza: number; cod_grado: number; etiqueta: string; cantidad: number }[];
  /** Lista nominal (sin contactos). Vacía para quien solo puede ver el conteo. */
  items: NuevoSaePendiente[];
}

/**
 * Nuevos SAE sin matrícula del año (`/sae/nuevos-por-matricular`). Sin tipo y grado devuelve el colegio completo.
 * Un 403 (perfil sin acceso o acotado por curso) o cualquier error deja `datos` en null: es un aviso informativo y no debe
 * bloquear Admisión Escolar.
 */
export const useNuevosSaePorMatricular = (
  anio: number, colegio: string | number | null | undefined, activo: boolean, tipo?: number | null, grado?: number | null,
) => {
  const [datos, setDatos] = useState<NuevosSaePorMatricular | null>(null);
  const [cargando, setCargando] = useState(false);
  useEffect(() => {
    if (!activo) { setDatos(null); return; }
    let vigente = true;
    setCargando(true);
    const q = new URLSearchParams({ anio: String(anio) });
    if (colegio) q.set('establecimiento_id', String(colegio));
    if (tipo != null && grado != null) { q.set('cod_tipo_ensenanza', String(tipo)); q.set('cod_grado', String(grado)); }
    llamarApi<NuevosSaePorMatricular>(`/sae/nuevos-por-matricular?${q.toString()}`)
      .then((d) => { if (vigente) setDatos(d); })
      .catch(() => { if (vigente) setDatos(null); })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [anio, colegio, activo, tipo, grado]);
  return { datos, cargando };
};
