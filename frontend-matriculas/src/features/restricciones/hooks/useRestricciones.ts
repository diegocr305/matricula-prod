import { useCallback, useEffect, useMemo, useState } from 'react';
import { puedeVerRestricciones, rolActual } from '../../../config/roles';
import { listarRestricciones, marcasRestricciones, sinPuntuacion } from '../api';
import type { Restriccion } from '../api';

/** Restricciones vigentes de un estudiante. Si no hay permiso, no hay datos o falla, devuelve lista vacía (nunca rompe la pantalla). */
export const useRestriccionesEstudiante = (rut: string | null | undefined) => {
  const [restricciones, setRestricciones] = useState<Restriccion[]>([]);
  const [puedeGestionar, setPuedeGestionar] = useState(false);
  const [cargando, setCargando] = useState(false);
  const [version, setVersion] = useState(0);
  const recargar = useCallback(() => setVersion((v) => v + 1), []);
  const permitido = puedeVerRestricciones(rolActual());
  const clave = sinPuntuacion(rut);

  useEffect(() => {
    if (!permitido || clave.length < 7) { setRestricciones([]); setPuedeGestionar(false); return; }
    let vigente = true;
    setCargando(true);
    listarRestricciones(rut as string)
      .then((d) => { if (vigente) { setRestricciones(d.restricciones ?? []); setPuedeGestionar(!!d.puede_gestionar && !d.no_disponible); } })
      .catch(() => { if (vigente) { setRestricciones([]); setPuedeGestionar(false); } })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave, permitido, version]);

  return { restricciones, puedeGestionar, cargando, recargar };
};

/** RUN (sin puntuación) de los estudiantes de la lista con una restricción vigente. Un RUN fuera de la lista nunca aparece. */
export const useMarcasRestricciones = (ruts: (string | null | undefined)[]) => {
  const [marcados, setMarcados] = useState<Set<string>>(new Set());
  const permitido = puedeVerRestricciones(rolActual());
  const claves = useMemo(
    () => Array.from(new Set(ruts.map(sinPuntuacion).filter((r) => r.length >= 7))).slice(0, 500),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [ruts.map(sinPuntuacion).join('|')],
  );
  const firma = claves.join('|');

  useEffect(() => {
    if (!permitido || claves.length === 0) { setMarcados(new Set()); return; }
    let vigente = true;
    marcasRestricciones(claves)
      .then((d) => { if (vigente) setMarcados(new Set((d.ruts ?? []).map(sinPuntuacion))); })
      .catch(() => { if (vigente) setMarcados(new Set()); });
    return () => { vigente = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [firma, permitido]);

  return { tieneRestriccion: (rut?: string | null) => marcados.has(sinPuntuacion(rut)) };
};
